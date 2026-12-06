"""Golden-scenario evals: compare runs after changing prompts, role cards or metrics.

    python evals/run_evals.py --mock             # deterministic: scripted agent + rule-based coach
    python evals/run_evals.py                    # real LLM (needs HF_TOKEN), same scenarios
    python evals/run_evals.py --json out.json    # save results to diff against a previous run

Each scenario feeds scripted user turns with synthetic word timings (``wpm`` per turn, "..."
inserts a 1.8 s pause) through the real service: engine -> metrics -> coach. ``expect`` holds
[min, max] bounds for dotted result paths; violations make the run fail.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("POISE_SPEECH_BACKEND", "fake")  # evals never load Whisper

import yaml  # noqa: E402

from poise.core.coach import DIMENSIONS  # noqa: E402
from poise.core.config import Settings, get_settings  # noqa: E402
from poise.core.llm import ChatMessage, FakeLLM, LLMClient, build_llm  # noqa: E402
from poise.core.models import Pillar, Word  # noqa: E402
from poise.core.service import PoiseService, SessionResult  # noqa: E402

SCENARIOS = Path(__file__).resolve().parent / "scenarios"
PAUSE_TOKEN = "..."
PAUSE_S = 1.8


def synthetic_words(text: str, wpm: float) -> list[Word]:
    step = 60.0 / wpm
    words: list[Word] = []
    t = 0.0
    for token in text.split():
        if token == PAUSE_TOKEN:
            t += PAUSE_S
            continue
        words.append(Word(text=token, start=round(t, 3), end=round(t + step * 0.8, 3)))
        t += step
    return words


def mock_llm(scenario: dict[str, Any]) -> FakeLLM:
    """Scripted opponent + a rule-based coach that scores from the metrics in the prompt."""
    replies = iter(scenario.get("mock_agent_replies", []))

    def respond(messages: Sequence[ChatMessage]) -> str:
        if "communication coach" not in messages[0]["content"]:
            reply = next(replies, {"reply": "Go on.", "pushback": False})
            return json.dumps(reply)
        prompt = messages[1]["content"]
        pillar = next(p for p in Pillar if f"PILLAR: {p.value}" in prompt)
        metrics = json.loads(prompt.split("SPEECH METRICS (user only):\n", 1)[1] or "{}")
        return json.dumps(rule_based_debrief(pillar, metrics))

    return FakeLLM(responder=respond)


def rule_based_debrief(pillar: Pillar, m: dict[str, Any]) -> dict[str, Any]:
    wpm = m.get("wpm", 0)
    fillers = m.get("fillers", {}).get("per_minute", 0)
    long_pauses = m.get("pauses", {}).get("long_count", 0)
    delta = (m.get("pushback") or {}).get("delta_wpm", 0)

    def clamp(x: float) -> int:
        return max(1, min(5, round(x)))

    signals = {
        "pace": clamp(5 - abs(wpm - 145) / 15),
        "pauses": clamp(3 + min(long_pauses, 2)),
        "fillers": clamp(5 - fillers / 2),
        "composure_under_pushback": clamp(5 - max(delta, 0) / 10),
        "composure": clamp(5 - max(delta, 0) / 10),
        "brevity": clamp(5 - max(wpm - 160, 0) / 10),
    }
    scores = [
        {"dimension": d, "score": signals.get(d, clamp(4 - fillers / 3)), "evidence": []}
        for d in DIMENSIONS[pillar]
    ]
    return {
        "summary": f"Rule-based mock debrief ({wpm:.0f} WPM, {fillers:.1f} fillers/min).",
        "scores": scores,
        "improvements": [
            "Slow down under pressure.",
            "Replace fillers with pauses.",
            "Lead with the point.",
        ],
    }


def run_scenario(scenario: dict[str, Any], llm: LLMClient, settings: Settings) -> SessionResult:
    clips: dict[str, list[Word]] = {}

    def transcriber(path: str, language: str | None) -> list[Word]:
        return clips[path]

    service = PoiseService(settings, llm, transcriber=transcriber)
    pillar = Pillar(scenario["pillar"])
    view = service.start(pillar, role_id=scenario.get("role_id"), drill_id=scenario.get("drill_id"))
    for i, turn in enumerate(scenario["user_turns"]):
        path = f"{scenario['id']}-{i}.wav"
        clips[path] = synthetic_words(turn["text"], turn.get("wpm", 140))
        service.submit_audio(view.id, path)
    return service.finish(view.id)


def lookup(data: Any, dotted: str) -> Any:
    for key in dotted.split("."):
        if data is None:
            return None
        data = data.get(key) if isinstance(data, dict) else getattr(data, key, None)
    return data


def check(result: dict[str, Any], expect: dict[str, list[Any]]) -> list[str]:
    failures = []
    for path, (low, high) in expect.items():
        value = lookup(result, path)
        if (
            value is None
            or (low is not None and value < low)
            or (high is not None and value > high)
        ):
            failures.append(f"{path}={value} not in [{low}, {high}]")
    return failures


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--mock", action="store_true", help="scripted agent + rule-based coach")
    parser.add_argument("--json", type=Path, help="write results to this file")
    parser.add_argument("--only", help="run a single scenario by id")
    args = parser.parse_args(argv)

    settings = get_settings()
    rows, results, failed = [], {}, False
    for path in sorted(SCENARIOS.glob("*.yaml")):
        scenario = yaml.safe_load(path.read_text(encoding="utf-8"))
        if args.only and scenario["id"] != args.only:
            continue
        llm = mock_llm(scenario) if args.mock else build_llm(settings)
        result = run_scenario(scenario, llm, settings)
        data = result.model_dump(mode="json")
        problems = check(data, scenario.get("expect", {}))
        if result.coach_error:
            problems.append(f"coach: {result.coach_error}")
        failed |= bool(problems)
        report, debrief = data.get("report") or {}, data.get("debrief") or {}
        scores = {s["dimension"]: s["score"] for s in debrief.get("scores", [])}
        rows.append(
            [
                scenario["id"],
                scenario["pillar"],
                f"{report.get('wpm', 0):.0f}",
                f"{report.get('fillers', {}).get('per_minute', 0):.1f}",
                str(report.get("pauses", {}).get("long_count", 0)),
                f"{(report.get('pushback') or {}).get('delta_wpm', 0):+.0f}",
                f"{debrief.get('average', '-')}" if debrief else "-",
                " ".join(f"{k[:10]}={v}" for k, v in scores.items()),
                "FAIL: " + "; ".join(problems) if problems else "ok",
            ]
        )
        results[scenario["id"]] = {"result": data, "problems": problems}

    headers = ["scenario", "pillar", "wpm", "fill/min", "long", "push Δ", "avg", "scores", "check"]
    widths = [max(len(str(r[i])) for r in [headers, *rows]) for i in range(len(headers))]
    for row in [headers, ["-" * w for w in widths], *rows]:
        print("  ".join(str(c).ljust(w) for c, w in zip(row, widths, strict=True)))
    if args.json:
        args.json.write_text(json.dumps(results, indent=2, ensure_ascii=False))
        print(f"\nSaved results to {args.json}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
