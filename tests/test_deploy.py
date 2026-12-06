"""The Space is configured by README front matter and deployed by scripts/deploy_space.py."""

from __future__ import annotations

import importlib.util
import re
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parent.parent


def _load_script() -> Any:
    spec = importlib.util.spec_from_file_location("deploy_space", ROOT / "scripts/deploy_space.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_front_matter_is_valid_for_gradio_space() -> None:
    meta = _load_script().front_matter(ROOT / "README.md")
    assert meta["sdk"] == "gradio"
    assert meta["app_file"] == "main.py"
    assert meta["python_version"] in {"3.10", "3.12"}
    assert len(meta["short_description"]) <= 60


def test_sdk_version_matches_pinned_gradio() -> None:
    meta = _load_script().front_matter(ROOT / "README.md")
    pinned = re.search(r"^gradio==([\d.]+)", (ROOT / "requirements.txt").read_text(), re.M)
    assert pinned and pinned.group(1) == meta["sdk_version"]


def test_exactly_one_gpu_function() -> None:
    hits = [
        (p.relative_to(ROOT), line)
        for p in (ROOT / "poise").rglob("*.py")
        for line in p.read_text().splitlines()
        if line.lstrip().startswith("@spaces.GPU")
    ]
    assert len(hits) == 1 and hits[0][0] == Path("poise/core/speech.py")


def test_deploy_uploads_app_files(monkeypatch: pytest.MonkeyPatch) -> None:
    module = _load_script()
    uploaded: dict[str, Any] = {}

    class FakeApi:
        def __init__(self, token: str) -> None:
            uploaded["token"] = token

        def create_repo(self, repo_id: str, **kw: Any) -> None:
            uploaded["create"] = kw

        def upload_folder(self, folder_path: Path, **kw: Any) -> None:
            uploaded["files"] = sorted(
                str(p.relative_to(folder_path)) for p in Path(folder_path).rglob("*") if p.is_file()
            )
            uploaded["kw"] = kw

    monkeypatch.setattr(module, "HfApi", FakeApi)
    monkeypatch.setenv("HF_SPACE_ID", "me/poise")
    monkeypatch.setenv("HF_TOKEN", "hf_x")
    module.main()
    files = uploaded["files"]
    assert {"README.md", "main.py", "requirements.txt", "packages.txt"} <= set(files)
    assert "poise/core/speech.py" in files
    assert not any(f.startswith(("tests/", "evals/", ".github/")) for f in files)
    assert uploaded["create"]["space_sdk"] == "gradio"
    assert uploaded["create"]["private"] is True
