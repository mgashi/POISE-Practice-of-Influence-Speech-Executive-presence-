# Contributing to POISE

## Development setup

```bash
uv sync                    # install dependencies
uv run pre-commit install  # run lint and format checks before each commit
uv run pytest              # run tests
docker compose watch       # run the app in Docker, syncing code changes
```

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

Scopes: `core`, `agents`, `voice`, `scoring`, `negotiation`, `composure`, `leadership`,
`ui`, `content`, `infra`, `deps`, `release`.

## Releases

Nobody tags by hand. [Release Please](https://github.com/googleapis/release-please) keeps a
release PR open on `main`. Merging it creates the tag and GitHub Release, and the production
deploy then waits for approval in the `production` environment.

## Design decisions

Record significant decisions as an ADR in [`docs/adr/`](docs/adr/) using the next number.
