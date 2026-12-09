# Contributing

ArkRaider is a personal project, but issues and pull requests are welcome.

## Workflow

- GitHub Flow: branch from `main`, open a pull request, CI must be green. `main` is protected.
- Commit messages follow [Conventional Commits](https://www.conventionalcommits.org/)
  (`feat:`, `fix:`, `docs:`, `test:`, `ci:`, `chore:`, `refactor:`). release-please builds the
  changelog and the version from them.
- Reference the requirement a change implements in the PR or commit body: `Refs: REQ-045`
  (see [docs/REQUIREMENTS.md](docs/REQUIREMENTS.md)).
- Bigger design decisions get an ADR in [docs/adr/](docs/adr/) (copy `0000-template.md`).

## Setup

```bash
uv sync
uv run pre-commit install
```

## Checks

```bash
uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run pytest
```

- Type hints everywhere (`mypy --strict`).
- Coverage: core logic > 90 %, overall > 75 %.
- Parser tests use saved HTML fixtures in `tests/fixtures/`, never live requests.

## Shop adapters

New shops are welcome as long as they follow the [fair-use rules](README.md#disclaimer--fair-use):
public pages only, `robots.txt` respected, no bypassing of bot protection, and a short note on the
shop's terms of service in the adapter's docstring. Pull requests that add checkout automation,
CAPTCHA solving or proxy rotation will be closed.
