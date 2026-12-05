# POISE — Proposed Architecture

> Status: **proposal (structure only)**. This document defines the framework skeleton,
> boundaries and extension points. Feature logic is intentionally out of scope.

## 1. Goals the structure must serve

| Pillar | What it trains | Score dimension |
|---|---|---|
| **Negotiation Arena** | Live vs. AI role agents — 9 archetypes, 6 modes | `outcome` |
| **Calm and Slow** | Pace, pauses, fillers, pressure‑proof voice | `composure` |
| **Leader Voice** | Clear, brief, decisive — exec pitch, hostile Q&A | `presence` |
| **Foundation** | Role agents, coach agent, voice analytics, progress history | shared |

Non‑functional goals:

- **Extensible** — a new pillar, archetype, mode, analyzer or scorer is added *without editing core code*.
- **Swappable providers** — LLM, speech‑to‑text, text‑to‑speech and storage are pluggable (Claude, Hugging Face Inference, local models, fakes for tests).
- **Publishable two ways** — source + CI/CD on **GitHub**; runnable demo on **Hugging Face Spaces**; content packs / progress data on the **HF Hub**.
- **Testable** — the domain runs with no network, no GPU, no UI.

## 2. Architectural style

**Hexagonal (Ports & Adapters) + plugin registry**, layered as:

```mermaid
flowchart TB
  UI["interfaces/  (Gradio UI · REST API · CLI)"] --> APP
  APP["application/  (use cases: run session, coach, track progress)"] --> DOM
  APP --> PIL["pillars/  (negotiation · composure · leadership plugins)"]
  PIL --> DOM
  PIL --> FND["foundation: agents/ · voice/ · scoring/"]
  FND --> DOM["core/  (domain models + ports — pure Python)"]
  INF["infrastructure/  (adapters: Claude, HF, Whisper, SQLite, HF Datasets)"] -. implements ports .-> DOM
  CFG["config/container.py  (composition root / DI)"] --> UI & APP & INF
```

Dependency rule: arrows point **inward only**. `core/` imports nothing from the project;
`infrastructure/` is only wired in at the composition root.

## 3. Repository layout

```
poise/
├── pyproject.toml                 # single source of deps, tools config, plugin entry points
├── uv.lock                        # reproducible installs (uv)
├── Dockerfile                     # multi-stage image (uv build → slim non-root runtime), used by CI and HF
├── compose.yaml                   # local dev: `docker compose up` / `docker compose watch`
├── README.md                      # GitHub readme
├── space/README.md                # HF Space card (YAML front‑matter), copied on deploy
├── .env.example                   # documented settings, no secrets
│
├── src/poise/
│   ├── core/                      # ── DOMAIN (no I/O, no frameworks) ──
│   │   ├── domain/
│   │   │   ├── session.py         # Session aggregate, Turn, SessionState
│   │   │   ├── scenario.py        # Scenario, Archetype, Mode (value objects)
│   │   │   ├── transcript.py      # Utterance, timestamps, speaker
│   │   │   ├── score.py           # Score, ScoreDimension(outcome|composure|presence), Feedback
│   │   │   └── profile.py         # UserProfile, ProgressSnapshot
│   │   ├── ports/                 # abstract interfaces (typing.Protocol / ABC)
│   │   │   ├── llm.py             # LLMProvider
│   │   │   ├── speech.py          # SpeechToText, TextToSpeech
│   │   │   ├── repository.py      # SessionRepository, ProgressRepository, ContentRepository
│   │   │   └── events.py          # EventBus
│   │   ├── events.py              # domain events: SessionStarted, TurnCompleted, SessionScored…
│   │   └── errors.py              # domain exception hierarchy
│   │
│   ├── agents/                    # ── FOUNDATION: role agents + coach agent ──
│   │   ├── base.py                # Agent protocol, AgentContext
│   │   ├── persona.py             # Persona built from Archetype config
│   │   ├── role_agent.py          # counterpart in a scenario (negotiator, board member, heckler)
│   │   ├── coach_agent.py         # post‑turn / post‑session feedback
│   │   ├── memory.py              # conversation memory strategy
│   │   └── prompts.py             # prompt template loader (templates live in content/)
│   │
│   ├── voice/                     # ── FOUNDATION: voice analytics ──
│   │   ├── pipeline.py            # AnalysisPipeline (chain of analyzers) → VoiceMetrics
│   │   ├── metrics.py             # VoiceMetrics value object
│   │   └── analyzers/
│   │       ├── base.py            # VoiceAnalyzer protocol
│   │       ├── pace.py            # words per minute
│   │       ├── pauses.py          # pause length / placement
│   │       ├── fillers.py         # "um", "like", "you know"
│   │       └── prosody.py         # pitch, energy, steadiness
│   │
│   ├── scoring/                   # ── FOUNDATION: scoring framework ──
│   │   ├── base.py                # Scorer protocol, Rubric
│   │   ├── registry.py            # dimension → scorer lookup
│   │   └── aggregate.py           # combine metric + LLM‑judge scores
│   │
│   ├── pillars/                   # ── THE THREE PILLARS (plugins) ──
│   │   ├── base.py                # Pillar ABC (template method: prepare → run_turn → evaluate → debrief)
│   │   ├── registry.py            # discovers pillars via entry points
│   │   ├── negotiation/           # Negotiation Arena
│   │   │   ├── pillar.py
│   │   │   ├── modes.py           # mode strategies (e.g. salary, vendor, conflict…)
│   │   │   └── scorer.py          # outcome scorer
│   │   ├── composure/             # Calm and Slow
│   │   │   ├── pillar.py
│   │   │   ├── drills.py          # pace / pause / filler drills, pressure injections
│   │   │   └── scorer.py          # composure scorer
│   │   └── leadership/            # Leader Voice
│   │       ├── pillar.py
│   │       ├── formats.py         # exec pitch, hostile Q&A
│   │       └── scorer.py          # presence scorer
│   │
│   ├── application/               # ── USE CASES (orchestration, no UI code) ──
│   │   ├── session_service.py     # start / advance / finish a session
│   │   ├── coaching_service.py    # request coach feedback
│   │   ├── progress_service.py    # history, trends, streaks
│   │   └── dto.py                 # input/output models for interfaces
│   │
│   ├── infrastructure/            # ── ADAPTERS (implement core/ports) ──
│   │   ├── llm/        anthropic.py · hf_inference.py · fake.py
│   │   ├── speech/     whisper_local.py · hf_asr.py · hf_tts.py · fake.py
│   │   ├── persistence/ sqlite.py · hf_dataset.py · in_memory.py
│   │   ├── content/    yaml_loader.py · hf_hub_loader.py
│   │   └── events/     in_process_bus.py
│   │
│   ├── interfaces/                # ── DELIVERY MECHANISMS ──
│   │   ├── api/                   # FastAPI: the single ASGI entry point
│   │   │   ├── app.py             # create_app() factory: settings → container → routers → UI mount
│   │   │   ├── routers/           # health.py (live/ready probes) · v1.py (/api/v1, per-pillar routers)
│   │   │   ├── schemas/           # request/response models (Pydantic)
│   │   │   └── deps.py            # FastAPI dependencies resolving services from the container
│   │   ├── ui/                    # Gradio, mounted on FastAPI at "/"
│   │   │   ├── gradio_app.py      # build Blocks, one tab per registered pillar
│   │   │   ├── components/        # reusable widgets (recorder, score card, transcript)
│   │   │   └── pages/             # arena.py · composure.py · leadership.py · progress.py
│   │   └── cli/                   # `poise` CLI (seed content, run headless session)
│   │
│   ├── config/
│   │   ├── settings.py            # pydantic‑settings (env + .env), provider selection
│   │   ├── container.py           # composition root: builds adapters → services
│   │   └── logging.py             # structured logging setup
│   └── __init__.py
│
├── content/                       # ── DATA‑DRIVEN CONTENT (no code changes to extend) ──
│   ├── archetypes/*.yaml          # 9 negotiation archetypes
│   ├── modes/*.yaml               # 6 negotiation modes
│   ├── drills/*.yaml              # composure drills
│   ├── formats/*.yaml             # leadership formats
│   ├── rubrics/*.yaml             # scoring rubrics per dimension
│   ├── prompts/*.md.j2            # Jinja prompt templates for agents
│   └── schema/*.json              # JSON Schemas validating the YAML above
│
├── tests/
│   ├── unit/                      # domain, scorers, analyzers (fakes only)
│   ├── contract/                  # every adapter must pass the same port test suite
│   ├── integration/               # services + in‑memory adapters
│   ├── e2e/                       # Gradio smoke test
│   └── fixtures/                  # sample audio, transcripts
│
├── docs/                          # ARCHITECTURE.md, ADRs (docs/adr/0001-*.md), CONTRIBUTING
├── scripts/                       # dev helpers (sync_space.py, seed_content.py)
│
└── .github/
    ├── workflows/
    │   ├── ci.yml                 # lint (ruff) · types (mypy) · tests (pytest)
    │   ├── pr-title.yml           # Conventional Commit PR titles
    │   ├── codeql.yml             # security scanning
    │   ├── deploy-staging.yml     # main → CI → staging HF Space
    │   ├── release.yml            # Release Please → tag + changelog → production HF Space
    │   ├── _deploy-space.yml      # reusable deploy job (used by staging and production)
    │   └── publish-content.yml    # (planned) content/ → HF Hub dataset
    ├── ISSUE_TEMPLATE/  ·  PULL_REQUEST_TEMPLATE.md  ·  CODEOWNERS
    └── dependabot.yml
```

## 4. Key abstractions (signatures only)

```python
# core/ports/llm.py
class LLMProvider(Protocol):
    async def complete(self, messages: list[Message], *, system: str, **opts) -> Completion: ...
    async def stream(
        self, messages: list[Message], *, system: str, **opts
    ) -> AsyncIterator[str]: ...


# core/ports/speech.py
class SpeechToText(Protocol):
    async def transcribe(self, audio: AudioClip) -> Transcript: ...  # word‑level timestamps


class TextToSpeech(Protocol):
    async def synthesize(self, text: str, voice: VoiceSpec) -> AudioClip: ...


# voice/analyzers/base.py
class VoiceAnalyzer(Protocol):
    name: str

    def analyze(self, audio: AudioClip, transcript: Transcript) -> dict[str, float]: ...


# scoring/base.py
class Scorer(Protocol):
    dimension: ScoreDimension  # outcome | composure | presence

    async def score(self, session: Session, metrics: VoiceMetrics) -> Score: ...


# pillars/base.py
class Pillar(ABC):
    id: ClassVar[str]
    title: ClassVar[str]
    dimension: ClassVar[ScoreDimension]

    def scenarios(self) -> list[Scenario]: ...  # from content/
    async def prepare(self, scenario: Scenario) -> Session: ...
    async def run_turn(self, session: Session, user_input: AudioClip | str) -> Turn: ...
    async def evaluate(self, session: Session) -> Score: ...
    async def debrief(self, session: Session, score: Score) -> Feedback: ...
```

Registering a pillar (no core edits):

```toml
# pyproject.toml
[project.entry-points."poise.pillars"]
negotiation = "poise.pillars.negotiation.pillar:NegotiationPillar"
composure   = "poise.pillars.composure.pillar:ComposurePillar"
leadership  = "poise.pillars.leadership.pillar:LeadershipPillar"
```

Same mechanism for `poise.analyzers` and `poise.scorers`, so third‑party packages can add drills.

## 5. Design patterns used

| Pattern | Where | Why |
|---|---|---|
| Ports & Adapters | `core/ports` ↔ `infrastructure/` | Swap Claude / HF / local models and storage freely |
| Plugin + Registry | `pillars/registry.py`, entry points | Add pillars/analyzers/scorers without touching core |
| Template Method | `Pillar` lifecycle | Uniform session flow, pillar‑specific steps |
| Strategy | negotiation modes, memory, scorers | Interchangeable behaviour per scenario |
| Pipeline / Chain | `voice/pipeline.py` | Composable voice metrics |
| Factory | `config/container.py` | Build providers from settings |
| Repository | `core/ports/repository.py` | Persistence independent of SQLite / HF Datasets |
| Observer (event bus) | `core/events.py` | Progress tracking & analytics react to sessions without coupling |
| Composition root / DI | `config/container.py` | One place wires everything; tests inject fakes |
| Data‑driven config | `content/*.yaml` + JSON Schema | Archetypes, modes, rubrics editable by non‑developers |

## 6. Runtime flow (one turn)

```mermaid
sequenceDiagram
  participant UI as Gradio UI
  participant S as SessionService
  participant P as Pillar
  participant STT as SpeechToText
  participant V as VoicePipeline
  participant R as RoleAgent
  participant B as EventBus
  UI->>S: submit_turn(session_id, audio)
  S->>STT: transcribe(audio)
  S->>V: analyze(audio, transcript)
  S->>P: run_turn(session, transcript, metrics)
  P->>R: respond(context)
  R-->>P: agent reply (text → TTS)
  P-->>S: Turn
  S->>B: publish(TurnCompleted)
  S-->>UI: reply + live metrics
```

At session end: `Pillar.evaluate` → `Scorer` → `CoachAgent.debrief` → `SessionScored` event → `ProgressService` stores history.

## 7. GitHub & Hugging Face publishing

| Concern | GitHub | Hugging Face |
|---|---|---|
| Source of truth | ✅ code, issues, PRs, ADRs | mirror only |
| CI | Actions: ruff, mypy, pytest, Docker build + smoke test, CodeQL | — |
| Container image | **GHCR**: `:edge` from `main`, `:X.Y.Z` + `:latest` from releases | same Dockerfile built by the Space |
| Demo app | — | **Spaces** (Docker SDK, port 7860): staging from `main`, production from releases |
| Content packs | `content/` | **Dataset repo** (versioned archetypes/modes/rubrics) |
| User progress (opt‑in) | — | **Private dataset** via `hf_dataset.py` adapter; default local SQLite |
| Models (optional later) | — | **Model repo** for fine‑tuned filler/prosody classifiers |
| Secrets | `HF_TOKEN` in repo secrets | `ANTHROPIC_API_KEY` etc. as Space secrets |

Deployment flow: `merge to main → CI → staging Space`, then `release PR merged → tag vX.Y.Z → approval → production Space`.
`scripts/deploy_space.py` uses `huggingface_hub.upload_folder` to push the `Dockerfile`, `pyproject.toml`,
`uv.lock`, `src/`, `content/` and `space/README.md` (as `README.md`); the Space builds the same image as CI.
Branching, versioning and environments are described in [`CONTRIBUTING.md`](../CONTRIBUTING.md)
and [ADR 0001](adr/0001-delivery-lifecycle.md).
Keeping the Space card separate avoids HF front‑matter polluting the GitHub README.

## 8. Cross‑cutting practices

- **One runtime, three surfaces:** a single FastAPI app (`create_app` factory) serves the REST API at
  `/api/v1`, OpenAPI docs at `/docs`, health probes at `/health/live|ready`, and the Gradio UI at `/`.
  New clients (web, mobile) use the same API and application services.
- **Containers:** one Dockerfile for local, CI, GHCR and Hugging Face; multi-stage, locked dependencies,
  non-root user (uid 1000), `HEALTHCHECK`, config only through environment variables.
- **Tooling:** Python 3.12, `uv`, `ruff` (lint + format), `mypy --strict` on `core/`, `pytest` + `pytest-asyncio`, `pre-commit`.
- **Config:** 12‑factor; all provider choices via env (`POISE_LLM_PROVIDER=anthropic|hf|fake`).
- **Privacy:** audio processed in memory by default; persistence of recordings is opt‑in; no PII in logs.
- **Observability:** structured logs + per‑session correlation id; event bus is the hook for future metrics.
- **Async throughout** service and adapter layers for streaming agents and audio.
- **Decisions recorded** as ADRs in `docs/adr/`.
- **Versioning:** SemVer for the app, separate version field in content packs.

## 9. Extension recipes

| To add… | Do this |
|---|---|
| A new archetype / mode | Add YAML in `content/archetypes` or `content/modes` (validated by schema) |
| A new voice metric | Implement `VoiceAnalyzer`, register under `poise.analyzers` |
| A new LLM / STT vendor | Implement the port in `infrastructure/`, add a factory branch + contract tests |
| A fourth pillar | New package under `pillars/` (or external package) implementing `Pillar`, register entry point — UI tab appears automatically |
| A new client (web/mobile) | Use `interfaces/api/` over the same application services |

## 10. Suggested build order

1. `core/` models + ports, fakes, contract tests.
2. `config/container.py`, settings, in‑memory adapters, CI.
3. `Pillar` base + registry; three empty pillar plugins; Gradio shell with auto tabs.
4. HF Space deploy workflow (walking skeleton live end‑to‑end).
5. Fill foundation (agents, voice pipeline, scoring), then each pillar's features.
