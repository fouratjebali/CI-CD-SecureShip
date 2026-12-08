"""Start local development services and save generated credentials in .env."""

import argparse
import os
from pathlib import Path
import secrets
import subprocess

from dotenv import dotenv_values, set_key
import hvac
from sqlalchemy.engine import URL

from bootstrap_vault import bootstrap


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start-api", action="store_true")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    os.chdir(root)
    env_file = root / ".env"
    env_file.touch(exist_ok=True)
    env_file.chmod(0o600)
    values = dotenv_values(env_file)
    for key in ("VAULT_DEV_ROOT_TOKEN_ID", "POSTGRES_PASSWORD"):
        if not values.get(key):
            values[key] = secrets.token_hex(32)
            set_key(str(env_file), key, values[key])
    compose = ["docker", "compose", "-f", "docker-compose.vault.yml"]
    # Compose interpolates even inactive profiles, so placeholders are needed
    # only until Vault issues the actual credentials below.
    env = dict(os.environ, VAULT_ROLE_ID="pending", VAULT_SECRET_ID="pending")
    subprocess.run([*compose, "up", "-d", "--wait", "vault", "postgres"], env=env, check=True)
    client = hvac.Client(url="http://127.0.0.1:8200", token=values["VAULT_DEV_ROOT_TOKEN_ID"])
    database_url = URL.create(
        "postgresql+psycopg", username="secureship", password=values["POSTGRES_PASSWORD"],
        host="127.0.0.1", port=5432, database="tasks",
    ).render_as_string(hide_password=False)
    credentials = bootstrap(client, database_url)
    credentials["VAULT_ADDR"] = client.url
    credentials["SECURESHIP_API_KEY"] = client.secrets.kv.v2.read_secret_version(
        path="secureship/app", raise_on_deleted_version=True,
    )["data"]["data"]["api_key"]
    for key, value in credentials.items():
        set_key(str(env_file), key, value)
    print("Vault and PostgreSQL ready. Credentials saved in the ignored .env file.")
    if args.start_api:
        subprocess.run([*compose, "--profile", "app", "up", "-d", "--build", "--wait", "api"], check=True)


if __name__ == "__main__":
    main()
