<div align="center">

# POISE

**Practice of Influence, Speech & Executive presence**

*Negotiate sharper. Speak calmer. Lead louder.*

[![CI](https://github.com/mgashi/POISE-Practice-of-Influence-Speech-Executive-presence-/actions/workflows/ci.yml/badge.svg)](https://github.com/mgashi/POISE-Practice-of-Influence-Speech-Executive-presence-/actions/workflows/ci.yml)
![Status](https://img.shields.io/badge/status-early%20design-orange)
![Python](https://img.shields.io/badge/python-3.12-blue)
![Hugging Face Spaces](https://img.shields.io/badge/demo-Hugging%20Face%20Spaces-yellow)

</div>

POISE is a personal training studio for high-stakes conversations. Rehearse live against AI role agents, get feedback from an AI coach, and track how you sound over time.

## Three pillars

| Pillar | What you train | Score |
|---|---|---|
| 🤝 **Negotiation Arena** | Live sessions against AI role agents: 9 archetypes, 6 modes | Outcome |
| 🧘 **Calm and Slow** | Pace, pauses, filler words, a voice that holds up under pressure | Composure |
| 🎤 **Leader Voice** | Clear, brief, decisive speaking: exec pitch, hostile Q&A | Presence |

All three share one foundation: **role agents, a coach agent, voice analytics and progress history**.

## Status

> 🚧 POISE is in the architecture stage. No features are implemented yet.
> See [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) for the proposed design.

## Planned stack

- **App:** Python 3.12 with a [Gradio](https://www.gradio.app/) UI, hosted on Hugging Face Spaces
- **AI:** pluggable LLM providers (Claude, Hugging Face Inference, local models)
- **Speech:** Whisper speech-to-text, voice analytics pipeline, optional text-to-speech
- **Content:** archetypes, modes and rubrics as YAML files, published as a Hugging Face dataset
- **CI/CD:** GitHub Actions for lint, type checks, tests, and deployment to the Space

## Quick start

```bash
uv sync               # install dependencies
uv run pytest         # run tests
uv run --extra ui python app.py   # launch the placeholder UI
```

## Project structure

```
src/poise/
├── core/            # domain models and interfaces (no dependencies)
├── agents/          # role agents and coach agent
├── voice/           # voice analytics (pace, pauses, fillers, prosody)
├── scoring/         # scoring framework
├── pillars/         # negotiation · composure · leadership plug-ins
├── application/     # use cases
├── infrastructure/  # adapters for LLMs, speech, storage
└── interfaces/      # Gradio UI, API, CLI
content/             # YAML scenarios, rubrics, prompts
```

## Roadmap

- [x] Architecture proposal
- [x] Project skeleton and CI/CD pipeline
- [ ] Hugging Face Space deployment (empty app running end to end)
- [ ] Foundation: agents, voice analytics, scoring, progress history
- [ ] Negotiation Arena
- [ ] Calm and Slow
- [ ] Leader Voice

## How we ship

`issue → branch → pull request → CI → main → staging Space → release → production Space`

Every change goes through a pull request with green checks. Releases, version numbers and the
changelog are automated from [Conventional Commits](https://www.conventionalcommits.org/).
See [CONTRIBUTING.md](CONTRIBUTING.md) for the full lifecycle.

## Contributing

Ideas and feedback are welcome. Please open an issue first, then follow [CONTRIBUTING.md](CONTRIBUTING.md).
