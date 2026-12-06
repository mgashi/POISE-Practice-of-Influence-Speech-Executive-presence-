from __future__ import annotations

import gradio as gr

from poise.core.coach import Debrief, DimensionScore
from poise.core.config import Settings
from poise.core.llm import FakeLLM
from poise.core.metrics import speech_report
from poise.core.models import Pillar, Turn, Word
from poise.core.service import PoiseService, SessionResult
from poise.core.session import PublicSessionView
from poise.ui.app import build_ui, chat_messages, render_metrics, render_result


def test_chat_messages_map_speakers() -> None:
    view = PublicSessionView(
        id="x",
        pillar=Pillar.CALM,
        turns=[Turn(speaker="agent", text="Hi"), Turn(speaker="user", text="Hello")],
    )
    assert chat_messages(view) == [
        {"role": "assistant", "content": "Hi"},
        {"role": "user", "content": "Hello"},
    ]


def test_render_metrics_and_result() -> None:
    words = [
        Word(text=t, start=i * 0.5, end=i * 0.5 + 0.3)
        for i, t in enumerate(["um", "so", "we", "ship"])
    ]
    report = speech_report(words)
    assert "Words per minute" in render_metrics(report)
    assert "Speak" in render_metrics(None)
    debrief = Debrief(
        summary="Good.",
        scores=[DimensionScore(dimension="pace", score=3, evidence=["we ship"])],
        improvements=["a", "b", "c"],
    )
    view = PublicSessionView(id="x", pillar=Pillar.CALM, turns=[])
    md = render_result(SessionResult(session=view, report=report, debrief=debrief))
    assert "●●●○○" in md and "“we ship”" in md and "1. a" in md


def test_build_ui_has_four_tabs() -> None:
    settings = Settings(_env_file=None, llm_backend="fake")  # type: ignore[call-arg]
    demo = build_ui(PoiseService(settings, FakeLLM()), settings, speech_available=False)
    assert isinstance(demo, gr.Blocks)
    labels = [b.label for b in demo.blocks.values() if isinstance(b, gr.Tab)]
    assert labels == ["Arena", "Calm & Slow", "Leader Voice", "History"]
