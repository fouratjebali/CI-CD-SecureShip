"""Check real Prometheus scrapes, alert rules and the Grafana dashboard."""

import base64
import json
from pathlib import Path
from urllib.parse import quote
from urllib.request import Request, urlopen


def fetch(url, headers=None):
    with urlopen(Request(url, headers=headers or {}), timeout=10) as response:
        return json.load(response)


def main():
    targets = fetch("http://127.0.0.1:9090/api/v1/targets")["data"]["activeTargets"]
    app = [target for target in targets if target["labels"].get("namespace") == "secureship" and target["labels"].get("service") == "secureship"]
    if len(app) != 2 or any(target["health"] != "up" for target in app):
        raise RuntimeError("Prometheus must successfully scrape both API replicas")
    groups = fetch("http://127.0.0.1:9090/api/v1/rules")["data"]["groups"]
    alerts = {rule["name"] for group in groups for rule in group["rules"] if rule["type"] == "alerting"}
    assert {"SecureShipUnavailable", "SecureShipServerErrors"} <= alerts
    assert fetch("http://127.0.0.1:3000/api/health")["database"] == "ok"
    root = Path(__file__).resolve().parents[1]
    credentials = dict(line.split("=", 1) for line in (root / ".tools/grafana.env").read_text().splitlines() if "=" in line)
    auth = base64.b64encode((credentials["GRAFANA_USER"] + ":" + credentials["GRAFANA_PASSWORD"]).encode()).decode()
    headers = {"Authorization": "Basic " + auth}
    dashboard = fetch("http://127.0.0.1:3000/api/dashboards/uid/secureship", headers)
    assert dashboard["dashboard"]["title"] == "SecureShip API"
    query = quote('sum(up{namespace="secureship",service="secureship"})')
    data = fetch("http://127.0.0.1:3000/api/datasources/proxy/uid/prometheus/api/v1/query?query=" + query, headers)
    assert float(data["data"]["result"][0]["value"][1]) == 2
    print("Both API replicas scraped; alert rules loaded; Grafana dashboard and datasource working.")


if __name__ == "__main__":
    main()
