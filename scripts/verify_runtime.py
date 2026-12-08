"""Trigger a harmless shell and confirm that Falco observes it."""

import argparse
from datetime import datetime, timezone
import json
import subprocess
import time

from cluster_tools import kubectl_command


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cluster", default="secureship")
    args = parser.parse_args()
    kubectl = kubectl_command(args.cluster)
    since = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    subprocess.run([*kubectl, "-n", "secureship", "exec", "deployment/secureship", "--", "/bin/sh", "-c", "true"], check=True)
    for attempt in range(20):
        result = subprocess.run([*kubectl, "-n", "monitoring", "logs", "daemonset/falco", "-c", "falco", "--since-time=" + since], text=True, capture_output=True, check=True)
        for line in result.stdout.splitlines():
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                continue
            if event.get("rule") == "Shell spawned in SecureShip container":
                print("Falco detected the controlled shell execution in SecureShip.")
                return
        time.sleep(2)
    raise RuntimeError("Falco did not emit the expected shell alert")


if __name__ == "__main__":
    main()
