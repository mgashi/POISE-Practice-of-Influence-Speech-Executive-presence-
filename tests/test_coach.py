from __future__ import annotations

import json

import pytest

from poise.core.coach import DIMENSIONS, Coach, CoachError, Debrief
from poise.core.llm import FakeLLM, LLMError
from poise.core.models import Pillar, Turn
from poise.core.session import Session


def _session(pillar: Pillar = Pillar.LEADER) -> Session:
    session = Session(pillar=pillar)
    session.turns += [
        Turn(speaker="agent", text="What's the status?"),
        Turn(speaker="user", text="We are three weeks late. I own that, and here is the plan."),
    ]
    return session


def _debrief(pillar: Pillar = Pillar.LEADER, **overrides: object) -> str:
    data: dict[str, object] = {
        "summary": "Clear opening, slightly rushed close.",
        "scores": [
            {"dimension": d, "score": 4, "evidence": ["three weeks late"], "comment": "ok"}
            for d in DIMENSIONS[pillar]
        ],
        "improvements": ["Pause after the news.", "Name one owner.", "End on the ask."],
    }
    data.update(overrides)
    return json.dumps(data)


def test_valid_json_parses() -> None:
    debrief = Coach(FakeLLM(replies=[_debrief()])).debrief(_session())
    assert isinstance(debrief, Debrief)
    assert {s.dimension for s in debrief.scores} == set(DIMENSIONS[Pillar.LEADER])
    assert len(debrief.improvements) == 3
    assert debrief.average == 4


def test_code_fenced_json_is_accepted() -> None:
    llm = FakeLLM(replies=[f"Here you go:\n```json\n{_debrief()}\n```"])
    assert Coach(llm).debrief(_session()).summary


def test_retries_once_on_invalid_json_and_sends_error() -> None:
    llm = FakeLLM(replies=["not json at all", _debrief()])
    debrief = Coach(llm).debrief(_session())
    assert debrief.scores
    assert len(llm.calls) == 2
    assert "not valid" in llm.calls[1][-1]["content"]


def test_fails_after_second_invalid_reply() -> None:
    llm = FakeLLM(replies=["{}", "still {} wrong"])
    with pytest.raises(CoachError):
        Coach(llm).debrief(_session())
    assert len(llm.calls) == 2


@pytest.mark.parametrize("score", [0, 6])
def test_scores_must_be_between_1_and_5(score: int) -> None:
    bad = _debrief(scores=[{"dimension": d, "score": score} for d in DIMENSIONS[Pillar.LEADER]])
    with pytest.raises(CoachError):
        Coach(FakeLLM(replies=[bad, bad])).debrief(_session())


def test_exactly_three_improvements_required() -> None:
    bad = _debrief(improvements=["one", "two"])
    llm = FakeLLM(replies=[bad, _debrief()])
    assert len(Coach(llm).debrief(_session()).improvements) == 3
    assert len(llm.calls) == 2


def test_missing_dimension_triggers_retry() -> None:
    partial = _debrief(scores=[{"dimension": "clarity", "score": 3}])
    llm = FakeLLM(replies=[partial, _debrief()])
    Coach(llm).debrief(_session())
    assert "missing dimensions" in llm.calls[1][-1]["content"]


def test_invented_quotes_are_dropped() -> None:
    reply = _debrief(
        scores=[
            {"dimension": d, "score": 3, "evidence": ["I own that", "we will crush it"]}
            for d in DIMENSIONS[Pillar.LEADER]
        ]
    )
    debrief = Coach(FakeLLM(replies=[reply])).debrief(_session())
    assert all(s.evidence == ["I own that"] for s in debrief.scores)


def test_unexpected_dimensions_are_removed() -> None:
    scores = [{"dimension": d, "score": 3} for d in DIMENSIONS[Pillar.CALM]]
    reply = _debrief(Pillar.CALM, scores=[*scores, {"dimension": "charisma", "score": 5}])
    debrief = Coach(FakeLLM(replies=[reply])).debrief(_session(Pillar.CALM))
    assert "charisma" not in {s.dimension for s in debrief.scores}


def test_llm_outage_becomes_coach_error() -> None:
    class Down(FakeLLM):
        def chat(self, *args: object, **kwargs: object) -> str:  # type: ignore[override]
            raise LLMError("down")

    with pytest.raises(CoachError):
        Coach(Down()).debrief(_session())
