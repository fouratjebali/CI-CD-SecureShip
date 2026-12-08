import os
import hvac
from sqlalchemy.engine import make_url
from functools import lru_cache
from pathlib import Path


def _get_vault_client() -> hvac.Client:
    """Authenticate to Vault using AppRole and return an authenticated client."""
    vault_addr = os.environ.get("VAULT_ADDR", "http://localhost:8200")
    role_id = _credential("VAULT_ROLE_ID")
    secret_id = _credential("VAULT_SECRET_ID")

    if not role_id or not secret_id:
        raise EnvironmentError(
            "VAULT_ROLE_ID and VAULT_SECRET_ID must be set. "
            "Never hardcode secrets — fetch them from Vault."
        )

    client = hvac.Client(
        url=vault_addr, timeout=5,
        verify=os.environ.get("VAULT_CACERT", True),
    )
    client.auth.approle.login(role_id=role_id, secret_id=secret_id)

    if not client.is_authenticated():
        raise RuntimeError("Vault authentication failed. Check your AppRole credentials.")

    return client


def _credential(name):
    path = os.environ.get(name + "_FILE")
    if path:
        return Path(path).read_text(encoding="utf-8").strip()
    return os.environ.get(name)


@lru_cache(maxsize=1)
def _load_secrets() -> dict:
    """Load all app secrets from Vault once and cache them in memory."""
    client = _get_vault_client()

    db_secret = client.secrets.kv.v2.read_secret_version(
        path="secureship/db", mount_point="secret", raise_on_deleted_version=True
    )
    app_secret = client.secrets.kv.v2.read_secret_version(
        path="secureship/app", mount_point="secret", raise_on_deleted_version=True
    )

    return {
        "db": db_secret["data"]["data"],
        "app": app_secret["data"]["data"],
    }


class Settings:
    """Application settings — all values come from Vault, never from source code."""

    def __init__(self):
        secrets = _load_secrets()
        self.DATABASE_URL: str = secrets["db"]["url"]
        if os.environ.get("DATABASE_HOST"):
            self.DATABASE_URL = make_url(self.DATABASE_URL).set(
                host=os.environ["DATABASE_HOST"]
            ).render_as_string(hide_password=False)
        self.API_KEY: str = secrets["app"]["api_key"]
        if len(self.API_KEY) < 32:
            raise ValueError("Vault API key must contain at least 32 characters")

    def __repr__(self):
        return "Settings(secrets=<redacted>)"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
