from __future__ import annotations

import json
from collections.abc import Sequence

import pytest
from fastapi.testclient import TestClient

from main import create_app, create_demo
from poise.core.agents.loader import default_role_cards
from poise.core.coach import DIMENSIONS
from poise.core.config import Settings
from poise.core.llm import ChatMessage, FakeLLM
from poise.core.models import Pillar
from poise.core.service import PoiseService
from poise.core.speech import fake_words

SETTINGS = Settings(_env_file=None, ui_enabled=False, llm_backend="fake")  # type: ignore[call-arg]


def responder(messages: Sequence[ChatMessage]) -> str:
    """Agent replies for negotiation prompts, a valid debrief for coach prompts."""
    system = messages[0]["content"]
    if "communication coach" in system:
        pillar = next(p for p in Pillar if f"PILLAR: {p.value}" in messages[1]["content"])
        return json.dumps(
            {
                "summary": "Solid.",
                "scores": [{"dimension": d, "score": 4} for d in DIMENSIONS[pillar]],
                "improvements": ["Pause more.", "Anchor first.", "Close clearly."],
            }
        )
    return json.dumps({"reply": "Too expensive.", "pushback": True, "escalation_level": 1})


@pytest.fixture
def api() -> TestClient:
    service = PoiseService(SETTINGS, FakeLLM(responder=responder), transcriber=fake_words)
    return TestClient(create_app(SETTINGS, service=service))


def test_health(client: TestClient) -> None:
    body = client.get("/health").json()
    assert body["status"] == "ok" and "speech" in body


def test_health_aliases_for_probes(client: TestClient) -> None:
    assert client.get("/health/live").status_code == 200
    assert client.get("/health/ready").status_code == 200


def test_catalogue(api: TestClient) -> None:
    assert [p["id"] for p in api.get("/api/pillars").json()] == ["negotiation", "calm", "leader"]
    assert {r["id"] for r in api.get("/api/roles").json()} >= {"hard_bargainer", "staller"}
    drills = api.get("/api/drills", params={"pillar": "leader"}).json()
    assert {d["id"] for d in drills} == {"bad_news", "elevator_pitch_60s", "hostile_qa"}


def test_negotiation_lifecycle_never_exposes_hidden_data(api: TestClient) -> None:
    created = api.post("/api/session", json={"pillar": "negotiation", "role_id": "hard_bargainer"})
    assert created.status_code == 201
    sid = created.json()["id"]
    turn = api.post("/api/turn", json={"session_id": sid, "text": "We offer 115,000."})
    assert turn.json()["turns"][-1]["pushback"] is True
    view = api.get(f"/api/session/{sid}")
    result = api.post("/api/debrief", json={"session_id": sid})
    assert result.json()["debrief"]["improvements"]

    card = default_role_cards()["hard_bargainer"]
    blob = created.text + turn.text + view.text + result.text
    for secret in [*card.hidden_goals, *card.tactics, "walk_away", "100000", "100,000"]:
        assert secret not in blob


def test_audio_turn_off_zero_gpu(api: TestClient) -> None:
    sid = api.post("/api/session", json={"pillar": "calm", "drill_id": "pushback_pace"}).json()[
        "id"
    ]
    resp = api.post(
        "/api/turn/audio",
        data={"session_id": sid},
        files={"audio": ("a.wav", b"RIFF", "audio/wav")},
    )
    assert resp.status_code == 200
    assert resp.json()["turns"][1]["words"]


def test_audio_turn_rejected_on_zero_gpu(api: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SPACES_ZERO_GPU", "true")
    sid = api.post("/api/session", json={"pillar": "calm", "drill_id": "pushback_pace"}).json()[
        "id"
    ]
    resp = api.post(
        "/api/turn/audio", data={"session_id": sid}, files={"audio": ("a.wav", b"x", "audio/wav")}
    )
    assert resp.status_code == 501


def test_error_mapping(api: TestClient) -> None:
    assert api.get("/api/session/nope").status_code == 404
    assert api.post("/api/turn", json={"session_id": "nope", "text": "hi"}).status_code == 404
    bad = api.post("/api/session", json={"pillar": "negotiation", "role_id": "ghost"})
    assert bad.status_code == 400
    assert api.post("/api/session", json={"pillar": "space"}).status_code == 422


def test_gradio_fallback_mode_exposes_api() -> None:
    demo = create_demo(SETTINGS)
    names = {fn.api_name for fn in demo.fns.values()}
    assert {"start_session", "text_turn", "get_session", "debrief"} <= names
