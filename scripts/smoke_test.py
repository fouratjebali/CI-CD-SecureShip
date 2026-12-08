"""Executed inside an application pod after rollout; prints no credential."""

import json
from urllib.error import HTTPError
from urllib.request import Request, urlopen
import uuid

from app.config import get_settings


base = "http://127.0.0.1:8000"
key = get_settings().API_KEY
with urlopen(base + "/health/ready", timeout=5) as response:
    assert response.status == 200
try:
    urlopen(base + "/tasks", timeout=5)
except HTTPError as error:
    assert error.code == 401
else:
    raise RuntimeError("Task endpoint accepted an unauthenticated request")
request = Request(
    base + "/tasks", data=json.dumps({"title": "deployment-smoke-" + uuid.uuid4().hex}).encode(),
    headers={"X-API-Key": key, "Content-Type": "application/json"},
)
with urlopen(request, timeout=5) as response:
    assert response.status == 201
    task = json.load(response)
try:
    with urlopen(Request(base + f'/tasks/{task["id"]}', headers={"X-API-Key": key}), timeout=5) as response:
        assert json.load(response)["title"] == task["title"]
finally:
    with urlopen(Request(base + f'/tasks/{task["id"]}', headers={"X-API-Key": key}, method="DELETE"), timeout=5) as response:
        assert response.status == 200
print("Authenticated CRUD and unauthenticated access checks passed.")
