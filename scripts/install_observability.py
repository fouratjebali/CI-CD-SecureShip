"""Install the local monitoring stack and namespace-scoped admission policies."""

import argparse
import base64
import json
import os
from pathlib import Path
import secrets
import subprocess

from cluster_tools import chart_path, helm_command, kubectl_command


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cluster", default="secureship")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    os.chdir(root)
    kubectl = kubectl_command(args.cluster)

    def run(command, **kwargs):
        return subprocess.run(command, text=True, check=True, **kwargs)

    def apply(data):
        run([*kubectl, "apply", "--server-side", "--field-manager=secureship-setup", "-f", "-"], input=json.dumps(data))

    apply({"apiVersion": "v1", "kind": "Namespace", "metadata": {"name": "monitoring", "labels": {"pod-security.kubernetes.io/enforce": "privileged"}}})
    apply({"apiVersion": "v1", "kind": "Namespace", "metadata": {"name": "kyverno"}})
    existing = subprocess.run([*kubectl, "-n", "monitoring", "get", "secret", "grafana-admin", "-o", "json"], text=True, capture_output=True)
    if existing.returncode == 0:
        password = base64.b64decode(json.loads(existing.stdout)["data"]["admin-password"]).decode()
    else:
        password = secrets.token_urlsafe(32)
        apply({"apiVersion": "v1", "kind": "Secret", "type": "Opaque", "metadata": {"name": "grafana-admin", "namespace": "monitoring"}, "stringData": {"admin-user": "admin", "admin-password": password}})
    tools = Path(os.environ.get("SECURESHIP_LOCAL_TOOLS", root / ".tools"))
    tools.mkdir(parents=True, exist_ok=True)
    credentials_file = tools / "grafana.env"
    credentials_file.write_text("GRAFANA_USER=admin\nGRAFANA_PASSWORD=" + password + "\n", encoding="utf-8")
    credentials_file.chmod(0o600)
    ca = run(["docker", "exec", args.cluster + "-control-plane", "cat", "/etc/ssl/certs/ca-certificates.crt"], capture_output=True).stdout
    apply({"apiVersion": "v1", "kind": "ConfigMap", "metadata": {"name": "secureship-trusted-ca", "namespace": "monitoring"}, "data": {"ca.pem": ca}})
    stacks = [
        ("observability", "monitoring", "prometheus-community", "https://prometheus-community.github.io/helm-charts", "kube-prometheus-stack", "94.5.0", "prometheus-values.yaml"),
        ("kyverno", "kyverno", "kyverno", "https://kyverno.github.io/kyverno/", "kyverno", "3.10.0", "kyverno-values.yaml"),
        ("falco", "monitoring", "falcosecurity", "https://falcosecurity.github.io/charts", "falco", "9.2.2", "falco-values.yaml"),
    ]
    for release, namespace, repo, url, chart, version, values in stacks:
        helm = helm_command(args.cluster, namespace)
        run([*helm, "repo", "add", repo, url, "--force-update"])
        command = [*helm, "upgrade", "--install", release, repo + "/" + chart, "--version", version, "-f", chart_path(args.cluster, root / "infra/monitoring" / values), "--wait", "--timeout", "300s"]
        if release == "falco":
            command.extend(["-f", chart_path(args.cluster, root / "infra/k8s/falco-rules/secureship-rules.yaml")])
        run(command)
    for path in sorted((root / "infra/k8s/kyverno-policies").glob("*.yaml")):
        run([*kubectl, "apply", "-f", "-"], input=path.read_text())
    run([*kubectl, "apply", "-f", "-"], input=(root / "infra/monitoring/application.yaml").read_text())
    dashboard = (root / "infra/monitoring/dashboard.json").read_text()
    apply({"apiVersion": "v1", "kind": "ConfigMap", "metadata": {"name": "secureship-dashboard", "namespace": "monitoring", "labels": {"grafana_dashboard": "1"}}, "data": {"secureship.json": dashboard}})
    print("Monitoring and admission policies installed. Grafana credentials saved in .tools/grafana.env.")


if __name__ == "__main__":
    main()
