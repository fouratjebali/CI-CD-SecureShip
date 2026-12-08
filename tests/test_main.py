import pytest

from app import database


def test_health_endpoints(client):
    assert client.get("/").json() == {"status": "ok", "app": "SecureShip"}
    assert client.get("/health/ready").json() == {"status": "ready"}


def test_task_lifecycle(client):
    assert client.get("/tasks").json() == []
    response = client.post("/tasks", json={"title": " Ship release ", "description": "Run checks"})
    assert response.status_code == 201
    task = response.json()
    assert task["title"] == "Ship release"
    assert task["done"] is False
    path = f'/tasks/{task["id"]}'
    assert client.get(path).json() == task
    assert client.get("/tasks").json() == [task]
    assert client.get("/tasks/search", params={"title": task["title"]}).json() == [task]
    assert client.put(path + "/done").json()["done"] is True
    assert client.delete(path).status_code == 200
    assert client.get(path).status_code == 404
    assert client.get("/tasks").json() == []


@pytest.mark.parametrize("method,path", [
    ("get", "/tasks"), ("post", "/tasks"), ("get", "/tasks/search?title=test"),
    ("get", "/tasks/1"), ("put", "/tasks/1/done"), ("delete", "/tasks/1"),
])
@pytest.mark.parametrize("key", [None, "wrong-key"])
def test_task_routes_require_authentication(client, method, path, key):
    client.headers.pop("X-API-Key")
    if key is not None:
        client.headers["X-API-Key"] = key
    response = getattr(client, method)(path)
    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "APIKey"


@pytest.mark.parametrize("method,path", [
    ("get", "/tasks/99999"), ("put", "/tasks/99999/done"), ("delete", "/tasks/99999"),
])
def test_missing_task_is_404(client, method, path):
    assert getattr(client, method)(path).status_code == 404


@pytest.mark.parametrize("payload", [
    {}, {"title": ""}, {"title": "   "}, {"title": "x" * 201},
    {"title": "task", "description": "x" * 5001},
    {"title": "task", "description": None}, {"title": "task", "done": True},
])
def test_invalid_task_input(client, payload):
    assert client.post("/tasks", json=payload).status_code == 422
    assert client.get("/tasks").json() == []


@pytest.mark.parametrize("path", ["/tasks/0", "/tasks/-1", "/tasks/not-a-number"])
def test_invalid_task_ids(client, path):
    assert client.get(path).status_code == 422


def test_sql_injection_is_treated_as_literal_text(client):
    client.post("/tasks", json={"title": "Private task"})
    payload = "' OR 1=1 --"
    assert client.get("/tasks/search", params={"title": payload}).json() == []
    task = client.post("/tasks", json={"title": payload}).json()
    assert client.get("/tasks/search", params={"title": payload}).json() == [task]


@pytest.mark.parametrize("title", ["", "x" * 201])
def test_search_validation(client, title):
    assert client.get("/tasks/search", params={"title": title}).status_code == 422


def test_readiness_fails_when_database_is_unavailable(client, monkeypatch):
    def unavailable():
        raise RuntimeError("Internal connection details must stay private")

    monkeypatch.setattr(database, "database_ready", unavailable)
    response = client.get("/health/ready")
    assert response.status_code == 503
    assert response.json() == {"detail": "Database unavailable"}
    assert client.get("/").status_code == 200
