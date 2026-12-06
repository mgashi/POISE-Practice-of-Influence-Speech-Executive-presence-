from __future__ import annotations

from fastapi.testclient import TestClient


def test_health(client: TestClient) -> None:
    body = client.get("/health").json()
    assert body["status"] == "ok"


def test_health_aliases_for_probes(client: TestClient) -> None:
    assert client.get("/health/live").status_code == 200
    assert client.get("/health/ready").status_code == 200


def test_lists_three_pillars(client: TestClient) -> None:
    ids = [p["id"] for p in client.get("/api/pillars").json()]
    assert ids == ["negotiation", "calm", "leader"]
