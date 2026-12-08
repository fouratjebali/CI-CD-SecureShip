"""Check actual Kyverno admission decisions without creating test pods."""

import argparse
import copy
import json
import subprocess

from cluster_tools import kubectl_command


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cluster", default="secureship")
    args = parser.parse_args()
    kubectl = kubectl_command(args.cluster)
    deployment = json.loads(subprocess.check_output([*kubectl, "-n", "secureship", "get", "deployment", "secureship", "-o", "json"], text=True))
    good = {
        "apiVersion": "v1", "kind": "Pod",
        "metadata": {"name": "secureship-policy-check", "namespace": "secureship"},
        "spec": deployment["spec"]["template"]["spec"],
    }
    checks = [("valid workload", good, None)]
    for name in ("latest", "uid", "readonly", "resources"):
        bad = copy.deepcopy(good)
        container = bad["spec"]["containers"][0]
        if name == "latest":
            container["image"] = "python:latest"
            policy = "disallow-latest-tag"
        elif name == "uid":
            bad["spec"]["securityContext"]["runAsUser"] = 1000
            policy = "require-non-root"
        elif name == "readonly":
            container["securityContext"]["readOnlyRootFilesystem"] = False
            policy = "require-readonly-rootfs"
        else:
            container.pop("resources")
            policy = "require-resource-limits"
        checks.append((name, bad, policy))
    bad = copy.deepcopy(good)
    bad["spec"]["containers"][0]["securityContext"]["runAsUser"] = 1000
    checks.append(("container UID override", bad, "require-non-root"))
    bad = copy.deepcopy(good)
    source = bad["spec"]["containers"][0]
    init = {"name": "init-check", "image": "python:latest", "resources": source["resources"], "securityContext": source["securityContext"]}
    bad["spec"]["initContainers"] = [init]
    checks.append(("init container image", bad, "disallow-latest-tag"))
    bad = copy.deepcopy(good)
    # Kubernetes fills missing requests from limits before admission. Remove
    # both CPU entries so defaulting cannot make this workload valid.
    resources = bad["spec"]["containers"][0]["resources"]
    resources["requests"].pop("cpu")
    resources["limits"].pop("cpu")
    checks.append(("missing CPU budget", bad, "require-resource-limits"))
    for name, pod, expected_policy in checks:
        result = subprocess.run([*kubectl, "apply", "--dry-run=server", "-f", "-"], input=json.dumps(pod), text=True, capture_output=True)
        if expected_policy is None:
            if result.returncode:
                raise RuntimeError("Valid workload rejected: " + result.stderr)
        elif result.returncode == 0 or expected_policy not in result.stderr:
            raise RuntimeError("Expected Kyverno rejection for " + name + ": " + result.stderr)
        print("Admission check passed: " + name)


if __name__ == "__main__":
    main()
