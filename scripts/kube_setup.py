"""Prepare the dedicated local kind cluster without putting secrets in Helm."""

import argparse
import base64
import json
import os
from pathlib import Path
import secrets
import subprocess
import time

import hvac
from sqlalchemy.engine import URL

from bootstrap_vault import bootstrap
from cluster_tools import in_node, kubectl_command


def save_api_access(credentials, root):
    tools = Path(os.environ.get("SECURESHIP_LOCAL_TOOLS", root / ".tools"))
    tools.mkdir(parents=True, exist_ok=True)
    path = tools / "kubernetes.env"
    path.write_text("SECURESHIP_API_KEY=" + credentials["SECURESHIP_API_KEY"] + "\n", encoding="utf-8")
    path.chmod(0o600)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cluster", default="secureship")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    os.chdir(root)
    kubectl = kubectl_command(args.cluster)

    def run(*arguments, **kwargs):
        return subprocess.run([*kubectl, *arguments], text=True, check=True, **kwargs)

    # Create namespaces before their secrets, then apply the workloads.
    for namespace in ("secureship", "secureship-system"):
        run("apply", "-f", "-", input=json.dumps({"apiVersion": "v1", "kind": "Namespace", "metadata": {"name": namespace}}))
    existing = subprocess.run(
        [*kubectl, "-n", "secureship-system", "get", "secret", "secureship-platform", "-o", "json"],
        text=True, capture_output=True,
    )
    if existing.returncode == 0:
        data = json.loads(existing.stdout)["data"]
        values = {key: base64.b64decode(value).decode() for key, value in data.items()}
    else:
        values = {"vault-token": secrets.token_hex(32), "postgres-password": secrets.token_hex(32)}
    run("apply", "-f", "-", input=json.dumps({
        "apiVersion": "v1", "kind": "Secret", "type": "Opaque",
        "metadata": {"name": "secureship-platform", "namespace": "secureship-system"},
        "stringData": values,
    }))
    run("apply", "-f", "-", input=(root / "infra/k8s/platform/services.yaml").read_text())
    for workload in ("deployment/secureship-vault", "statefulset/secureship-postgres"):
        run("-n", "secureship-system", "rollout", "status", workload, "--timeout=180s")
    if in_node():
        address = run("-n", "secureship-system", "get", "service", "secureship-vault", "-o", "jsonpath={.spec.clusterIP}", capture_output=True).stdout
        database_url = URL.create(
            "postgresql+psycopg", username="secureship", password=values["postgres-password"],
            host="secureship-postgres.secureship-system.svc.cluster.local", port=5432, database="tasks",
        ).render_as_string(hide_password=False)
        result = subprocess.run([
            "docker", "run", "--rm", "-i", "--network", "container:" + args.cluster + "-control-plane",
            "-v", str(root / "scripts") + ":/scripts:ro",
            os.environ.get("SECURESHIP_BOOTSTRAP_IMAGE", "secureship-app:local"),
            "python", "/scripts/bootstrap_vault.py",
        ], input=json.dumps({"vault_addr": "http://" + address + ":8200", "vault_token": values["vault-token"], "database_url": database_url}), text=True, capture_output=True, check=True)
        credentials = json.loads(result.stdout)
        save_api_access(credentials, root)
        run("apply", "-f", "-", input=json.dumps({
            "apiVersion": "v1", "kind": "Secret", "type": "Opaque",
            "metadata": {"name": "vault-approle", "namespace": "secureship"},
            "stringData": {"role-id": credentials["VAULT_ROLE_ID"], "secret-id": credentials["VAULT_SECRET_ID"]},
        }))
        print("Cluster services and AppRole credentials ready.")
        return
    flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    with open(os.devnull, "w") as null:
        forward = subprocess.Popen(
            [*kubectl, "-n", "secureship-system", "port-forward", "service/secureship-vault", "18201:8200"],
            stdout=null, stderr=null, creationflags=flags,
        )
        try:
            client = hvac.Client(url="http://127.0.0.1:18201", token=values["vault-token"])
            for attempt in range(30):
                try:
                    if client.is_authenticated():
                        break
                except Exception:
                    pass
                time.sleep(1)
            else:
                raise RuntimeError("Cannot reach cluster Vault through port-forward")
            url = URL.create(
                "postgresql+psycopg", username="secureship", password=values["postgres-password"],
                host="secureship-postgres.secureship-system.svc.cluster.local", port=5432, database="tasks",
            ).render_as_string(hide_password=False)
            credentials = bootstrap(client, url)
            save_api_access(credentials, root)
            run("apply", "-f", "-", input=json.dumps({
                "apiVersion": "v1", "kind": "Secret", "type": "Opaque",
                "metadata": {"name": "vault-approle", "namespace": "secureship"},
                "stringData": {"role-id": credentials["VAULT_ROLE_ID"], "secret-id": credentials["VAULT_SECRET_ID"]},
            }))
        finally:
            forward.terminate()
            forward.wait(timeout=10)
    print("Cluster services and AppRole credentials ready.")


if __name__ == "__main__":
    main()
