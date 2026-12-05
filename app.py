"""Hugging Face Space entry point. Placeholder until the UI layer is built."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "src"))

import gradio as gr

import poise

with gr.Blocks(title="POISE") as demo:
    gr.Markdown(
        f"# POISE\n*Negotiate sharper. Speak calmer. Lead louder.*\n\n"
        f"Coming soon. Version `{poise.__version__}`."
    )

if __name__ == "__main__":
    demo.launch()
