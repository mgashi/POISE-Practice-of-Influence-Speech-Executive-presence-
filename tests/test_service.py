from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from poise.core.coach import DIMENSIONS
from poise.core.config import Settings
from poise.core.llm import FakeLLM
from poise.core.models import Pillar
from poise.core.service import PoiseService
from poise.core.session import SessionNotFoundError
from poise.core.speech import fake_words

SETTINGS = Settings(_env_file=None, llm_backend="fake")  # type: ignore[call-arg]


def _coach_json(pillar: Pillar) -> str:
    return json.dumps(
        {
            "summary": "ok",
            "scores": [{"dimension": d, "score": 3} for d in DIMENSIONS[pillar]],
            "improvements": ["a", "b", "c"],
        }
    )


class Sink:
    def __init__(self) -> None:
        self.records: list[dict[str, Any]] = []

    def save(self, record: dict[str, Any], audio_paths: Any = ()) -> None:
        self.records.append(record)


def test_drill_flow_with_audio_and_debrief(tmp_path: Path) -> None:
    sink = Sink()
    llm = FakeLLM(replies=[_coach_json(Pillar.CALM)])
    service = PoiseService(SETTINGS, llm, transcriber=fake_words, sink=sink)
    view = service.start(Pillar.CALM, drill_id="pushback_pace")
    clip = tmp_path / "a.wav"
    clip.write_bytes(b"")
    (tmp_path / "a.txt").write_text("um we need two more weeks for quality")
    view = service.submit_audio(view.id, str(clip))
    assert view.turns[-1].pushback
    result = service.finish(view.id)
    assert result.report is not None and result.report.fillers.count == 1
    assert result.debrief is not None
    assert service.history()[0].scenario == "pushback_pace"
    assert sink.records and "hidden_goals" not in json.dumps(sink.records)
    with pytest.raises(SessionNotFoundError):
        service.view(view.id)


def test_negotiation_flow_keeps_hidden_data_out_of_results() -> None:
    sink = Sink()
    agent = json.dumps(
        {"reply": "Too high.", "pushback": True, "escalation_level": 1, "deal": "open"}
    )
    llm = FakeLLM(replies=[agent, _coach_json(Pillar.NEGOTIATION)])
    service = PoiseService(SETTINGS, llm, sink=sink)
    view = service.start(Pillar.NEGOTIATION, role_id="hard_bargainer")
    service.submit_text(view.id, "We can do 110,000.")
    result = service.finish(view.id)
    blob = result.model_dump_json() + json.dumps(sink.records)
    assert "Report a visible" not in blob and "max_price" not in blob
    assert result.debrief is not None


def test_audio_without_transcriber_is_rejected() -> None:
    service = PoiseService(SETTINGS, FakeLLM())
    view = service.start(Pillar.LEADER, drill_id="bad_news")
    with pytest.raises(RuntimeError):
        service.submit_audio(view.id, "x.wav")


def test_empty_answer_and_unknown_ids_are_rejected() -> None:
    service = PoiseService(SETTINGS, FakeLLM())
    view = service.start(Pillar.LEADER, drill_id="elevator_pitch_60s")
    with pytest.raises(ValueError):
        service.submit_text(view.id, "   ")
    with pytest.raises(ValueError):
        service.start(Pillar.NEGOTIATION, role_id="nobody")
    with pytest.raises(ValueError):
        service.start(Pillar.CALM, drill_id="bad_news")  # leader drill in calm tab


def test_finish_without_answers_skips_coach() -> None:
    llm = FakeLLM()
    service = PoiseService(SETTINGS, llm)
    view = service.start(Pillar.LEADER, drill_id="hostile_qa")
    result = service.finish(view.id)
    assert result.debrief is None and result.coach_error is None
    assert llm.calls == []


def test_storage_failure_does_not_break_finish() -> None:
    class Broken:
        def save(self, record: dict[str, Any], audio_paths: Any = ()) -> None:
            raise OSError("disk full")

    service = PoiseService(SETTINGS, FakeLLM(replies=[_coach_json(Pillar.LEADER)]), sink=Broken())
    view = service.start(Pillar.LEADER, drill_id="elevator_pitch_60s")
    service.submit_text(view.id, "We need budget now.")
    assert service.finish(view.id).debrief is not None
