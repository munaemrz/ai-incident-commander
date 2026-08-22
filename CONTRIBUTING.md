# Contributing

This is primarily a personal portfolio project, but issues and PRs are
welcome — bug reports, questions about a design decision, or small fixes.

## Development setup

```bash
git clone https://github.com/<you>/ai-incident-commander.git
cd ai-incident-commander
make setup      # .env, backend deps, DB up, migrations
make dev        # run the API locally with --reload
```

See the [README](README.md#quick-start) for the full quick-start and
`make help` for all available commands.

## Before opening a PR

```bash
make check      # lint + typecheck + unit tests (backend)
```

Backend changes that touch persistence should also pass the integration
suite (`make docker-up && make test-integration`) — it runs against real
Postgres, not SQLite, and catches things the unit suite structurally can't
(Postgres-specific constraint behavior, real migrations).

## Conventions

- **Domain models are Pydantic, not dicts.** If you're adding a new piece of
  structured data that flows between agents/tools/the API, it gets a typed
  model in `aic.domain`, not a `dict[str, Any]`.
- **Non-obvious architectural choices get an ADR**, not just a code comment
  — see [docs/adr/](docs/adr/) for the format (Context / Alternatives
  considered / Decision / Rationale / Consequences).
- **Tool/agent code never talks to infrastructure directly** — it goes
  through a `Provider` interface (`aic.tools`), so the demo (mock) and a
  real implementation are interchangeable. See ADR-0001 (evidence) for the
  reasoning this pattern generalizes from.
- Commit messages: no fixed format enforced, but be specific about *why*,
  not just *what* — the diff already shows what changed.

## Reporting issues

Open a GitHub issue. If it's a security concern, see
[SECURITY.md](SECURITY.md) instead of filing a public issue.
