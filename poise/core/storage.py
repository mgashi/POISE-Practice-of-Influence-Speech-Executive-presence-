"""Persist finished sessions to a private Hugging Face Dataset repo.

Records are appended to a local JSONL file; ``huggingface_hub.CommitScheduler`` pushes the
folder to the dataset every few minutes in a background thread. Storage is off unless
``POISE_DATASET_REPO`` and ``HF_TOKEN`` are set, and tests never enable it.

What is stored: transcript, speech metrics, coach scores, pillar, scenario ID and version.
What is never stored: hidden role data (only the role ID/version), secrets. Raw audio only
when ``POISE_STORE_AUDIO=true``.
"""

from __future__ import annotations

import json
import shutil
import threading
import uuid
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any, Protocol

from poise.core.config import Settings
from poise.core.logging import get_logger, log_event

logger = get_logger(__name__)


class Scheduler(Protocol):
    lock: threading.Lock

    def trigger(self) -> Any: ...

    def stop(self) -> None: ...


SchedulerFactory = Callable[..., Scheduler]


def _hf_scheduler(**kwargs: Any) -> Scheduler:
    from huggingface_hub import CommitScheduler

    scheduler: Scheduler = CommitScheduler(**kwargs)
    return scheduler


class DatasetStorage:
    def __init__(
        self,
        repo_id: str,
        token: str,
        folder: Path,
        *,
        every_min: float = 5,
        store_audio: bool = False,
        scheduler_factory: SchedulerFactory = _hf_scheduler,
    ) -> None:
        self._folder = folder
        self._store_audio = store_audio
        (folder / "sessions").mkdir(parents=True, exist_ok=True)
        # One file per process avoids write conflicts between replicas/restarts.
        self._file = folder / "sessions" / f"{uuid.uuid4().hex}.jsonl"
        self._scheduler = scheduler_factory(
            repo_id=repo_id,
            repo_type="dataset",
            folder_path=folder,
            path_in_repo="data",
            every=every_min,
            private=True,
            token=token,
        )
        log_event(logger, "storage_enabled", repo=repo_id, every_min=every_min, audio=store_audio)

    def save(self, record: dict[str, Any], audio_paths: Sequence[str] = ()) -> None:
        line = json.dumps(record, ensure_ascii=False, default=str)
        with self._scheduler.lock:
            with self._file.open("a", encoding="utf-8") as fh:
                fh.write(line + "\n")
            if self._store_audio and audio_paths:
                target = self._folder / "audio" / str(record.get("session_id", "unknown"))
                target.mkdir(parents=True, exist_ok=True)
                for i, src in enumerate(audio_paths):
                    path = Path(src)
                    if path.is_file():
                        shutil.copy2(path, target / f"{i:02d}{path.suffix}")

    def flush(self) -> None:
        """Push pending records now (called on shutdown)."""
        try:
            self._scheduler.trigger().result(timeout=60)
        except Exception:
            log_event(logger, "storage_flush_failed")


def build_storage(
    settings: Settings, scheduler_factory: SchedulerFactory = _hf_scheduler
) -> DatasetStorage | None:
    if not settings.dataset_repo:
        return None
    if settings.hf_token is None:
        log_event(logger, "storage_disabled", reason="HF_TOKEN missing")
        return None
    return DatasetStorage(
        settings.dataset_repo,
        settings.hf_token.get_secret_value(),
        Path(settings.storage_dir),
        every_min=settings.storage_every_min,
        store_audio=settings.store_audio,
        scheduler_factory=scheduler_factory,
    )
