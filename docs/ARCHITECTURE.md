# POISE architecture

POISE trains three skills: negotiating (Negotiation Arena), calm delivery (Calm & Slow) and
executive presence (Leader Voice). This document explains how the code is organised, which
architecture style and design patterns it uses and why, and how to extend it.

Contents:

1. [Goals and constraints](#1-goals-and-constraints)
2. [Architecture framework](#2-architecture-framework)
3. [Module map](#3-module-map)
4. [Runtime flows](#4-runtime-flows)
5. [Design patterns](#5-design-patterns)
6. [Security and privacy by design](#6-security-and-privacy-by-design)
7. [Deployment topology](#7-deployment-topology)
8. [Quality: tests and evals](#8-quality-tests-and-evals)
9. [How to extend](#9-how-to-extend)
10. [Decision records](#10-decision-records)

## 1. Goals and constraints

| Goal / constraint | Consequence in the design |
|---|---|
| Run free on Hugging Face: Gradio SDK on ZeroGPU | `main.py` at the repo root, `requirements.txt`, README front matter. Exactly one `@spaces.GPU` function. |
| Don't lock the app into Gradio | All logic lives in a framework-free core. Gradio and FastAPI are thin shells around it. |
| Switch back to Docker (HF PRO, Azure) by changing metadata only | One `Dockerfile` runs the same `main.py`. Only `sdk:` in the README changes. |
| Opponents keep secrets | Hidden goals and limits exist only in server-side objects that are never serialised. |
| Measurable coaching | Speech metrics are pure, fully tested functions. The coach returns validated, structured output. |
| Changes to prompts or roles must be comparable | Golden-scenario evals with a deterministic mock mode. |

## 2. Architecture framework

### Style: functional core, imperative shell (a light form of ports and adapters)

```mermaid
flowchart TB
  subgraph Shell["Interfaces (imperative shell)"]
    UI["poise/ui/app.py<br/>Gradio Blocks"]
    API["poise/api/routes.py<br/>FastAPI router"]
    GAPI["poise/api/gradio_api.py<br/>fallback API"]
  end
  MAIN["main.py<br/>composition root"] --> UI & API & GAPI
  MAIN --> SVC
  UI & API & GAPI --> SVC["poise/core/service.py<br/>application service"]
  subgraph Core["poise/core (no gradio / fastapi imports)"]
    SVC --> ENG["agents/engine.py<br/>Negotiation + Drill engines"]
    SVC --> COACH["coach.py"]
    SVC --> MET["metrics.py<br/>pure functions"]
    SVC --> STORE["session.py<br/>SessionStore"]
    ENG --> CARDS["agents/roles/*.yaml<br/>drills/*.yaml"]
    ENG & COACH --> LLM["llm.py · LLMClient port"]
    SVC --> SPEECH["speech.py · transcribe()"]
    SVC --> SINK["storage.py · SessionSink port"]
  end
  LLM -.adapter.-> HF["HF Inference Providers"]
  SPEECH -.adapter.-> WH["transformers Whisper<br/>@spaces.GPU"]
  SINK -.adapter.-> DS["private HF Dataset<br/>CommitScheduler"]
```

**The dependency rule:** arrows point inward only.

- `poise/core` never imports `gradio`, `fastapi`, `starlette` or `uvicorn`. `tests/test_architecture.py` enforces this.
- The UI and API depend on the core, never the other way round.
- `main.py` is the only module that knows about every part.

**Why this style:** POISE has to live inside one framework (Gradio on ZeroGPU) without belonging to it. With the logic in a plain-Python core:

- the same workflow serves the Gradio UI, the REST API and the fallback Gradio API without duplication;
- the core is unit-testable with no server, GPU, model or network;
- replacing Gradio (for example with a React front end on the REST API) touches only `poise/ui`.

**Why only "light" ports and adapters:** full hexagonal architecture would add an interface and adapter package for everything. Here a port exists only where an external system can be swapped or must be faked: the LLM, speech, storage and the scheduler. The rest is plain modules. This keeps the codebase small (about 2,300 lines) and easy to navigate.

### Layers

| Layer | Modules | Responsibility | May import |
|---|---|---|---|
| Composition root | `main.py` | Read settings, build adapters, wire service, UI and API; choose the serve mode | everything |
| Interfaces | `poise/ui`, `poise/api` | Translate HTTP/UI events into service calls; render public data | core, gradio/fastapi |
| Application service | `poise/core/service.py` | Session workflow: start, answer by voice or text, finish, history, persistence | domain + ports |
| Domain | `agents/`, `drills/`, `coach.py`, `metrics.py`, `session.py`, `models.py` | Rules of the three pillars | models, ports |
| Ports and adapters | `llm.py`, `speech.py`, `storage.py` | Talk to external systems behind small interfaces | huggingface_hub, transformers |
| Cross-cutting | `config.py`, `logging.py` | Settings from the environment; structured, redacted logs | pydantic-settings |

## 3. Module map

```
main.py                      composition root, serve modes, uvicorn entry point
poise/
├── api/
│   ├── routes.py            REST: /health, /api/session, /api/turn, /api/turn/audio, /api/debrief
│   └── gradio_api.py        same operations as Gradio endpoints (POISE_SERVE_MODE=gradio)
├── ui/app.py                Gradio Blocks: Arena | Calm & Slow | Leader Voice | History
└── core/
    ├── config.py            Settings (env only), secrets as SecretStr
    ├── logging.py           JSON logs, redaction of sensitive keys, token masking
    ├── models.py            Word, Turn, Pillar
    ├── session.py           Session (hidden role inside), PublicSessionView, SessionStore
    ├── service.py           PoiseService: the one workflow for UI and API
    ├── agents/
    │   ├── models.py        RoleCard (hidden fields exclude=True), PublicRole
    │   ├── loader.py        YAML -> validated RoleCard, aggregated errors
    │   ├── engine.py        NegotiationEngine (LLM), DrillEngine (scripted), leak guard
    │   └── roles/*.yaml     hard_bargainer, bluffer, staller, impatient_executive
    ├── drills/              Drill model + loader; pushback_pace, elevator_pitch_60s, bad_news, hostile_qa
    ├── coach.py             transcript + metrics -> Debrief (validated, one retry)
    ├── metrics.py           WPM, rolling WPM, pauses, fillers, pushback speed-up
    ├── speech.py            @spaces.GPU transcribe(); Whisper / fake backends
    ├── llm.py               LLMClient protocol, HFInferenceLLM, FakeLLM, retry/backoff
    └── storage.py           DatasetStorage via CommitScheduler (opt-in)
evals/                       golden scenarios + runner
tests/                       unit and integration tests (no network, no GPU)
```

## 4. Runtime flows

### A voice answer in the Negotiation Arena

```mermaid
sequenceDiagram
  participant B as Browser (Gradio)
  participant UI as ui/app.py
  participant S as PoiseService
  participant SP as speech.transcribe (@spaces.GPU)
  participant E as NegotiationEngine
  participant L as LLM (Inference Providers)
  B->>UI: audio file + session_id (the only state in the browser)
  UI->>S: submit_audio(session_id, path)
  S->>SP: transcribe(path, language)
  Note over SP: ZeroGPU attaches a GPU only for this call
  SP-->>S: list[Word(text, start, end)]
  S->>E: respond(session, text, words)
  E->>L: system prompt with hidden goals/limits (server-side) + history
  L-->>E: JSON {reply, pushback, escalation_level, deal}
  E->>E: leak guard: regenerate if a walk-away number is stated
  E-->>S: agent Turn (pushback flag drives metrics)
  S-->>UI: PublicSessionView (no hidden data)
  UI-->>B: updated chat
```

### Finish and debrief

1. `PoiseService.finish` builds a `SpeechReport` from the user's turns (`metrics.report_for_turns`).
2. `Coach.debrief` asks the LLM for JSON matching `Debrief`, validates it, and retries once with the error message. Evidence quotes the user never said are dropped.
3. The result is added to the in-memory history and, if configured, appended to the private dataset.
4. The session is deleted from the store, so hidden state is gone after the debrief.

### Timeline model used by the metrics

Each `Turn` has an `offset` on the session timeline. A turn never starts before the previous one ends, so the timeline stays monotonic even when answers arrive faster than real time (API clients, evals).

- **Pace, pauses and fillers** are measured over the user's speaking time only. User turns are placed back to back, so the opponent's talking time never counts as a pause.
- **Pushback speed-up** uses the real timeline: the first 20 s of the answer after each agent turn flagged `pushback`, compared with the user's pace outside those windows.

## 5. Design patterns

| Pattern | Where | Why it's used here |
|---|---|---|
| **Composition root** | `main.py` (`build_service`, `create_app`, `create_demo`) | The one place where concrete adapters are chosen and wired. Every other module receives its dependencies, so tests and evals can swap any of them. |
| **Application service / facade** | `core/service.py` (`PoiseService`) | One API for the workflow (start, answer, finish, history). The UI, REST API and Gradio API stay thin and can't drift apart. |
| **Dependency injection** (constructor) | `PoiseService(llm, transcriber, store, sink, roles, drills)`, `Coach(llm)`, `_load_whisper(pipeline_factory)`, `DatasetStorage(scheduler_factory)` | External systems are passed in, never imported and called directly, so every unit test runs offline. |
| **Ports as `typing.Protocol`** (structural typing) | `LLMClient`, `SessionSink`, `Scheduler`, `Transcriber` | Small interfaces without inheritance. Any object with the right methods fits, including test doubles. |
| **Adapter** | `HFInferenceLLM` (wraps `InferenceClient`), `DatasetStorage` (wraps `CommitScheduler`), Whisper backend (wraps the transformers pipeline) | Third-party APIs are confined to one class each. A vendor change touches one file. |
| **Strategy** | LLM backend (`hf` / `fake`), speech backend (`whisper` / `fake`), serve mode (`mounted` / `gradio`), `NegotiationEngine` vs `DrillEngine` | Interchangeable behaviour selected by configuration, with the same callers. |
| **Factory function** | `build_llm`, `build_storage`, `_build_backend`, `load_role_cards`, `load_drills` | Turn settings into ready objects, and return `None` to disable a feature cleanly (storage off, speech unavailable). |
| **Repository** | `SessionStore` | Hides where sessions live (in memory, with TTL and locking). It can be swapped for Redis on multi-instance hosting without touching callers. |
| **Data Transfer Object / public view** | `PublicSessionView`, `PublicRole`, `SessionResult`, `HistoryEntry` | Information hiding enforced by types: only these leave the server, and they have no fields for hidden data. |
| **Data-driven configuration** | `agents/roles/*.yaml`, `drills/*.yaml` | New opponents and drills need no code. Pydantic validates them on load (`extra="forbid"`, semver, ID equals file name). |
| **Schema-first LLM output** | `AgentReply`, `Debrief` + `json_schema` response format | The model is asked for a schema and the answer is validated. Invalid output gets one targeted retry, then a clear error. |
| **Retry with exponential backoff and jitter** | `llm.with_retries` | Retries only transient failures (timeouts, 429, 5xx), with growing, randomised delays. Retry settings live in one place. |
| **Guard / output filter** | `engine.leaks_limit`, `Coach._clean`, logging redaction | Defence in depth. Even if the model misbehaves, walk-away numbers and invented quotes don't reach the user. |
| **Functional core** | `metrics.py` | Pure functions over word timestamps: deterministic, trivially testable, reusable by evals. |
| **Test double: fake** | `FakeLLM`, `fake_words` speech backend, `FakeScheduler` in tests | Realistic, deterministic stand-ins used by tests, evals (`--mock`) and offline UI development. |
| **Graceful degradation** | Speech load failure → typed answers; coach failure → message; storage failure → logged only | A broken dependency never breaks the training session. |
| **Twelve-factor configuration** | `core/config.py` | All configuration and secrets come from environment variables. The same build runs locally, in Docker and on the Space. |
| **Structured logging with context** | `logging.log_event(session_id=…, role=…, turn=…, latency_ms=…)` | Machine-readable logs per session. Sensitive keys are redacted centrally. |

### Patterns deliberately not used

- **Full hexagonal layering or a DI container:** too much ceremony for this size. Plain constructor injection is enough.
- **An event bus:** there is one consumer per event (history, storage), so a direct call is simpler and easier to trace.
- **An ORM or database:** sessions are short-lived and kept in memory. Persistence is append-only JSONL to a dataset.

## 6. Security and privacy by design

**Hidden state.** `RoleCard` marks `hidden_goals`, `walk_away_limits`, `tactics` and `escalation` with `exclude=True, repr=False`, and `Session.role` is excluded too.

- The browser holds only an unguessable session ID.
- The coach never receives hidden data, so a debrief can't leak it.
- Tests cover every role card and check API responses, UI state, stored records and logs.

**Leak guard.** If the opponent states one of its walk-away numbers, the reply is regenerated once and otherwise replaced.

**Secrets.**
- Secrets come only from the environment (`HF_TOKEN`) and are typed `SecretStr`.
- Logs redact sensitive keys and mask token-like strings.

**Data minimisation.**
- Storage is off by default.
- Raw audio is never stored unless `POISE_STORE_AUDIO=true`.
- Stored records reference roles by ID and version only.
- Sessions are deleted after the debrief and expire after `POISE_SESSION_TTL_MIN` minutes.

## 7. Deployment topology

| Target | How it runs | Switch |
|---|---|---|
| **HF Space, Gradio SDK + ZeroGPU** (default) | The Space runs `python main.py`. FastAPI serves the API, and Gradio is mounted at `/`. Whisper runs inside `@spaces.GPU`. | README front matter `sdk: gradio`, hardware ZeroGPU |
| HF Space on CPU | Same code. Whisper runs on CPU with the smaller model. | Hardware "CPU basic" |
| Gradio-only fallback | `demo.launch()`, with the API exposed as Gradio endpoints | `POISE_SERVE_MODE=gradio` |
| HF Space, Docker SDK (PRO) | The `Dockerfile` runs the same `main.py` on port 7860 | `sdk: docker` + `app_port: 7860` |
| Docker / Azure Container Apps | Image from GHCR (`docker.yml`), `/health` probe | Container settings |

**ZeroGPU specifics:**
- The Whisper model loads at import time.
- The one GPU function has a short `duration`.
- Gradio's queue limits concurrency (`default_concurrency_limit`, plus one shared slot for transcription).
- The REST audio endpoint is disabled on ZeroGPU, because ZeroGPU quota is tied to Gradio's request context.

## 8. Quality: tests and evals

**Unit and integration tests (`tests/`):**
- metrics, role-card validation, hidden-state isolation, coach parsing and retry, LLM retry
- speech backends, service workflow, API, UI rendering, storage, deploy script
- architecture rules

They need no network, GPU or model, so CI installs no torch. The real Whisper code path is tested with a stub pipeline wherever torch is installed.

**Evals (`evals/`):** one golden scenario per pillar, run through the real service.

- `--mock` is deterministic and runs in CI.
- Without `--mock` the scenarios use the real LLM; use `--json` to compare runs before and after a prompt or role change.

**CI (`.github/workflows/ci.yml`):**
1. ruff, black, mypy (strict)
2. a check that `requirements.txt` matches `uv.lock`
3. pytest on Python 3.10 and 3.12
4. mock evals

Then `docker.yml` builds and smoke-tests the image, and `deploy-staging.yml` deploys to the Space from `main`.

## 9. How to extend

| To add… | Do this | Code changes |
|---|---|---|
| A negotiation opponent | Copy a file in `poise/core/agents/roles/`. Set `id` to the file name, start `version` at `1.0.0`. | None. Tests validate it automatically. |
| A drill | Add a YAML file in `poise/core/drills/` with `pillar: calm` or `leader` | None |
| A German scenario | Set `language: de` on the role or drill. Fillers and Whisper use it. | None |
| A coach dimension | Edit `DIMENSIONS` in `coach.py`. Mock evals show the effect. | One line |
| Another LLM provider | Implement `LLMClient.chat` in a new adapter and extend `build_llm` | One class |
| A faster CPU speech backend (e.g. faster-whisper) | Add a backend function in `speech.py` and a `POISE_SPEECH_BACKEND` value | One function |
| Multi-instance hosting | Implement the `SessionStore` methods over Redis | One class |
| A new front end | Call the REST API (`/docs` has the OpenAPI schema) | None in core |

## 10. Decision records

- [ADR 0001: Delivery lifecycle](adr/0001-delivery-lifecycle.md): branching, CI/CD, releases
- [ADR 0002: Gradio SDK on ZeroGPU with transformers Whisper](adr/0002-gradio-zerogpu-whisper.md)
- [Refactor plan](REFACTOR_PLAN.md): how the Docker-based skeleton became this structure
