"""Hidden goals and walk-away limits must never leave the server."""

from __future__ import annotations

import io
import json
import logging

import pytest

from poise.core.agents.loader import default_role_cards
from poise.core.agents.models import RoleCard
from poise.core.logging import JsonFormatter, log_event
from poise.core.models import Pillar, Turn
from poise.core.session import SessionNotFoundError, SessionStore


def _secrets(card: RoleCard) -> list[str]:
    values = list(card.hidden_goals) + list(card.tactics)
    for lim in card.walk_away_limits:
        values.append(lim.description)
        number = str(int(lim.value))
        if len(number) >= 3:  # short numbers like "1" appear in unrelated text (versions)
            values += [number, f"{int(lim.value):,}"]
    values += [step.behaviour for step in card.escalation]
    return values


@pytest.fixture(params=sorted(default_role_cards()))
def card(request: pytest.FixtureRequest) -> RoleCard:
    return default_role_cards()[request.param]


def test_public_view_has_no_hidden_data(card: RoleCard) -> None:
    store = SessionStore()
    session = store.create(Pillar.NEGOTIATION, role=card)
    session.turns.append(Turn(speaker="user", text="Hello"))
    payload = session.public_view().model_dump_json()
    for secret in _secrets(card):
        assert secret not in payload, secret


def test_full_session_dump_excludes_role(card: RoleCard) -> None:
    session = SessionStore().create(Pillar.NEGOTIATION, role=card)
    dumped = session.model_dump_json() + repr(session)
    for secret in _secrets(card):
        assert secret not in dumped, secret


def test_logs_redact_hidden_fields(card: RoleCard) -> None:
    stream = io.StringIO()
    logger = logging.getLogger("poise.test.isolation")
    handler = logging.StreamHandler(stream)
    handler.setFormatter(JsonFormatter())
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    try:
        log_event(
            logger,
            "turn",
            session_id="abc",
            role=card.id,
            walk_away_limits=[lim.model_dump() for lim in card.walk_away_limits],
            hidden_goals=card.hidden_goals,
        )
    finally:
        logger.removeHandler(handler)
    line = json.loads(stream.getvalue())
    assert line["role"] == card.id
    assert line["walk_away_limits"] == "[redacted]"
    assert line["hidden_goals"] == "[redacted]"


def test_log_messages_mask_tokens() -> None:
    record = logging.LogRecord(
        "poise", logging.INFO, __file__, 1, "token hf_abcdefghijkl", (), None
    )
    assert "hf_abcdefghijkl" not in JsonFormatter().format(record)


def test_store_expires_idle_sessions() -> None:
    now = [1000.0]
    store = SessionStore(ttl_s=60, clock=lambda: now[0])
    session = store.create(Pillar.CALM)
    now[0] += 61
    with pytest.raises(SessionNotFoundError):
        store.get(session.id)


def test_session_ids_are_unguessable() -> None:
    store = SessionStore()
    ids = {store.create(Pillar.CALM).id for _ in range(50)}
    assert len(ids) == 50
    assert all(len(i) >= 20 for i in ids)
