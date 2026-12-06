"""Speech-to-text with word timestamps. The app's only GPU entry point.

ZeroGPU conventions:
  * the model is loaded once at import time (module level) and moved to "cuda"; on ZeroGPU
    the GPU is only really attached while a ``@spaces.GPU`` function runs;
  * ``transcribe`` is the single ``@spaces.GPU`` function, with a short duration.

Outside ZeroGPU, ``import spaces`` and the decorator are no-ops, so the same code runs on a
CPU (smaller default model) for local development, Docker and CPU Spaces.

Backends (``POISE_SPEECH_BACKEND``):
  * ``whisper``: transformers Whisper pipeline (needs the ``speech`` extra: torch, transformers)
  * ``fake``: deterministic words, no torch; used by tests, evals and UI development

Why transformers rather than faster-whisper: ZeroGPU works by patching PyTorch's CUDA calls.
transformers Whisper is plain PyTorch; faster-whisper runs on CTranslate2, which bypasses
that mechanism and is known to break on ZeroGPU. See docs/adr/0002.
"""

from __future__ import annotations

import os
from collections.abc import Callable, Iterable, Mapping
from pathlib import Path
from typing import Any

import spaces

from poise.core.config import get_settings
from poise.core.logging import get_logger, log_event
from poise.core.models import Word

logger = get_logger(__name__)

GPU_MODEL = "openai/whisper-large-v3-turbo"
CPU_MODEL = "openai/whisper-base"
MIN_WORD_S = 0.05


class SpeechUnavailableError(RuntimeError):
    """Speech recognition is not configured or failed to load."""


Backend = Callable[[str, "str | None"], list[Word]]


# --- pure helpers (unit-tested) --------------------------------------------------------------


def on_zero_gpu() -> bool:
    return os.environ.get("SPACES_ZERO_GPU", "").lower() in {"1", "true"}


def chunks_to_words(chunks: Iterable[Mapping[str, Any]]) -> list[Word]:
    """Convert transformers ``return_timestamps="word"`` chunks into ``Word`` objects.

    Chunks look like ``{"text": " hello", "timestamp": (0.0, 0.42)}``. The end of the last
    chunk can be ``None``; timestamps can be slightly out of order across 30 s windows.
    """
    words: list[Word] = []
    for chunk in chunks:
        text = str(chunk.get("text", "")).strip()
        start, end = chunk.get("timestamp", (None, None))
        if not text or start is None:
            continue
        start = max(0.0, float(start))
        if words and start < words[-1].start:
            start = words[-1].start
        end = float(end) if end is not None else start + MIN_WORD_S
        words.append(Word(text=text, start=start, end=max(end, start + MIN_WORD_S)))
    return words


def fake_words(audio_path: str, language: str | None = None) -> list[Word]:
    """Deterministic transcript: the text of ``<audio>.txt`` if it exists, else a fixed line.

    One word every 0.4 s (150 WPM).
    """
    sidecar = Path(audio_path).with_suffix(".txt")
    text = (
        sidecar.read_text(encoding="utf-8")
        if sidecar.is_file()
        else "Thank you, um, I think our offer is fair and I am confident about the value."
    )
    return [
        Word(text=token, start=round(i * 0.4, 3), end=round(i * 0.4 + 0.3, 3))
        for i, token in enumerate(text.split())
    ]


# --- backends ------------------------------------------------------------------------------


def _load_whisper(pipeline_factory: Callable[..., Any] | None = None) -> Backend:
    """Load the Whisper pipeline. ``pipeline_factory`` defaults to ``transformers.pipeline``."""
    try:
        import torch

        if pipeline_factory is None:
            from transformers import pipeline

            pipeline_factory = pipeline
    except ImportError as exc:  # pragma: no cover - depends on installed extras
        raise SpeechUnavailableError(
            "Whisper needs the 'speech' extra (torch, transformers). "
            "Install it or set POISE_SPEECH_BACKEND=fake."
        ) from exc

    settings = get_settings()
    use_gpu = on_zero_gpu() or torch.cuda.is_available()
    device = "cuda" if use_gpu else "cpu"
    model_id = settings.whisper_model or (GPU_MODEL if use_gpu else CPU_MODEL)
    factory: Callable[..., Any] = pipeline_factory
    asr = factory(
        "automatic-speech-recognition",
        model=model_id,
        dtype=torch.float16 if use_gpu else torch.float32,
        device=device,
    )
    log_event(logger, "speech_model_loaded", model=model_id, device=device)

    def run(audio_path: str, language: str | None) -> list[Word]:
        generate_kwargs: dict[str, Any] = {"task": "transcribe"}
        if language:
            generate_kwargs["language"] = language
        result: dict[str, Any] = asr(
            audio_path,
            return_timestamps="word",
            chunk_length_s=30,
            batch_size=8,
            generate_kwargs=generate_kwargs,
        )
        return chunks_to_words(result.get("chunks", []))

    return run


def _build_backend() -> Backend | None:
    name = get_settings().speech_backend
    if name == "fake":
        return fake_words
    if name == "whisper":
        try:
            return _load_whisper()
        except Exception as exc:  # keep the app up; the UI shows a clear message
            log_event(logger, "speech_unavailable", error=type(exc).__name__, detail=str(exc))
            return None
    raise ValueError(f"Unknown speech backend: {name!r}")


# Module level, as ZeroGPU expects: load once at startup, outside the GPU function.
_backend: Backend | None = _build_backend()


@spaces.GPU(duration=get_settings().gpu_duration_s)  # type: ignore[untyped-decorator,unused-ignore]
def transcribe(audio_path: str, language: str | None = None) -> list[Word]:
    """Transcribe an audio file into words with start/end timestamps (seconds)."""
    if _backend is None:
        raise SpeechUnavailableError("Speech recognition is not available on this server.")
    return _backend(audio_path, language)


def is_available() -> bool:
    return _backend is not None
