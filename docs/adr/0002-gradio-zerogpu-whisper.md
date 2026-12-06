# ADR 0002: Gradio SDK on ZeroGPU with transformers Whisper

- Status: accepted
- Date: 2026-12-06

## Context

POISE needs a GPU for speech-to-text, but only for a few seconds per answer. Hugging Face
offers this for free through **ZeroGPU**, which only works with Spaces that use the **Gradio
SDK**. The earlier skeleton ran FastAPI in a Docker Space, which would need paid GPU hardware.

## Decision

1. **Gradio SDK Space, `app_file: main.py`.** `main.py` builds a FastAPI app and mounts the
   Gradio UI at `/` (`gr.mount_gradio_app`). FastAPI stays for `/health`, `/docs` and the REST API.
2. **Exactly one `@spaces.GPU` function:** `poise.core.speech.transcribe`. The model loads at
   import time, as ZeroGPU expects. Off ZeroGPU the decorator does nothing and the code runs
   on CPU with a smaller Whisper model.
3. **transformers Whisper pipeline**, not faster-whisper. ZeroGPU attaches the GPU by
   patching PyTorch CUDA calls, and CTranslate2-based faster-whisper bypasses PyTorch.
   transformers also gives word timestamps directly (`return_timestamps="word"`).
4. **LLM through Hugging Face Inference Providers** (`InferenceClient`). No local LLM, so
   the GPU budget goes only to speech.
5. **Fallback serve mode:** `POISE_SERVE_MODE=gradio` runs `demo.launch()` and exposes the
   same operations as Gradio API endpoints, in case mounting under FastAPI breaks on ZeroGPU.
6. **Docker stays.** The same `main.py` runs from the `Dockerfile` for Docker Spaces, GHCR and
   Azure. Switching only needs `sdk: docker` in the README front matter.

## Consequences

- Free GPU transcription, with ZeroGPU's per-user daily quota.
- The REST audio endpoint is disabled on ZeroGPU (`501`), because GPU quota is tied to Gradio's
  request context. Voice input on ZeroGPU goes through the UI; text turns work everywhere.
- `requirements.txt` is exported from `uv.lock` (without CUDA wheels, which the Space provides)
  and CI checks that the two match.
- The core stays framework-free, so moving off Gradio later affects only `poise/ui` and `main.py`.
