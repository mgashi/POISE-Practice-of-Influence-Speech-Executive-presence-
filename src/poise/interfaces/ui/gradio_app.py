"""Gradio UI, mounted on the FastAPI app at ``/``."""

from typing import cast

import gradio as gr
from fastapi import FastAPI

import poise


def build_ui() -> gr.Blocks:
    ui = gr.Blocks(title="POISE")
    with ui:
        gr.Markdown(
            "# POISE\n*Negotiate sharper. Speak calmer. Lead louder.*\n\n"
            f"Coming soon. Version `{poise.__version__}`."
        )
        with gr.Tab("Negotiation Arena"):
            gr.Markdown("Live sessions against AI role agents.")
        with gr.Tab("Calm and Slow"):
            gr.Markdown("Pace, pauses, fillers.")
        with gr.Tab("Leader Voice"):
            gr.Markdown("Exec pitch, hostile Q&A.")
    return ui


def mount_ui(app: FastAPI) -> FastAPI:
    return cast(FastAPI, gr.mount_gradio_app(app, build_ui(), path="/"))
