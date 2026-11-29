# Contributing to agent-sip

Thanks for your interest in improving agent-sip. This document explains how to set up the
project, what we expect from a change, and how it gets merged. For a deeper tour of the
architecture and conventions, read [`CLAUDE.md`](CLAUDE.md).

## Development setup

Requires Python ≥ 3.11 and `make`.

```sh
make install   # create .venv, install the project with dev + VAD extras, fetch the Silero model
make check     # lint + type check + tests: run before every commit
make test      # unit tests plus a loopback SIP call (no install needed: PYTHONPATH=src)
make lint      # ruff, line length 100
make typecheck # pyright, basic mode
make fmt       # auto-fix and format
make cov       # coverage report
make run       # copy config.example.toml to config.toml and start the server
```

`config.toml` is intentionally untracked; start from `config.example.toml` and never commit
real credentials.

## Before you open a pull request

- `make test` passes.
- `make lint` and `make typecheck` are clean.
- New behavior is covered by tests where practical (the suite already exercises the SIP
  loopback path end to end).
- User-visible changes are added to `CHANGELOG.md` under `## [Unreleased]`.
- Public APIs and protocols in `src/agent_sip/*/base.py` stay small and documented.

## Branching and commits

`main` is protected: every change lands through a pull request with **at least one approval**
and green CI (tests on 3.11–3.13 and lint). Branch names are free-form but descriptive, e.g.
`feat/reminders` or `fix/200-ok-retransmit`.

Write commit messages in [Conventional Commits](https://www.conventionalcommits.org/) form,
matching the existing history:

```
feat(sessions): resume conversations between calls
fix(sip): retransmit 200 OK until ACK
ci(release): deploy published releases
docs(readme): describe the config file
chore(release): prepare 0.9.0
```

Keep pull requests focused. One logical change per PR is easier to review and revert.

GitHub fills the PR description from `.github/pull_request_template.md`: a short summary,
the changes, where to look, and what was (or was not) verified. Delete what does not apply.
Release PRs (`chore(release): X.Y.Z`) use `.github/PULL_REQUEST_TEMPLATE/release.md`
(open the PR with `?template=release.md`).

## Versioning and releases

- `src/agent_sip/__init__.py` holds the single `__version__`; `pyproject.toml` reads it
  dynamically. Never edit the version in two places.
- Releases follow [Semantic Versioning](https://semver.org/) and are published as GitHub
  Releases tagged `vX.Y.Z`. See `CLAUDE.md` for the release steps.

## Reporting bugs and security issues

- Bugs and feature requests: use the issue templates. Issues opened by the maintainer are
  picked up by Claude (`.github/workflows/claude.yml`); issues from anyone else wait for the
  maintainer and never start an automated run.
- Security vulnerabilities: **do not** open a public issue — follow [`SECURITY.md`](SECURITY.md).

By participating you agree to abide by the [Code of Conduct](.github/CODE_OF_CONDUCT.md).
Contributions are accepted under the [Apache-2.0](LICENSE) license.
