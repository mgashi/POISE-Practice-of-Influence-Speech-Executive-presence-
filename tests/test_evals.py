from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parent.parent


def _runner() -> Any:
    spec = importlib.util.spec_from_file_location("run_evals", ROOT / "evals/run_evals.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_golden_scenarios_cover_every_pillar() -> None:
    import yaml

    pillars = {
        yaml.safe_load(p.read_text())["pillar"] for p in (ROOT / "evals/scenarios").glob("*.yaml")
    }
    assert pillars == {"negotiation", "calm", "leader"}


def test_mock_evals_pass(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    out = tmp_path / "results.json"
    assert _runner().main(["--mock", "--json", str(out)]) == 0
    assert "calm_pushback" in capsys.readouterr().out
    assert out.exists()


def test_synthetic_words_insert_pauses() -> None:
    words = _runner().synthetic_words("a ... b", wpm=120)
    assert words[1].start - words[0].end > 1.5
