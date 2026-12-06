# Refactor plan: Hugging Face Spaces (Gradio SDK + ZeroGPU), keeping FastAPI

> Status: **done**. Implemented on this branch; see [ARCHITECTURE.md](ARCHITECTURE.md).
> Basis: `main` at `5a81ee8` (PR #2 merged), analysed on 2026-12-06.

## 0. Decisions needed before I start

These four points change the work, so please confirm or correct them first.

| # | Question | My recommendation |
|---|---|---|
| D1 | **ZeroGPU hosting may need a paid plan too.** As far as I know, Hugging Face only offers ZeroGPU hardware for Spaces owned by PRO accounts or Team/Enterprise organisations. Free accounts get "CPU basic". I couldn't confirm the current rule, because this sandbox can't reach huggingface.co (see R1). | Build it exactly as specified. The required CPU fallback means the same code also runs on free CPU hardware, just with a smaller Whisper model and slower transcription. Then only the **Hardware** setting decides ZeroGPU or CPU, with no code change. |
| D2 | **Package name.** The target tree has top-level folders `core/`, `api/` and `ui/`. As top-level Python packages those generic names can collide with installed packages. | Keep everything inside one `poise` package: `poise/core`, `poise/api`, `poise/ui`, with `main.py` at the repository root. This is your tree with one namespace folder added. Moving from `src/poise` to `./poise` is required anyway, because a Gradio Space runs `main.py` from the repo root and doesn't install the project. |
| D3 | **Formatter.** You asked for ruff and black. Today ruff does both linting and formatting. | Use **black** for formatting and **ruff** for linting only, with no overlap. pre-commit and CI run both. |
| D4 | **Deploy targets.** Today: `main` → staging Space, and release → production Space after approval. You asked for "deploy to the Space on `main`". | Keep both. `main` → the Space (the `staging` environment, exactly as you asked). Production deploys only happen once a production Space is configured; until then the step is skipped. Nothing is lost if you only ever use one Space. |

## 1. Current state

What exists today (≈1,400 lines, mostly config and docs):

| Area | Files | What it does |
|---|---|---|
| App | `src/poise/interfaces/api/app.py` | FastAPI `create_app()` factory; mounts Gradio at `/` |
| | `src/poise/interfaces/api/routers/health.py` | `GET /health/live`, `GET /health/ready` |
| | `src/poise/interfaces/api/routers/v1.py` | `GET /api/v1/pillars` (static list of the three pillars) |
| | `src/poise/interfaces/ui/gradio_app.py` | `gr.Blocks` with three placeholder tabs |
| | `src/poise/config/settings.py`, `container.py` | pydantic-settings (`POISE_*` env vars), composition root |
| Placeholders | `src/poise/{core,agents,voice,scoring,pillars,application,infrastructure}/` | **Empty packages, docstring only.** No agent, prompt, coach or metrics code exists yet. |
| Tests | `tests/test_api.py`, `test_smoke.py`, `conftest.py` | Health, pillars endpoint, package version |
| Container | `Dockerfile`, `.dockerignore`, `compose.yaml` | Multi-stage uv build, non-root uid 1000, port 7860, `HEALTHCHECK` on `/health/live` |
| Space | `space/README.md` | HF card with `sdk: docker`, `app_port: 7860` |
| Deploy | `scripts/deploy_space.py` | Uploads Dockerfile, `src/`, `content/`, lockfile + `space/README.md` as `README.md` |
| CI/CD | `.github/workflows/ci.yml` | ruff, ruff format, mypy, pytest (py3.12, 3.13) |
| | `docker.yml` | Build, smoke test, push to GHCR (`:edge`, `:sha-*`, `:X.Y.Z`) |
| | `deploy-staging.yml`, `_deploy-space.yml` | `main` → CI → staging Space (skips when `HF_TOKEN`/`HF_SPACE_ID` are missing) |
| | `release.yml` | Release Please → tag → image → production Space |
| | `codeql.yml`, `pr-title.yml`, `dependabot.yml` | Security scan, Conventional Commit titles, weekly updates |
| Repo | `scripts/setup-github.sh`, templates, `CONTRIBUTING.md`, `SECURITY.md`, ADR 0001 | Branch protection, environments, labels, process docs |

What I found on GitHub:

- CI, Docker, CodeQL and the staging deploy all pass on `main`. The staging deploy is **skipped**, because `HF_TOKEN` and `HF_SPACE_ID` aren't set.
- **Release fails:** "GitHub Actions is not permitted to create or approve pull requests". `scripts/setup-github.sh` fixes this; it hasn't been run yet.
- PR #2 was merged with a merge commit and a non-conventional title, so the PR-title check failed. The setup script switches the repo to squash-only merges.
- Dependabot PR #3 (10 Action updates) is open.

## 2. Target structure and file mapping

```
.                                   (repository root = Space root)
├── main.py                         FastAPI app + gr.mount_gradio_app(app, demo, path="/"); `python main.py` runs uvicorn on :7860
├── README.md                       HF front matter (sdk: gradio, app_file: main.py) + GitHub readme
├── requirements.txt                pinned runtime deps, generated from pyproject (see §5)
├── pyproject.toml                  project metadata, extras, ruff/black/mypy/pytest config
├── Dockerfile                      kept: `docker run -p 7860:7860` → same main.py
├── poise/
│   ├── core/                       pure Python, no gradio/fastapi imports (enforced by a test)
│   │   ├── agents/
│   │   │   ├── models.py           RoleCard (Pydantic): persona, hidden_goals, walk_away_limits, tactics, escalation, version
│   │   │   ├── loader.py           load + validate roles/*.yaml, fail fast on invalid cards
│   │   │   ├── engine.py           builds prompts from card + session, calls llm, flags pushback turns
│   │   │   └── roles/*.yaml        hard_bargainer, bluffer, staller, impatient_executive, … (versioned)
│   │   ├── drills/*.yaml           Calm & Slow and Leader Voice drills (60-s pitch, bad news, hostile Q&A)
│   │   ├── coach.py                transcript (+ metrics) → Debrief (Pydantic), JSON output, 1 retry
│   │   ├── speech.py               @spaces.GPU transcribe(audio_path) -> list[Word]; CPU fallback; fake backend for tests
│   │   ├── metrics.py              pure functions: WPM, rolling WPM, pauses, fillers, pushback speed-up
│   │   ├── llm.py                  single InferenceClient wrapper: model ID, temperature, timeout, retry/backoff
│   │   ├── session.py              SessionStore + Session (hidden state server-side only), PublicSessionView
│   │   ├── storage.py              CommitScheduler → private HF Dataset (off unless configured)
│   │   ├── config.py               pydantic-settings (env only), moved from config/settings.py
│   │   └── logging.py              JSON logs with session_id, role, turn, latency; redaction filter
│   ├── api/routes.py               APIRouter: /health, /api/session, /api/turn, /api/debrief (+ existing extras, §3)
│   └── ui/app.py                   gr.Blocks: Arena | Calm & Slow | Leader Voice | History; demo.queue(...)
├── tests/                          pytest, core only, mocked LLM + speech
├── evals/
│   ├── scenarios/*.yaml            ≥3 golden scenarios (one per pillar)
│   └── run_evals.py                runs scenarios, prints a score table, optional JSON output to compare runs
└── .github/workflows/              ci.yml (lint → test), deploy (main → Space), docker, release, codeql
```

### Old → new mapping

| Current | Action | New location / reason |
|---|---|---|
| `src/poise/__init__.py` (version) | **Move** | `poise/__init__.py` (Release Please annotation kept) |
| `src/poise/config/settings.py` | **Move + extend** | `poise/core/config.py`. `StrEnum` replaced so it runs on Python 3.10. New vars in §7. |
| `src/poise/config/container.py` | **Delete** | Wiring is now in `main.py` (session store, LLM client, storage). The container was an empty stub. |
| `src/poise/interfaces/api/app.py` | **Replace** | `main.py` keeps the `create_app()` factory (tests and Docker use it). |
| `.../routers/health.py` | **Merge** | `poise/api/routes.py`: `/health` (new) and `/health/live`, `/health/ready` kept as aliases for Docker and probes |
| `.../routers/v1.py` | **Merge** | `GET /api/pillars` kept in `poise/api/routes.py`. `/api/v1/pillars` is dropped, as nothing uses it. Say if you want `/api/v1` kept. |
| `.../ui/gradio_app.py` | **Replace** | `poise/ui/app.py` with the four tabs |
| `src/poise/{agents,voice,scoring,pillars,application,infrastructure,core}/` | **Delete** | Empty placeholders, replaced by the flatter `poise/core/*` modules you specified |
| `content/README.md` | **Delete** | Role cards and drills move next to the code that loads them (`poise/core/agents/roles`, `poise/core/drills`) |
| `space/README.md` | **Delete** | Its metadata moves into the root `README.md` front matter |
| `scripts/deploy_space.py` | **Rewrite** | Uploads `main.py`, `poise/`, `requirements.txt`, root `README.md`. No more `space/` card and no Docker-only files. |
| `tests/*` | **Rewrite** | `test_api.py` adapted to new routes; `test_smoke.py` kept; new tests in §6 |
| `Dockerfile` | **Keep, adapt** | Builds from `requirements.txt`, CPU-only torch, runs `python main.py`, same port and `HEALTHCHECK` |
| `compose.yaml`, `.dockerignore` | **Keep, adapt** | New paths |
| `.github/workflows/ci.yml` | **Adapt** | ruff lint → black --check → mypy → pytest on py3.10 + 3.12; requirements-sync check |
| `deploy-staging.yml`, `_deploy-space.yml`, `release.yml` | **Keep, adapt** | Deploy job runs the new script; same environments and secrets |
| `docker.yml`, `codeql.yml`, `pr-title.yml`, `dependabot.yml` | **Keep** | Dependabot gains the `pip` ecosystem for `requirements.txt` |
| `.pre-commit-config.yaml` | **Adapt** | ruff (lint) + black |
| `docs/ARCHITECTURE.md` | **Rewrite** | Reflect the new, simpler layout. The previous hexagonal design was much heavier than what's needed. |
| `docs/adr/` | **Add** | ADR 0002: Gradio SDK + ZeroGPU, Whisper backend choice |
| `README.md` | **Rewrite (last step)** | HF front matter + architecture overview, local run, deploy, env vars, privacy note |
| `CONTRIBUTING.md`, `SECURITY.md`, templates, `setup-github.sh`, ADR 0001 | **Keep** | Small path updates only |

### Existing functionality that changes or goes away

Nothing user-facing is removed (the app is a placeholder today). Changes in behaviour:

1. `GET /api/v1/pillars` → `GET /api/pillars` (D2/mapping).
2. The Space switches from Docker SDK to Gradio SDK. The GHCR image and Docker workflow stay.
3. The empty layered packages (`agents`, `voice`, `scoring`, `pillars`, `application`, `infrastructure`) and the `Container` stub are removed in favour of your flatter `core/` layout.
4. The minimum Python version drops from 3.12 to 3.10.

## 3. Key design choices

### Speech-to-text: `transformers` Whisper, not `faster-whisper`

- **ZeroGPU works by patching PyTorch's CUDA handling.** `transformers` Whisper is plain PyTorch, so module-level `model.to("cuda")` behaves as ZeroGPU expects. `faster-whisper` runs on CTranslate2, which bypasses that mechanism. There are public reports of it failing on ZeroGPU because of CUDA and cuDNN version mismatches, fixed only by careful version pinning.
- **Word timestamps:** the `transformers` ASR pipeline supports `return_timestamps="word"` and long audio in chunks.
- **Trade-off:** on CPU, `faster-whisper` is faster. That matters for local runs and the CPU fallback, so the backend sits behind a small interface. A `faster-whisper` CPU backend can be added later without touching callers.
- **Model:** set by `POISE_WHISPER_MODEL`, defaulting to `openai/whisper-large-v3-turbo` on GPU and `openai/whisper-base` on CPU. Both handle English and German.

### ZeroGPU conventions in `core/speech.py`

```python
import spaces  # no-op outside ZeroGPU (verified locally with spaces 0.53.0)

_pipe = _load_pipeline()            # module level: loads once at startup; .to("cuda") when on ZeroGPU

@spaces.GPU(duration=30)            # short; one ~1-2 min answer transcribes well under 30 s on the shared GPU
def transcribe(audio_path: str) -> list[Word]: ...
```

- The only `@spaces.GPU` function in the app is `transcribe`.
- **Backends:** `POISE_SPEECH_BACKEND = whisper | fake`. Tests and CI use `fake`, which returns fixed `Word`s and doesn't import torch. CI therefore stays fast and doesn't download a model.
- **Fallback:** without CUDA the pipeline runs on CPU with the small model.
- **Queue protection:** `demo.queue(default_concurrency_limit=2)`, and `concurrency_limit=1` on the transcribe event, so only one GPU job runs at a time and the rest queue.

### FastAPI + Gradio on ZeroGPU

`main.py` builds the FastAPI app, includes `poise/api/routes.py`, mounts `demo` at `/` (with `ssr_mode=False`), and runs uvicorn on `0.0.0.0:7860` under `if __name__ == "__main__"`. A Gradio SDK Space runs `python main.py`, so this one file serves the Space, `python main.py` locally, and Docker.

**Risk:** I couldn't confirm officially that ZeroGPU supports a FastAPI app with Gradio mounted. Community Spaces do run this pattern, but the official docs describe only `demo.launch()`. See R2 for the mitigation.

**GPU calls only from the UI:** ZeroGPU tracks quota per visitor via Gradio's request context. So `/api/turn` accepts **text** turns, plus audio only when the app is not on ZeroGPU (local or Docker). On the Space, voice goes through the Gradio UI.

### Hidden state

- `Session` holds `role: RoleCard` (including hidden goals and limits) and lives in a server-side `SessionStore` (in-memory dict with a TTL). It is keyed by a random session ID.
- The browser and `gr.State` only ever get the **session ID** and a `PublicSessionView`: role name, persona summary, transcript and metrics. That model has no fields for hidden data.
- Hidden fields use `Field(exclude=True, repr=False)`, so they can't leak through `.model_dump()`, API responses or logs.
- Tests check that no response body, UI state or log line contains the hidden values.

### LLM and coach

- `llm.py` wraps `huggingface_hub.InferenceClient` (Inference Providers) and holds the model, temperature, timeout and retry/backoff settings in one place.
  - The model comes from `POISE_LLM_MODEL`.
  - It retries only on timeouts, rate limits and 5xx responses.
  - The token comes from `HF_TOKEN`.
- The coach requests JSON matching the `Debrief` schema via `response_format`, then validates it with Pydantic. On a validation error it retries once with the error message included; after that it returns a clear error state.
- `Debrief` contains:
  - a score from 1 to 5 for each dimension (per pillar: e.g. outcome, composure, presence, clarity, decisiveness, brevity)
  - evidence quotes taken from the transcript
  - exactly 3 improvements

### Metrics (`metrics.py`)

All pure functions over `list[Word]` plus turn markers, each with unit tests:

- **WPM:** overall, and rolling over a configurable window (default 10 s).
- **Pauses:** a gap between words of at least 0.3 s counts as a pause. Reported as count, mean length, and count of long pauses over 1.5 s.
- **Fillers:** rate per minute. EN and DE lists live in config, and multi-word fillers such as "you know" are supported.
  - "like" and "also" are also normal words, so they produce false positives. They're reported but can be switched off per language.
- **Pushback speed-up:** WPM in the first 20 s of user speech after an agent turn flagged as pushback, minus the session baseline WPM.
  - Reported both in WPM and as a percentage.
  - The engine flags pushback using the role card's `escalation` tactics.

### Storage

- `CommitScheduler` writes one JSONL record per finished session (transcript, metrics, scores, role ID and version) to a local folder. Every `POISE_STORAGE_EVERY_MIN` minutes (default 5) it pushes that folder to `POISE_DATASET_REPO`, which should be a **private** dataset.
- It is off when the variable is unset, and always off in tests.
- Raw audio is **not** stored unless `POISE_STORE_AUDIO=true`.
- Hidden goals and limits are never stored. Only the role ID and version are, since the card is in Git.

## 4. Work steps (one commit each, tests run after every step)

| # | Commit | Content |
|---|---|---|
| 1 | `refactor: move to flat poise package and Gradio Space layout` | Move `src/poise` → `poise/`, add `main.py`, delete placeholders, keep app behaviour, update Docker and CI paths |
| 2 | `feat(core): add config, logging, llm client, session store and role cards` | Pydantic models, YAML loader, 4+ role cards, hidden-state isolation |
| 3 | `feat(core): add speech metrics with unit tests` | `metrics.py` + full tests |
| 4 | `feat(core): add Whisper transcription with ZeroGPU and CPU fallback` | `speech.py`, `requirements.txt` with torch/transformers, Docker CPU torch |
| 5 | `feat(core): add negotiation engine and coach debrief` | Engine, coach, parse + retry tests (mocked LLM) |
| 6 | `feat(ui): add Arena, Calm & Slow, Leader Voice and History tabs` | `poise/ui/app.py`, queue limits |
| 7 | `feat(api): add session, turn and debrief routes on mounted app` | `poise/api/routes.py`, `main.py` mount + `POISE_SERVE_MODE` fallback (R2), API tests |
| 8 | `feat(core): persist sessions to private HF dataset` | `storage.py`, config flags |
| 9 | `ci: lint, test and deploy to Gradio Space` | Workflows, deploy script, Dependabot pip, requirements sync check |
| 10 | `test(evals): add golden scenarios and runner` | 3+ scenarios, `evals/run_evals.py` |
| 11 | `docs: update README, architecture and ADR 0002` | README with front matter, run/deploy/env/privacy; architecture; ADR |

All commits are authored as `mgashi`. I'll push the branch at the end, or after each step if you prefer, so CI runs on GitHub as I go.

## 5. Dependencies

- `pyproject.toml` is the single source. It has a base runtime (fastapi, uvicorn, gradio, pydantic, pydantic-settings, huggingface_hub, pyyaml, spaces) and a `speech` extra (torch, transformers, accelerate).
- `requirements.txt` is **generated** with `uv export --no-dev --extra speech` and pinned. CI fails if it is out of date. The Space installs from this file.
- `README.md` front matter:
  - `sdk: gradio`
  - `sdk_version: 6.33.0` (latest stable today)
  - `python_version: "3.12"` (ZeroGPU supports 3.10 and 3.12)
  - `app_file: main.py`
  - `short_description: Negotiate sharper. Speak calmer. Lead louder.` (46 characters)
- `torch` is pinned in `requirements.txt` to a release ZeroGPU supports (its docs list 2.8 and later). If the first deploy shows a clash with the Space image, that pin is the one thing to adjust (R1).
- The Docker image installs CPU-only torch to keep its size down.
- Python 3.10+ is supported. CI tests 3.10 and 3.12.

## 6. Tests and evals

**Unit tests:**

| File | What it tests |
|---|---|
| `test_metrics.py` | WPM, rolling WPM, pauses, fillers (EN/DE, multi-word), pushback delta, edge cases (empty input, single word, overlapping turns) |
| `test_role_cards.py` | Every shipped card validates; invalid cards fail with clear errors; versions present |
| `test_session_isolation.py` | Public view, API responses, `gr.State` payloads and captured logs never contain hidden goals or limits |
| `test_coach.py` | Valid JSON parses; invalid then valid succeeds after 1 retry; invalid twice gives an error result; scores bounded 1–5; exactly 3 improvements |
| `test_llm.py` | Retries only on retryable errors; env-based model ID |
| `test_speech.py` | Fake backend; `transcribe` works without CUDA and with `spaces` installed |
| `test_api.py` | `/health`, session lifecycle, turn and debrief (mocked) |
| `test_architecture.py` | `poise.core` imports neither `gradio` nor `fastapi` |

**Evals:** `evals/scenarios/{negotiation_hard_bargainer,calm_pushback,leader_bad_news}.yaml`, run with `python evals/run_evals.py [--mock] [--json out.json]`.

- They feed scripted user turns and synthetic word timings through the engine, metrics and coach, then print a table of scores.
- With `--mock` the output is deterministic, for CI. Without it they use the real LLM, to compare prompt or role changes.

## 7. Configuration (environment only)

| Variable | Default | Purpose |
|---|---|---|
| `HF_TOKEN` | — | Inference Providers + dataset writes (Space secret) |
| `POISE_LLM_MODEL` | an instruct model available on Inference Providers (I'll pick and document one) | Chat model for agents and coach |
| `POISE_LLM_TEMPERATURE`, `POISE_LLM_TIMEOUT_S`, `POISE_LLM_MAX_RETRIES` | 0.7 / 30 / 2 | LLM tuning |
| `POISE_SPEECH_BACKEND` | `whisper` (`fake` in tests) | Speech backend |
| `POISE_WHISPER_MODEL` | GPU: `openai/whisper-large-v3-turbo`, CPU: `openai/whisper-base` | Whisper model |
| `POISE_GPU_DURATION_S` | 30 | `@spaces.GPU` duration |
| `POISE_DATASET_REPO` | unset (storage off) | Private dataset, e.g. `mgashi/poise-sessions` |
| `POISE_STORE_AUDIO` | `false` | Keep raw audio |
| `POISE_SESSION_TTL_MIN` | 60 | In-memory session lifetime |
| `POISE_SERVE_MODE` | `mounted` | `mounted` = FastAPI + Gradio; `gradio` = `demo.launch()` fallback (R2) |
| `POISE_LOG_LEVEL` | `INFO` | Logging |

## 8. Risks

| # | Risk | Impact | Mitigation |
|---|---|---|---|
| R1 | **This sandbox can't reach huggingface.co.** I can't download Whisper, call Inference Providers or test a deploy from here. | First real run happens on your Space; I verify locally only with mocks, the fake speech backend, and Docker. | Everything external is behind a mocked interface. The first deploy is a small smoke check (`/health` + UI loads + one transcription). I'll give you a checklist. |
| R2 | **ZeroGPU with a FastAPI app instead of `demo.launch()`** isn't officially documented. | Space may fail at startup or not allocate the GPU. | Step 7 includes a fallback switch, `POISE_SERVE_MODE=mounted\|gradio`. In `gradio` mode `main.py` calls `demo.launch()` and the API routes are exposed with `gr.api`. Switching is an env var, not a code change. |
| R3 | **ZeroGPU availability on a free account** (D1). | Can't select ZeroGPU hardware. | CPU fallback runs on free CPU basic hardware. |
| R4 | **Inference Providers free credits are small.** | Agents or coach stop working mid-month. | Clear error in the UI; the model is configurable; evals use mocks by default. |
| R5 | **Ephemeral Space disk.** | Up to `POISE_STORAGE_EVERY_MIN` minutes of sessions lost on restart. | Short interval; scheduler flushed on shutdown. |
| R6 | **In-memory sessions** are lost on restart and don't scale beyond one process. | Fine for one Space; not for multi-instance hosting. | `SessionStore` is an interface, so a Redis store can be added for Azure later. |
| R7 | **Docker image size** grows with torch and transformers. | Slower builds and pulls. | CPU-only torch wheel; layer caching in CI. |
| R8 | **`main` contains 2 commits authored by Claude** (`3ece780`, `b769272`), merged via PR #1 before they were rewritten. | Claude appears as a contributor. | Removing them means rewriting `main` and force-pushing it. Separate decision, not part of this refactor. |
| R9 | **Release workflow fails** until `scripts/setup-github.sh` is run. | No release PRs. | Run the script (see README). |

## 9. Manual setup on Hugging Face (after the refactor)

1. Create the Space: **Gradio SDK**, visibility **Private**, hardware **ZeroGPU** (or CPU basic, see D1).
2. Space secrets: `HF_TOKEN` (with Inference Providers and write access to the dataset).
3. Space variables: `POISE_LLM_MODEL`, optionally `POISE_DATASET_REPO`.
4. Create the private dataset repo if you want storage.
5. GitHub: run `scripts/setup-github.sh`, set `HF_TOKEN` and `HF_SPACE_ID` on the `staging` environment.
