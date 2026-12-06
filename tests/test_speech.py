from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from poise.core import speech
from poise.core.models import Word


def test_transcribe_uses_fake_backend_in_tests(tmp_path: Path) -> None:
    audio = tmp_path / "clip.wav"
    audio.write_bytes(b"")
    (tmp_path / "clip.txt").write_text("we need a decision today")
    words = speech.transcribe(str(audio))
    assert [w.text for w in words] == ["we", "need", "a", "decision", "today"]
    assert words[1].start == pytest.approx(0.4)
    assert speech.is_available()


def test_chunks_to_words_handles_missing_end_and_disorder() -> None:
    chunks = [
        {"text": " Hello", "timestamp": (0.0, 0.4)},
        {"text": " ", "timestamp": (0.4, 0.5)},
        {"text": " world", "timestamp": (0.3, 0.9)},  # starts before previous word
        {"text": " again", "timestamp": (1.2, None)},  # last chunk without end
        {"text": "skip", "timestamp": (None, None)},
    ]
    words = speech.chunks_to_words(chunks)
    assert [w.text for w in words] == ["Hello", "world", "again"]
    assert words[1].start >= words[0].start  # clamped, never earlier than the previous word
    assert words[2].end > words[2].start
    assert all(isinstance(w, Word) for w in words)


def test_missing_backend_raises_clear_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(speech, "_backend", None)
    with pytest.raises(speech.SpeechUnavailableError):
        speech.transcribe("x.wav")
    assert not speech.is_available()


def test_zero_gpu_detection(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SPACES_ZERO_GPU", raising=False)
    assert not speech.on_zero_gpu()
    monkeypatch.setenv("SPACES_ZERO_GPU", "true")
    assert speech.on_zero_gpu()


def test_fake_backend_does_not_import_torch() -> None:
    """Tests and CI must stay light: importing speech with the fake backend never loads torch."""
    code = (
        "import os, sys; os.environ['POISE_SPEECH_BACKEND']='fake';"
        "import poise.core.speech as s; s.transcribe('x.wav');"
        "print('torch' in sys.modules)"
    )
    out = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=True, cwd=Path.cwd()
    )
    assert out.stdout.strip() == "False"


def test_whisper_backend_with_stubbed_pipeline(monkeypatch: pytest.MonkeyPatch) -> None:
    """Exercise the real Whisper code path with a stub pipeline (needs torch installed)."""
    pytest.importorskip("torch")

    seen: dict[str, object] = {}

    def fake_pipeline(task: str, **kwargs: object) -> object:
        seen.update(task=task, **kwargs)

        def run(audio: str, **call_kwargs: object) -> dict[str, object]:
            seen["call"] = call_kwargs
            return {
                "text": "hi there",
                "chunks": [
                    {"text": " hi", "timestamp": (0.0, 0.3)},
                    {"text": " there", "timestamp": (0.4, None)},
                ],
            }

        return run

    monkeypatch.delenv("SPACES_ZERO_GPU", raising=False)
    backend = speech._load_whisper(pipeline_factory=fake_pipeline)
    words = backend("clip.wav", "de")
    assert [w.text for w in words] == ["hi", "there"]
    assert seen["task"] == "automatic-speech-recognition"
    assert seen["device"] in {"cpu", "cuda"}
    call = seen["call"]
    assert isinstance(call, dict)
    assert call["return_timestamps"] == "word"
    assert call["generate_kwargs"] == {"task": "transcribe", "language": "de"}
