import os
import secrets

from fastapi.testclient import TestClient
import hvac
import pytest
from sqlalchemy import create_engine, select

from app import config, database
from app.main import app


pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(os.environ.get("SECURESHIP_INTEGRATION") != "1", reason="Run scripts/ci_vault.py to create disposable services"),
]


def test_real_vault_role_cannot_write_or_read_other_secrets():
    client = config._get_vault_client()
    assert config.get_settings().API_KEY
    with pytest.raises(hvac.exceptions.Forbidden):
        client.secrets.kv.v2.read_secret_version(path="other-project/db", raise_on_deleted_version=True)
    with pytest.raises(hvac.exceptions.Forbidden):
        client.secrets.kv.v2.create_or_update_secret(path="secureship/db", secret={"url": "forbidden"})


def test_task_is_visible_through_a_separate_postgresql_connection():
    with TestClient(app) as client:
        client.headers["X-API-Key"] = config.get_settings().API_KEY
        title = "integration-" + secrets.token_hex(8)
        response = client.post("/tasks", json={"title": title})
        assert response.status_code == 201
        task_id = response.json()["id"]
        engine = create_engine(config.get_settings().DATABASE_URL)
        try:
            assert engine.dialect.name == "postgresql"
            with engine.connect() as connection:
                assert connection.execute(select(database.tasks.c.title).where(database.tasks.c.id == task_id)).scalar_one() == title
        finally:
            engine.dispose()
            client.delete(f"/tasks/{task_id}")
