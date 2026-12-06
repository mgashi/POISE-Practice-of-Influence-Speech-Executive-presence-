"""Gradio Blocks UI: Arena | Calm & Slow | Leader Voice | History.

Browser state (``gr.State``) holds only the session ID. Everything shown comes from
``PublicSessionView`` / ``SessionResult``; hidden role data never reaches this module.
"""

from __future__ import annotations

from typing import Any

import gradio as gr

import poise
from poise.core.config import Settings
from poise.core.metrics import SpeechReport
from poise.core.models import Pillar
from poise.core.service import PoiseService, SessionResult
from poise.core.session import PublicSessionView, SessionNotFoundError

GPU_QUEUE = "gpu"  # all events that may transcribe share one GPU slot

Chat = list[dict[str, str]]


# --- rendering (pure, unit-testable) ---------------------------------------------------------


def chat_messages(view: PublicSessionView) -> Chat:
    return [
        {"role": "assistant" if t.speaker == "agent" else "user", "content": t.text}
        for t in view.turns
    ]


def render_metrics(report: SpeechReport | None) -> str:
    if report is None:
        return "_Speak (record audio) to get pace, pause and filler metrics._"
    lines = [
        "| Metric | Value |",
        "|---|---|",
        f"| Words per minute | {report.wpm:.0f} |",
        f"| Pauses (> 0.3 s) | {report.pauses.count} (mean {report.pauses.mean_s:.1f} s) |",
        f"| Long pauses (> 1.5 s) | {report.pauses.long_count} |",
        f"| Fillers per minute | {report.fillers.per_minute:.1f} |",
    ]
    if report.fillers.by_filler:
        fillers = ", ".join(f"{k} x{v}" for k, v in report.fillers.by_filler.items())
        lines.append(f"| Fillers used | {fillers} |")
    if report.pushback:
        pb = report.pushback
        lines.append(
            f"| Speed-up under pushback | {pb.delta_wpm:+.0f} WPM ({pb.delta_pct:+.0f}%) |"
        )
    return "\n".join(lines)


def render_result(result: SessionResult) -> str:
    parts = ["## Debrief"]
    if result.debrief:
        d = result.debrief
        parts += [d.summary, "", "| Dimension | Score | Evidence |", "|---|---|---|"]
        for s in d.scores:
            evidence = "<br>".join(f"“{q}”" for q in s.evidence) or "—"
            parts.append(
                f"| {s.dimension.replace('_', ' ')} | {'●' * s.score}{'○' * (5 - s.score)} | {evidence} |"
            )
        parts += [
            "",
            "**Top 3 improvements**",
            *[f"{i}. {x}" for i, x in enumerate(d.improvements, 1)],
        ]
    elif result.coach_error:
        parts.append(f"_Coach unavailable: {result.coach_error}_")
    else:
        parts.append("_No answers yet, so there is nothing to debrief._")
    parts += ["", "### Speech metrics", render_metrics(result.report)]
    return "\n".join(parts)


# --- UI --------------------------------------------------------------------------------------


def build_ui(service: PoiseService, settings: Settings, speech_available: bool) -> gr.Blocks:
    demo = gr.Blocks(title="POISE")
    with demo:
        gr.Markdown(
            "# POISE\n*Negotiate sharper. Speak calmer. Lead louder.*  "
            f"<sub>v{poise.__version__}</sub>"
        )
        if not speech_available:
            gr.Markdown("> Speech recognition is unavailable on this server. Type your answers.")
        with gr.Tab("Arena"):
            _arena_tab(service)
        with gr.Tab("Calm & Slow"):
            _drill_tab(service, Pillar.CALM)
        with gr.Tab("Leader Voice"):
            _drill_tab(service, Pillar.LEADER)
        with gr.Tab("History"):
            _history_tab(service)
    demo.queue(
        default_concurrency_limit=settings.queue_concurrency, max_size=settings.queue_max_size
    )
    return demo


def _conversation(service: PoiseService, start_fn: Any, start_inputs: list[Any]) -> None:
    """Shared chat area: start, answer by voice or text, finish with a debrief."""
    session_id = gr.State("")
    start = gr.Button("Start", variant="primary")
    chat = gr.Chatbot(label="Conversation", height=360)
    with gr.Row():
        audio = gr.Audio(sources=["microphone", "upload"], type="filepath", label="Answer by voice")
        text = gr.Textbox(label="…or type your answer", lines=3)
    with gr.Row():
        send = gr.Button("Send answer")
        finish = gr.Button("Finish & debrief", variant="secondary")
    result_md = gr.Markdown()

    def on_start(*args: Any) -> tuple[str, Chat, str]:
        view = start_fn(*args)
        return view.id, chat_messages(view), ""

    def on_send(sid: str, audio_path: str | None, typed: str) -> tuple[Chat, None, str]:
        if not sid:
            raise gr.Error("Press Start first.")
        try:
            if audio_path:
                view = service.submit_audio(sid, audio_path)
            else:
                view = service.submit_text(sid, typed or "")
        except SessionNotFoundError as exc:
            raise gr.Error("Session expired. Press Start to begin again.") from exc
        except (ValueError, RuntimeError) as exc:
            raise gr.Error(str(exc)) from exc
        return chat_messages(view), None, ""

    def on_finish(sid: str) -> tuple[str, str]:
        if not sid:
            raise gr.Error("Press Start first.")
        try:
            return "", render_result(service.finish(sid))
        except SessionNotFoundError as exc:
            raise gr.Error("Session expired. Press Start to begin again.") from exc

    start.click(on_start, start_inputs, [session_id, chat, result_md], api_visibility="private")
    send.click(
        on_send,
        [session_id, audio, text],
        [chat, audio, text],
        concurrency_id=GPU_QUEUE,
        concurrency_limit=1,
        api_visibility="private",
    )
    finish.click(on_finish, [session_id], [session_id, result_md], api_visibility="private")


def _arena_tab(service: PoiseService) -> None:
    roles = service.roles()
    choices = [(f"{r.name} — {r.title}", r.id) for r in roles]
    gr.Markdown("Negotiate live against an AI opponent. They have hidden goals and limits.")
    role = gr.Dropdown(choices=choices, value=roles[0].id if roles else None, label="Opponent")
    briefing = gr.Markdown(_briefing(service, roles[0].id) if roles else "")
    role.change(lambda rid: _briefing(service, rid), role, briefing, api_visibility="private")
    _conversation(service, lambda rid: service.start(Pillar.NEGOTIATION, role_id=rid), [role])


def _briefing(service: PoiseService, role_id: str) -> str:
    role = next((r for r in service.roles() if r.id == role_id), None)
    if role is None:
        return ""
    return f"**{role.name}**, {role.title}. _{role.summary}_\n\n{role.briefing}\n\n**Your goal:** {role.user_goal}"


def _drill_tab(service: PoiseService, pillar: Pillar) -> None:
    drills = service.drills(pillar)
    intro = {
        Pillar.CALM: "Train pace, pauses and fillers, and keep your pace when someone pushes back.",
        Pillar.LEADER: "Train clarity, decisiveness and brevity. End sentences firmly.",
    }[pillar]
    gr.Markdown(intro)
    drill = gr.Dropdown(
        choices=[(d.title, d.id) for d in drills],
        value=drills[0].id if drills else None,
        label="Drill",
    )
    instructions = gr.Markdown(drills[0].instructions if drills else "")
    lookup = {d.id: d.instructions for d in drills}
    drill.change(lambda did: lookup.get(did, ""), drill, instructions, api_visibility="private")
    _conversation(service, lambda did: service.start(pillar, drill_id=did), [drill])


def _history_tab(service: PoiseService) -> None:
    headers = ["Finished", "Pillar", "Scenario", "Turns", "WPM", "Avg score"]
    table = gr.Dataframe(headers=headers, interactive=False, wrap=True)
    refresh = gr.Button("Refresh")

    def rows() -> list[list[Any]]:
        import time

        return [
            [
                time.strftime("%Y-%m-%d %H:%M", time.localtime(h.finished_at)),
                h.pillar.value,
                h.scenario,
                h.turns,
                round(h.wpm) if h.wpm else "",
                h.average_score if h.average_score is not None else "",
            ]
            for h in service.history()
        ]

    refresh.click(rows, None, table, api_visibility="private")
