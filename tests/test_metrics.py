import pytest

from app import database


def test_metrics_use_route_templates_and_do_not_expose_data(client):
    task = client.post("/tasks", json={"title": "Private task title"}).json()
    client.get(f'/tasks/{task["id"]}')
    response = client.get("/metrics")
    assert response.status_code == 200
    assert 'route="/tasks/{task_id}"' in response.text
    assert 'status="201"' in response.text
    assert "secureship_http_request_duration_seconds_bucket" in response.text
    assert "Private task title" not in response.text
    assert client.headers["X-API-Key"] not in response.text


def test_unhandled_errors_are_counted_as_500(client, monkeypatch):
    def broken():
        raise RuntimeError("Unexpected database failure")

    monkeypatch.setattr(database, "list_tasks", broken)
    with pytest.raises(RuntimeError, match="database failure"):
        client.get("/tasks")
    assert 'route="/tasks",status="500"' in client.get("/metrics").text
