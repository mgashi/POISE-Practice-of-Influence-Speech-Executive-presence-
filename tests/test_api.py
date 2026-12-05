from fastapi.testclient import TestClient


def test_liveness(client: TestClient) -> None:
    assert client.get("/health/live").json() == {"status": "ok"}


def test_lists_three_pillars(client: TestClient) -> None:
    ids = [p["id"] for p in client.get("/api/v1/pillars").json()]
    assert ids == ["negotiation", "composure", "leadership"]
