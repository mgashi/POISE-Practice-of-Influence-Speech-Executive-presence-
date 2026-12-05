# ADR 0001: Delivery lifecycle (branching, CI/CD, releases)

- Status: accepted
- Date: 2026-12-05

## Context

POISE is built mainly by one maintainer, published on GitHub and deployed to Hugging Face
Spaces. We want every change traceable from issue to production with as little manual work
as possible.

## Decision

- **GitHub Flow**: one protected `main`, short-lived topic branches, squash-merge PRs.
  No `develop` or release branches; they add merge overhead without benefit at this size.
- **Conventional Commits** enforced on PR titles.
- **Release Please** for semantic versioning, changelog and tags.
- **Two environments**: `staging` (auto-deploy from `main`) and `production`
  (deploy from a release, manual approval).
- **GitHub Actions** for CI, CodeQL and deployment; Dependabot for dependencies.
- Repository settings are scripted in `scripts/setup-github.sh` so they are reproducible.

## Consequences

- `main` must always be releasable; incomplete features hide behind configuration.
- Version numbers and changelog come only from commit history, so PR titles matter.
- If the team grows, add required reviews in branch protection; the flow stays the same.
