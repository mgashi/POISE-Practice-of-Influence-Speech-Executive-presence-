# Contributing to POISE

## Development setup

```bash
uv sync --extra speech                         # install dependencies (drop --extra speech to skip torch)
uv run pre-commit install                      # ruff + black before each commit
uv run pytest                                  # tests (offline: fake LLM and speech)
uv run mypy                                    # strict type check
uv run python evals/run_evals.py --mock        # golden scenarios
POISE_LLM_BACKEND=fake uv run python main.py   # run the app on http://localhost:7860
docker compose watch                           # run in Docker, syncing code changes
```

After changing dependencies in `pyproject.toml`, run `uv lock` and
`scripts/export_requirements.sh` so `requirements.txt` (used by the Space) stays in sync. CI
fails otherwise.

Code layout and design rules are in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md). The main rule:
`poise/core` must not import Gradio or FastAPI. New opponents and drills are YAML files and
need no code changes (see section 9 of that document).

## Lifecycle at a glance

```
issue → branch → pull request → CI → squash-merge to main → staging → release PR → production
```

| Stage | Where | What happens |
|---|---|---|
| Plan | GitHub Issues + Project board | Every change starts as an issue with a type and pillar label |
| Build | Short-lived branch from `main` | Small, focused commits |
| Verify | Pull request | CI (lint, types, tests), CodeQL, PR title check, review |
| Integrate | `main` | Squash-merge only; `main` is always releasable |
| Stage | Hugging Face Space (staging) | Auto-deployed on every merge to `main` |
| Release | Release PR by Release Please | Version bump + `CHANGELOG.md`; merging it tags `vX.Y.Z` |
| Ship | Hugging Face Space (production) | Deployed from the release after manual approval |

## Branching (GitHub Flow)

`main` is the only long-lived branch and is protected: no direct pushes, no force pushes,
all changes through a pull request with green checks.

Branch names: `<type>/<issue>-<short-description>`

```
feat/12-negotiation-archetypes
fix/31-filler-counter-offset
docs/40-adr-voice-pipeline
```

## Commits and pull request titles

Use [Conventional Commits](https://www.conventionalcommits.org/). The PR title becomes the
squash commit on `main`, drives the next version number and fills the changelog.

```
feat(negotiation): add hostile-buyer archetype
fix(voice): ignore silence shorter than 200 ms
docs: describe scoring rubric format
```

| Prefix | Version bump |
|---|---|
| `feat` | minor |
| `fix`, `perf` | patch |
| `feat!` or `BREAKING CHANGE:` | major |
| `docs`, `refactor`, `test`, `ci`, `build`, `chore` | none |

Scopes: `core`, `agents`, `coach`, `speech`, `metrics`, `api`, `ui`, `content`, `evals`,
`docker`, `ci`, `deps`, `release`.

## Releases

Nobody tags by hand. [Release Please](https://github.com/googleapis/release-please) keeps a
release PR open on `main`. Merging it creates the tag and GitHub Release, and the production
deploy then waits for approval in the `production` environment.

## Design decisions

Record significant decisions as an ADR in [`docs/adr/`](docs/adr/) using the next number.
