"""Use host tools, or the node's verified API connection on intercepted hosts."""

import hashlib
import io
import os
from pathlib import Path
import subprocess
import tarfile
from urllib.request import urlopen
import uuid


def in_node():
    return os.environ.get("SECURESHIP_DOCKER_KUBE") == "1"


def kubectl_command(cluster):
    if in_node():
        return ["docker", "exec", "-i", cluster + "-control-plane", "kubectl", "--kubeconfig", "/etc/kubernetes/admin.conf"]
    return ["kubectl", "--context", "kind-" + cluster]


def helm_command(cluster, namespace):
    if in_node():
        node = cluster + "-control-plane"
        if subprocess.run(["docker", "exec", node, "test", "-x", "/usr/local/bin/helm"]).returncode:
            version = "v3.19.0"
            url = f"https://get.helm.sh/helm-{version}-linux-amd64.tar.gz"
            with urlopen(url, timeout=60) as response:
                archive = response.read()
            with urlopen(url + ".sha256sum", timeout=30) as response:
                expected = response.read().decode().split()[0]
            if hashlib.sha256(archive).hexdigest() != expected:
                raise RuntimeError("Helm archive checksum does not match")
            tools = Path(os.environ.get("SECURESHIP_LOCAL_TOOLS", ".tools"))
            tools.mkdir(parents=True, exist_ok=True)
            binary = tools / "helm-linux"
            with tarfile.open(fileobj=io.BytesIO(archive), mode="r:gz") as bundle:
                binary.write_bytes(bundle.extractfile("linux-amd64/helm").read())
            subprocess.run(["docker", "cp", str(binary), node + ":/usr/local/bin/helm"], check=True)
            subprocess.run(["docker", "exec", node, "chmod", "755", "/usr/local/bin/helm"], check=True)
        return ["docker", "exec", "-i", node, "helm", "--kubeconfig", "/etc/kubernetes/admin.conf", "-n", namespace]
    return ["helm", "--kube-context", "kind-" + cluster, "-n", namespace]


def chart_path(cluster, source):
    if not in_node():
        return str(source)
    destination = "/tmp/secureship-chart-" + uuid.uuid4().hex
    subprocess.run(["docker", "cp", str(source), cluster + "-control-plane:" + destination], check=True)
    return destination
