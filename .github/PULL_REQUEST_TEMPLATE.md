## What changed and why

<!-- Describe the change and the motivation behind it. -->

## Component(s) affected

- [ ] `ingest-api`
- [ ] `collector`
- [ ] `docs`
- [ ] CI / tooling

## Checklist

- [ ] `ruff check .` passes
- [ ] `sqlfluff lint ingest-api/migrations/` passes (if migrations changed)
- [ ] `pytest ingest-api/tests/` passes
- [ ] `pytest collector/tests/` passes
- [ ] Any new migration is reversible (see CONTRIBUTING.md)
- [ ] Docs updated if behavior/config changed
