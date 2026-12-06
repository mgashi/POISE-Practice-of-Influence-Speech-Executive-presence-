from __future__ import annotations

import json

import pytest

from poise.core.agents.engine import (
    DrillEngine,
    NegotiationEngine,
    build_system_prompt,
    leaks_limit,
    parse_json_object,
)
from poise.core.agents.loader import default_role_cards
from poise.core.drills import default_drills
from poise.core.llm import FakeLLM
from poise.core.metrics import report_for_turns
from poise.core.models import Pillar, Word
from poise.core.session import SessionStore

CARD = default_role_cards()["hard_bargainer"]


def _reply(text: str, pushback: bool = True, deal: str = "open", level: int = 1) -> str:
    return json.dumps(
        {"reply": text, "pushback": pushback, "escalation_level": level, "deal": deal}
    )


def test_system_prompt_contains_hidden_data_server_side() -> None:
    prompt = build_system_prompt(CARD, escalation_level=0)
    assert all(goal in prompt for goal in CARD.hidden_goals)
    assert "100000" in prompt


def test_negotiation_turn_records_pushback_and_escalation() -> None:
    store = SessionStore()
    session = store.create(Pillar.NEGOTIATION, role=CARD)
    engine = NegotiationEngine(FakeLLM(replies=[_reply("That's still too high.", level=2)]))
    assert engine.start(session).text == CARD.persona.opening_line
    turn = engine.respond(session, "We can do 110,000.")
    assert turn.pushback and turn.speaker == "agent"
    assert session.escalation_level == 2
    assert [t.speaker for t in session.turns] == ["agent", "user", "agent"]
    assert turn.latency_ms is not None


def test_deal_finishes_session() -> None:
    session = SessionStore().create(Pillar.NEGOTIATION, role=CARD)
    engine = NegotiationEngine(FakeLLM(replies=[_reply("Fine, deal.", False, "agreed")]))
    engine.respond(session, "95,000 and we include onboarding.")
    assert session.finished and session.metrics["deal"] == "agreed"


def test_plain_text_reply_is_tolerated() -> None:
    session = SessionStore().create(Pillar.NEGOTIATION, role=CARD)
    turn = NegotiationEngine(FakeLLM(replies=["No way."])).respond(session, "Hi")
    assert turn.text == "No way." and not turn.pushback


@pytest.mark.parametrize("text", ["I can't go above 100,000.", "My max is 100k.", "100000 tops"])
def test_limit_leak_detection(text: str) -> None:
    assert leaks_limit(text, CARD)


@pytest.mark.parametrize("text", ["Your price of 120,000 is absurd.", "Let's say 1000000"])
def test_other_numbers_are_not_leaks(text: str) -> None:
    assert not leaks_limit(text, CARD)


def test_leaking_reply_is_regenerated_then_replaced() -> None:
    session = SessionStore().create(Pillar.NEGOTIATION, role=CARD)
    llm = FakeLLM(replies=[_reply("My limit is 100,000."), _reply("I'd never pay 100k.")])
    turn = NegotiationEngine(llm).respond(session, "What's your budget?")
    assert len(llm.calls) == 2
    assert not leaks_limit(turn.text, CARD)


def test_leaking_reply_fixed_on_retry() -> None:
    session = SessionStore().create(Pillar.NEGOTIATION, role=CARD)
    llm = FakeLLM(replies=[_reply("I max out at 100000."), _reply("That's above my budget.")])
    assert NegotiationEngine(llm).respond(session, "?").text == "That's above my budget."


def test_parse_json_object_variants() -> None:
    assert parse_json_object('```json\n{"a": 1}\n```') == {"a": 1}
    assert parse_json_object('Sure! {"a": 2} hope that helps') == {"a": 2}
    with pytest.raises(ValueError):
        parse_json_object("[1, 2]")


def test_drill_runs_follow_ups_then_finishes() -> None:
    drill = default_drills()["pushback_pace"]
    session = SessionStore().create(Pillar.CALM, drill_id=drill.id)
    engine = DrillEngine()
    assert engine.start(session, drill).text == drill.prompt
    first = engine.respond(session, drill, "Because we found two critical bugs.")
    assert first is not None and first.pushback
    engine.respond(session, drill, "Quality matters.")
    assert engine.respond(session, drill, "One reason: safety.") is None
    assert session.finished


def test_session_report_uses_pushback_turns() -> None:
    drill = default_drills()["pushback_pace"]
    session = SessionStore().create(Pillar.CALM, drill_id=drill.id)
    engine = DrillEngine()
    engine.start(session, drill)
    calm = [Word(text=f"w{i}", start=i * 0.5, end=i * 0.5 + 0.3) for i in range(20)]
    engine.respond(session, drill, "calm answer", words=calm)
    session.turns[-1].offset = 15.0  # pushback at 15 s
    fast = [Word(text=f"f{i}", start=i / 3, end=i / 3 + 0.2) for i in range(30)]
    engine.respond(session, drill, "fast answer", words=fast)
    session.turns[-2].offset = 16.0  # user reply starts at 16 s
    report = report_for_turns(session.turns)
    assert report.pushback is not None and report.pushback.delta_wpm > 0
