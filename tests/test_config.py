from unittest.mock import Mock

from fastapi.testclient import TestClient
import hvac
import pytest

from app import config
from app.main import app
from conftest import fake_vault


@pytest.mark.parametrize("missing", ["VAULT_ROLE_ID", "VAULT_SECRET_ID"])
def test_missing_approle_credentials(monkeypatch, missing):
    monkeypatch.setenv("VAULT_ROLE_ID", "test-role")
    monkeypatch.setenv("VAULT_SECRET_ID", "test-secret")
    monkeypatch.delenv(missing)
    with pytest.raises(EnvironmentError, match="must be set"):
        config._get_vault_client()


def test_invalid_approle_credentials(monkeypatch):
    monkeypatch.setenv("VAULT_ROLE_ID", "test-role")
    monkeypatch.setenv("VAULT_SECRET_ID", "test-secret")
    client = Mock()
    client.is_authenticated.return_value = False
    monkeypatch.setattr(config.hvac, "Client", lambda **kwargs: client)
    with pytest.raises(RuntimeError, match="authentication failed"):
        config._get_vault_client()


def test_authenticated_client_uses_configured_ca(monkeypatch):
    monkeypatch.setenv("VAULT_ROLE_ID", "test-role")
    monkeypatch.setenv("VAULT_SECRET_ID", "test-secret")
    monkeypatch.setenv("VAULT_CACERT", "/certs/vault-ca.pem")
    factory = Mock()
    monkeypatch.setattr(config.hvac, "Client", factory)
    assert config._get_vault_client() is factory.return_value
    assert factory.call_args.kwargs["verify"] == "/certs/vault-ca.pem"
    factory.return_value.auth.approle.login.assert_called_once_with(role_id="test-role", secret_id="test-secret")


def test_settings_cache_and_redaction(monkeypatch, secret_data):
    client = fake_vault(secret_data)
    monkeypatch.setattr(config, "_get_vault_client", lambda: client)
    settings = config.get_settings()
    assert settings is config.get_settings()
    assert client.secrets.kv.v2.read_secret_version.call_count == 2
    assert settings.API_KEY not in repr(settings)


def test_database_host_override(monkeypatch, secret_data):
    secret_data["db"]["url"] = "postgresql+psycopg://user:password@localhost/tasks"
    monkeypatch.setenv("DATABASE_HOST", "postgres")
    monkeypatch.setattr(config, "_get_vault_client", lambda: fake_vault(secret_data))
    assert "@postgres/tasks" in config.get_settings().DATABASE_URL


def test_short_api_key_is_rejected(monkeypatch, secret_data):
    secret_data["app"]["api_key"] = "too-short"
    monkeypatch.setattr(config, "_get_vault_client", lambda: fake_vault(secret_data))
    with pytest.raises(ValueError, match="at least 32"):
        config.get_settings()


def test_vault_credentials_can_be_mounted_as_files(monkeypatch, tmp_path):
    path = tmp_path / "role-id"
    path.write_text("mounted-role\n", encoding="utf-8")
    monkeypatch.setenv("VAULT_ROLE_ID_FILE", str(path))
    assert config._credential("VAULT_ROLE_ID") == "mounted-role"


def test_startup_fails_when_vault_denies_access(monkeypatch):
    def denied():
        raise hvac.exceptions.Forbidden("Access denied")

    monkeypatch.setattr(config, "_get_vault_client", denied)
    with pytest.raises(hvac.exceptions.Forbidden):
        with TestClient(app):
            pass
