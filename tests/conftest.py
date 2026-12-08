import secrets

from fastapi.testclient import TestClient
import pytest

from app import config, database
from app.main import app


@pytest.fixture(autouse=True)
def clear_caches():
    config.get_settings.cache_clear()
    config._load_secrets.cache_clear()
    database.get_engine.cache_clear()
    yield
    if database.get_engine.cache_info().currsize:
        database.get_engine().dispose()
    database.get_engine.cache_clear()
    config.get_settings.cache_clear()
    config._load_secrets.cache_clear()


@pytest.fixture
def secret_data(tmp_path):
    return {
        "db": {"url": "sqlite:///" + str(tmp_path / "tasks.db")},
        "app": {"api_key": secrets.token_urlsafe(32)},
    }


@pytest.fixture
def client(monkeypatch, secret_data):
    # Keep the real settings/authentication logic; replace only the Vault read.
    monkeypatch.setattr(config, "_get_vault_client", lambda: fake_vault(secret_data))
    with TestClient(app) as test_client:
        test_client.headers["X-API-Key"] = secret_data["app"]["api_key"]
        yield test_client


def fake_vault(secret_data):
    from unittest.mock import Mock

    client = Mock()
    client.secrets.kv.v2.read_secret_version.side_effect = lambda path, **kwargs: {
        "data": {"data": secret_data["db" if path.endswith("/db") else "app"]}
    }
    return client
