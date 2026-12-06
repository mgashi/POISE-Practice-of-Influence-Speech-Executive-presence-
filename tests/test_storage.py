from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any, ClassVar

from poise.core.config import Settings
from poise.core.storage import DatasetStorage, build_storage


class FakeScheduler:
    instances: ClassVar[list[FakeScheduler]] = []

    def __init__(self, **kwargs: Any) -> None:
        self.kwargs = kwargs
        self.lock = threading.Lock()
        self.triggered = 0
        FakeScheduler.instances.append(self)

    def trigger(self) -> Any:
        self.triggered += 1

        class Done:
            def result(self, timeout: float | None = None) -> None:
                return None

        return Done()

    def stop(self) -> None:
        pass


def _settings(**kw: Any) -> Settings:
    return Settings(_env_file=None, **kw)  # type: ignore[call-arg]


def test_disabled_by_default() -> None:
    assert build_storage(_settings()) is None


def test_disabled_without_token(tmp_path: Path) -> None:
    settings = _settings(dataset_repo="me/poise-sessions", storage_dir=str(tmp_path))
    assert build_storage(settings, scheduler_factory=FakeScheduler) is None


def test_writes_jsonl_to_private_dataset(tmp_path: Path) -> None:
    settings = _settings(
        dataset_repo="me/poise-sessions", HF_TOKEN="hf_test123456", storage_dir=str(tmp_path)
    )
    storage = build_storage(settings, scheduler_factory=FakeScheduler)
    assert isinstance(storage, DatasetStorage)
    sched = FakeScheduler.instances[-1]
    assert sched.kwargs["private"] is True
    assert sched.kwargs["repo_type"] == "dataset"
    assert sched.kwargs["repo_id"] == "me/poise-sessions"

    storage.save({"session_id": "a", "pillar": "calm"})
    storage.save({"session_id": "b", "pillar": "leader"})
    files = list((tmp_path / "sessions").glob("*.jsonl"))
    assert len(files) == 1
    lines = [json.loads(x) for x in files[0].read_text().splitlines()]
    assert [r["session_id"] for r in lines] == ["a", "b"]
    storage.flush()
    assert sched.triggered == 1


def test_audio_is_not_stored_by_default(tmp_path: Path) -> None:
    clip = tmp_path / "clip.wav"
    clip.write_bytes(b"RIFF")
    storage = DatasetStorage("me/x", "t", tmp_path / "data", scheduler_factory=FakeScheduler)
    storage.save({"session_id": "s1"}, audio_paths=[str(clip)])
    assert not (tmp_path / "data" / "audio").exists()


def test_audio_stored_when_enabled(tmp_path: Path) -> None:
    clip = tmp_path / "clip.webm"
    clip.write_bytes(b"data")
    storage = DatasetStorage(
        "me/x", "t", tmp_path / "data", store_audio=True, scheduler_factory=FakeScheduler
    )
    storage.save({"session_id": "s1"}, audio_paths=[str(clip)])
    assert (tmp_path / "data" / "audio" / "s1" / "00.webm").read_bytes() == b"data"
