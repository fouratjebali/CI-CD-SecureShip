"""Create a job-local Vault; export only its limited AppRole credentials."""

import os
from pathlib import Path
import secrets
import subprocess
import time

import hvac
import psycopg
from sqlalchemy.engine import URL

from bootstrap_vault import bootstrap


def main():
    token = secrets.token_hex(32)
    if os.environ.get("GITHUB_ACTIONS"):
        print(f"::add-mask::{token}")
    env = dict(os.environ, VAULT_DEV_ROOT_TOKEN_ID=token)
    subprocess.run(
        [
            "docker", "run", "-d", "--name", "secureship-ci-vault",
            "-p", "127.0.0.1:18200:8200", "--cap-add", "IPC_LOCK",
            "-e", "VAULT_DEV_ROOT_TOKEN_ID", "hashicorp/vault:2.2.2",
            "server", "-dev", "-dev-listen-address=0.0.0.0:8200",
        ],
        env=env, check=True, stdout=subprocess.DEVNULL,
    )
    database_password = secrets.token_hex(32)
    env["POSTGRES_PASSWORD"] = database_password
    if os.environ.get("GITHUB_ACTIONS"):
        print(f"::add-mask::{database_password}")
    subprocess.run([
        "docker", "run", "-d", "--name", "secureship-ci-postgres",
        "-p", "127.0.0.1:55432:5432", "-e", "POSTGRES_PASSWORD",
        "-e", "POSTGRES_USER=secureship", "-e", "POSTGRES_DB=tasks",
        "postgres:17.7-alpine",
    ], env=env, check=True, stdout=subprocess.DEVNULL)
    client = hvac.Client(url="http://127.0.0.1:18200", token=token)
    for attempt in range(60):
        try:
            if client.sys.is_initialized():
                break
        except Exception:
            pass
        time.sleep(1)
    else:
        raise RuntimeError("Disposable Vault did not become ready")
    for attempt in range(60):
        try:
            with psycopg.connect(host="127.0.0.1", port=55432, user="secureship", password=database_password, dbname="tasks", connect_timeout=2):
                break
        except psycopg.OperationalError:
            time.sleep(1)
    else:
        raise RuntimeError("Disposable PostgreSQL did not become ready")
    url = URL.create(
        "postgresql+psycopg", username="secureship", password=database_password,
        host="127.0.0.1", port=55432, database="tasks",
    ).render_as_string(hide_password=False)
    credentials = bootstrap(client, url)
    credentials["VAULT_ADDR"] = client.url
    credentials["SECURESHIP_INTEGRATION"] = "1"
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
