---
title: POISE
emoji: 🎤
colorFrom: indigo
colorTo: gray
sdk: gradio
sdk_version: 6.33.0
python_version: "3.12"
app_file: main.py
pinned: false
short_description: Negotiate sharper. Speak calmer. Lead louder.
---

<div align="center">

# POISE

**Practice of Influence, Speech & Executive presence**

*Negotiate sharper. Speak calmer. Lead louder.*

[![CI](https://github.com/mgashi/POISE-Practice-of-Influence-Speech-Executive-presence-/actions/workflows/ci.yml/badge.svg)](https://github.com/mgashi/POISE-Practice-of-Influence-Speech-Executive-presence-/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.10%2B-blue)
![Gradio](https://img.shields.io/badge/Gradio-6-orange)
![Hugging Face Spaces](https://img.shields.io/badge/Hugging%20Face-ZeroGPU%20Space-yellow)

</div>

POISE is a personal training studio for high-stakes conversations. Rehearse out loud against AI
opponents and scripted drills, get your speech measured, and receive a structured debrief from
an AI coach.

## Three pillars

| Pillar | What you train | Coach scores |
|---|---|---|
| 🤝 **Negotiation Arena** | Live negotiation against AI opponents with hidden goals and walk-away limits | outcome · composure · assertiveness · clarity |
| 🧘 **Calm & Slow** | Pace, pauses and fillers, and staying slow when you get pushback | pace · pauses · fillers · composure under pushback |
| 🎤 **Leader Voice** | Elevator pitch, delivering bad news, hostile Q&A | clarity · decisiveness · brevity · sentence endings |

Measured from word timestamps: words per minute (overall and rolling), pauses (long > 1.5 s),
filler rate (English and German) and how much you speed up in the 20 s after pushback.

## Architecture

```
main.py ── FastAPI app ─┬─ /health, /api/*    (poise/api)
                        └─ Gradio UI at /     (poise/ui)
                                 │
                        PoiseService          (poise/core/service.py)
     ┌───────────┬───────────┬───┴──────┬────────────┬──────────────┐
  agents/     drills/     coach.py   metrics.py   speech.py      storage.py
  YAML role   YAML        LLM →      pure         @spaces.GPU    private HF
  cards +     drills      Debrief    functions    Whisper        dataset (opt-in)
  LLM engine                                      transcribe()
```

- **`poise/core` is plain Python.** No Gradio or FastAPI imports (enforced by a test), so the same
  logic serves the UI, the REST API and the tests.
- **Hidden opponent data never leaves the server.** The browser only holds a session ID.
- **One GPU function.** Only `speech.transcribe` runs under `@spaces.GPU`. Locally it falls back to CPU.

Full details, including the architecture style and the design patterns used:
[`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

## Run locally

Requires Python 3.10+ and [uv](https://docs.astral.sh/uv/). `ffmpeg` is needed for voice input.

```bash
uv sync --extra speech
```

```bash
HF_TOKEN=hf_... uv run python main.py
```

Open http://localhost:7860 for the UI and http://localhost:7860/docs for the API.

To try it without a token or model download, use the offline fakes:

```bash
POISE_LLM_BACKEND=fake POISE_SPEECH_BACKEND=fake uv run python main.py
```

### With Docker

```bash
docker build -t poise .
```

```bash
docker run --rm -p 7860:7860 -e HF_TOKEN=hf_... poise
```

Or `docker compose watch` for live code sync during development.

## Deploy to Hugging Face Spaces

The README front matter configures the Space (`sdk: gradio`, `app_file: main.py`).

1. Create a **private** Space with the Gradio SDK and select **ZeroGPU** hardware (needs a PRO
   or organisation plan; CPU basic also works, with slower transcription).
2. In the Space settings, add the secret `HF_TOKEN` and, optionally, the variables below.
3. Deploy:
   - **CI (recommended):** add the `HF_TOKEN` secret and `HF_SPACE_ID` variable to the GitHub
     `staging` environment. Every merge to `main` deploys via `deploy-staging.yml`.
   - **Manually:**

     ```bash
     HF_TOKEN=hf_... HF_SPACE_ID=you/poise uv run --with huggingface_hub python scripts/deploy_space.py
     ```

If FastAPI mounting misbehaves on ZeroGPU, set `POISE_SERVE_MODE=gradio`. The app then runs
Gradio only and exposes the API as Gradio endpoints.

## Configuration

All settings come from environment variables. Secrets are never stored in code or logs.

| Variable | Default | Purpose |
|---|---|---|
| `HF_TOKEN` | – | **Secret.** Inference Providers and dataset storage |
| `POISE_LLM_MODEL` | `meta-llama/Llama-3.3-70B-Instruct` | Chat model for opponents and coach |
| `POISE_LLM_PROVIDER` | `auto` | Inference provider |
| `POISE_LLM_TEMPERATURE` / `POISE_LLM_COACH_TEMPERATURE` | `0.7` / `0.2` | Sampling temperature |
| `POISE_LLM_MAX_TOKENS` | `600` | Max tokens per reply |
| `POISE_LLM_TIMEOUT_S` / `POISE_LLM_MAX_RETRIES` | `30` / `2` | Timeout and retries on transient errors |
| `POISE_LLM_BACKEND` | `hf` | `fake` for offline use and tests |
| `POISE_SPEECH_BACKEND` | `whisper` | `fake` for offline use and tests |
| `POISE_WHISPER_MODEL` | auto | `whisper-large-v3-turbo` on GPU, `whisper-base` on CPU |
| `POISE_GPU_DURATION_S` | `30` | ZeroGPU time budget per transcription |
| `POISE_DATASET_REPO` | – | Private HF dataset for session records; storage is off if unset |
| `POISE_STORAGE_EVERY_MIN` | `5` | How often records are committed |
| `POISE_STORE_AUDIO` | `false` | Also upload raw audio (off by default) |
| `POISE_QUEUE_CONCURRENCY` / `POISE_QUEUE_MAX_SIZE` | `2` / `20` | Gradio queue limits |
| `POISE_SESSION_TTL_MIN` | `60` | Unfinished sessions expire after this |
| `POISE_SERVE_MODE` | `mounted` | `gradio` = Gradio-only fallback |
| `POISE_UI_ENABLED` | `true` | Serve the API only |
| `POISE_LOG_LEVEL` / `POISE_PORT` | `INFO` / `7860` | Logging and port |

## Privacy (GDPR)

Voice recordings are personal data, and voice can be biometric data.

- **No storage by default.** Sessions live in memory and are deleted after the debrief or after
  `POISE_SESSION_TTL_MIN`.
- **Opt-in storage:** with `POISE_DATASET_REPO` set, transcripts, metrics and debriefs go to a
  **private** dataset you control. Raw audio is stored only with `POISE_STORE_AUDIO=true`.
- **Third parties:** transcripts are sent to the configured Hugging Face Inference Provider to
  generate replies and debriefs. Check that provider's terms before using real business content.
- **Logs** contain session IDs, timings and scores, but never transcripts, hidden role data or tokens.
- If you run POISE for other people, you are the data controller: tell users what is processed
  and why, get consent before recording, and honour deletion requests (delete their records from
  the dataset).

## Development

```bash
uv run pytest
```

```bash
uv run python evals/run_evals.py --mock
```

Lint and format with `ruff` and `black`, type-check with `mypy` (all run in CI and pre-commit).
See [CONTRIBUTING.md](CONTRIBUTING.md) for the workflow:
`branch → pull request → CI → main → staging Space → release`.

## Roadmap

- [x] Architecture, CI/CD and Docker
- [x] Gradio + ZeroGPU Space with FastAPI, three pillars end to end
- [ ] Progress charts across sessions
- [ ] More opponents and drills (German content)
- [ ] Optional text-to-speech for opponents
