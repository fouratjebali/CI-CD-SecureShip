"""Create a job-local Vault; export only its limited AppRole credentials."""

import os
from pathlib import Path
import secrets
import subprocess
import time

import hvac

from bootstrap_vault import bootstrap


def main():
    token = secrets.token_hex(32)
    if os.environ.get("GITHUB_ACTIONS"):
        print(f"::add-mask::{token}")
    env = dict(os.environ, VAULT_DEV_ROOT_TOKEN_ID=token)
    subprocess.run(
        [
            "docker", "run", "-d", "--name", "secureship-ci-vault",
            "-p", "127.0.0.1:8200:8200", "--cap-add", "IPC_LOCK",
            "-e", "VAULT_DEV_ROOT_TOKEN_ID", "hashicorp/vault:2.2.2",
            "server", "-dev", "-dev-listen-address=0.0.0.0:8200",
        ],
        env=env, check=True, stdout=subprocess.DEVNULL,
    )
    client = hvac.Client(url="http://127.0.0.1:8200", token=token)
    for attempt in range(60):
        try:
            if client.sys.is_initialized():
                break
        except Exception:
            pass
        time.sleep(1)
    else:
        raise RuntimeError("Disposable Vault did not become ready")
    credentials = bootstrap(client, "sqlite:///tasks.db")
    credentials["VAULT_ADDR"] = client.url
    if os.environ.get("GITHUB_ACTIONS"):
        for value in credentials.values():
            print(f"::add-mask::{value}")
    output = Path(os.environ.get("GITHUB_ENV", ".tools/ci.env"))
    with output.open("a", encoding="utf-8") as stream:
        for key, value in credentials.items():
            stream.write(f"{key}={value}\n")
    print("Disposable Vault ready; AppRole credentials exported.")


if __name__ == "__main__":
    main()
