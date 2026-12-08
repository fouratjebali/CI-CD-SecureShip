"""Expose the local demo services only on the Windows loopback interface."""

import argparse
import json
from pathlib import Path
import subprocess


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cluster", default="secureship")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    config = root / ".tools/local-access.conf"
    config.parent.mkdir(exist_ok=True)
    config.write_text((root / "infra/local/nginx.conf").read_text().replace("SECURESHIP_NODE", args.cluster + "-control-plane"), encoding="utf-8")
    name = "secureship-local-access"
    existing = subprocess.run(["docker", "inspect", name], text=True, capture_output=True)
    if existing.returncode == 0:
        data = json.loads(existing.stdout)[0]
        if data["Config"]["Labels"].get("secureship.component") != "local-access":
            raise RuntimeError("Container name is already used by another project")
        subprocess.run(["docker", "start", name], check=True, stdout=subprocess.DEVNULL)
        subprocess.run(["docker", "exec", name, "nginx", "-s", "reload"], check=True)
    else:
        subprocess.run([
            "docker", "run", "-d", "--name", name, "--network", "kind",
            "--label", "secureship.component=local-access",
            "-p", "127.0.0.1:8000:8000", "-p", "127.0.0.1:3000:3000", "-p", "127.0.0.1:9090:9090",
            "-v", str(config) + ":/etc/nginx/nginx.conf:ro",
            "nginx:1.30.0-alpine",
        ], check=True, stdout=subprocess.DEVNULL)
    print("Local API: http://localhost:8000/docs; Grafana: http://localhost:3000; Prometheus: http://localhost:9090")


if __name__ == "__main__":
    main()
