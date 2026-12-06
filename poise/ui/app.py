"""Gradio Blocks UI. Holds only public data; hidden session state stays in poise.core."""

from __future__ import annotations

import gradio as gr

import poise


def build_ui() -> gr.Blocks:
    demo = gr.Blocks(title="POISE")
    with demo:
        gr.Markdown(
            "# POISE\n*Negotiate sharper. Speak calmer. Lead louder.*  \n"
            f"<sub>v{poise.__version__}</sub>"
        )
        with gr.Tab("Arena"):
            gr.Markdown("Negotiate live against AI opponents.")
        with gr.Tab("Calm & Slow"):
            gr.Markdown("Pace, pauses and filler words.")
        with gr.Tab("Leader Voice"):
            gr.Markdown("Clarity, decisiveness, brevity.")
        with gr.Tab("History"):
            gr.Markdown("Your past sessions.")
    return demo
