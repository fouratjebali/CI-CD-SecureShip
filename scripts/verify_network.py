"""Check local ingress and real denial of cross-namespace connections."""

import argparse
import subprocess
from urllib.request import urlopen

from cluster_tools import kubectl_command


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cluster", default="secureship")
    args = parser.parse_args()
    kubectl = kubectl_command(args.cluster)
    with urlopen("http://127.0.0.1:8000/health/ready", timeout=5) as response:
        assert response.status == 200
    incoming = subprocess.run([
        *kubectl, "-n", "secureship-system", "exec", "deployment/secureship-vault", "--",
        "wget", "-q", "-T", "2", "-O", "-", "http://secureship.secureship.svc.cluster.local:8000/health/ready",
    ], text=True, capture_output=True)
    if incoming.returncode == 0 or "timed out" not in incoming.stderr.lower():
        raise RuntimeError("Expected ingress denial from the platform namespace: " + incoming.stderr)
    outgoing = subprocess.run([
        *kubectl, "-n", "secureship", "exec", "deployment/secureship", "--", "python", "-c",
        "import socket; socket.create_connection(('observability-grafana.monitoring.svc.cluster.local',80),timeout=2)",
    ], text=True, capture_output=True)
    if outgoing.returncode == 0 or "timed out" not in outgoing.stderr.lower():
        raise RuntimeError("Expected egress denial to Grafana: " + outgoing.stderr)
    print("Local ingress works; unauthorized ingress and egress are denied by the CNI.")


if __name__ == "__main__":
    main()
