"""Deploy a digest-pinned image to the dedicated local kind cluster."""

import argparse
import json
import ipaddress
import os
from pathlib import Path
import re
import subprocess
import sys
from urllib.request import urlopen

from cluster_tools import chart_path, helm_command, kubectl_command


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image", required=True, help="repository@sha256:digest")
    parser.add_argument("--cluster", default="secureship")
    parser.add_argument("--pull", action="store_true")
    parser.add_argument("--source-image", help="Locally loaded artifact whose manifest must match --image")
    args = parser.parse_args()
    if not re.fullmatch(r"[a-z0-9./:_-]+@sha256:[a-f0-9]{64}", args.image):
        parser.error("A repository pinned to a SHA-256 digest is required")
    repository, digest = args.image.split("@", 1)
    root = Path(__file__).resolve().parents[1]
    os.chdir(root)
    kubectl = [*kubectl_command(args.cluster), "-n", "secureship"]
    helm = helm_command(args.cluster, "secureship")

    def run(command, **kwargs):
        return subprocess.run(command, text=True, check=True, **kwargs)

    if args.pull:
        run(["docker", "pull", args.image])
    # Docker save drops repository names for a digest-only reference. Give the
    # archive a temporary tag, then restore the verified digest alias in kind.
    import_tag = "secureship-deploy:" + digest.split(":")[1][:16]
    run(["docker", "tag", args.source_image or args.image, import_tag])
    run(["kind", "load", "docker-image", import_tag, "--name", args.cluster])
    node = args.cluster + "-control-plane"
    references = run(["docker", "exec", node, "ctr", "-n", "k8s.io", "images", "list"], capture_output=True).stdout
    imported = next(line.split() for line in references.splitlines() if line.startswith("docker.io/library/" + import_tag + " "))
    if imported[2] != digest:
        raise RuntimeError("Imported image digest differs from the approved image")
    canonical_repository = repository if "/" in repository else "docker.io/library/" + repository
    run(["docker", "exec", node, "ctr", "-n", "k8s.io", "images", "tag", "--force", imported[0], canonical_repository + "@" + digest])
    history = subprocess.run([*helm, "history", "secureship", "-o", "json"], text=True, capture_output=True)
    previous = json.loads(history.stdout)[-1]["revision"] if history.returncode == 0 else None
    credentials_revision = run([*kubectl, "get", "secret", "vault-approle", "-o", "jsonpath={.metadata.resourceVersion}"], capture_output=True).stdout.strip()
    network = json.loads(run(["docker", "network", "inspect", "kind"], capture_output=True).stdout)[0]
    local_cidr = next(entry["Subnet"] for entry in network["IPAM"]["Config"] if ipaddress.ip_network(entry["Subnet"]).version == 4)
    run([
        *helm, "upgrade", "--install", "secureship", chart_path(args.cluster, root / "infra/k8s/secureship"),
        "--set-string", "image.repository=" + repository,
        "--set-string", "image.digest=" + digest,
        "--set-string", "vault.credentialsRevision=" + credentials_revision,
        "--set", "service.type=NodePort", "--set", "service.nodePort=30800",
        "--set-string", "networkPolicy.ingressCIDRs[0]=" + local_cidr,
        "--atomic", "--wait", "--timeout", "180s",
    ])
    try:
        run([*kubectl, "rollout", "status", "deployment/secureship", "--timeout=180s"])
        run([
            *kubectl, "exec", "-i", "deployment/secureship", "--", "python", "-",
        ], input=(root / "scripts/smoke_test.py").read_text())
        run([sys.executable, str(root / "scripts/local_access.py"), "--cluster", args.cluster])
        with urlopen("http://127.0.0.1:8000/health/ready", timeout=5) as response:
            if response.status != 200:
                raise RuntimeError("Local API access failed after deployment")
    except Exception:
        if previous:
            run([*helm, "rollback", "secureship", str(previous), "--wait", "--timeout", "180s"])
        else:
            run([*helm, "uninstall", "secureship"])
        raise
    print("Deployment healthy; authentication and PostgreSQL CRUD smoke checks passed.")


if __name__ == "__main__":
    main()
