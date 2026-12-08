"""Run SonarQube inside the CI runner without an external server or token."""

import base64
import json
import os
from pathlib import Path
import secrets
import subprocess
import time
from urllib.parse import urlencode
from urllib.request import Request, urlopen


HOST = "http://127.0.0.1:9000"


def api(path, credentials, **data):
    auth = base64.b64encode(credentials.encode()).decode()
    request = Request(
        HOST + path, data=urlencode(data).encode(),
        headers={"Authorization": "Basic " + auth},
    )
    with urlopen(request, timeout=15) as response:
        body = response.read()
    return json.loads(body) if body else {}


def main():
    subprocess.run([
        "docker", "run", "-d", "--name", "secureship-ci-sonar",
        "-p", "127.0.0.1:9000:9000",
        "-e", "SONAR_ES_BOOTSTRAP_CHECKS_DISABLE=true",
        "sonarqube:26.11.0.134175-community",
    ], check=True, stdout=subprocess.DEVNULL)
    for attempt in range(180):
        try:
            with urlopen(HOST + "/api/system/status", timeout=5) as response:
                if json.load(response)["status"] == "UP":
                    break
        except Exception:
            pass
        time.sleep(2)
    else:
        raise RuntimeError("Disposable SonarQube did not become ready")
    password = "Aa1!" + secrets.token_urlsafe(32)
    print(f"::add-mask::{password}")
    api("/api/users/change_password", "admin:admin", login="admin", previousPassword="admin", password=password)
    credentials = "admin:" + password
    api("/api/projects/create", credentials, project="secureship", name="SecureShip", visibility="private")
    token = api("/api/user_tokens/generate", credentials, name="ci", type="PROJECT_ANALYSIS_TOKEN", projectKey="secureship")["token"]
    print(f"::add-mask::{token}")
    with Path(os.environ["GITHUB_ENV"]).open("a", encoding="utf-8") as stream:
        stream.write(f"SONAR_HOST_URL={HOST}\nSONAR_TOKEN={token}\n")
    print("Disposable SonarQube ready.")


if __name__ == "__main__":
    main()
