# Contributing to Dashlight

Thanks for helping! Bug reports from real cars and adapters are especially valuable:
OBD-II implementations vary a lot between manufacturers and cheap ELM327 clones.

## Setup

```bash
git clone https://github.com/granitr/dashlight && cd dashlight
uv sync                                   # Python 3.10+
cd web && npm ci && npm run export && cd ..   # build the UI once (Node.js 20.9+)
uv run dashlight web
```

For UI work, run the API and the Next.js dev server side by side:

```bash
uv run dashlight web --no-browser         # API on :8765
cd web && npm run dev                     # UI with hot reload on :3000
```

No car at hand? An ELM327 emulator works for most pages:
`uvx peykan elm327 emulate --port 35100`, then set the port to `socket://127.0.0.1:35100` in Settings.

## Before opening a pull request

```bash
uv run pytest -q
cd web && npm run typecheck && npm run lint
```

- Keep user-facing text in both English and German (`web/src/lib/i18n.ts`, and the `T` tables in
  `dashlight/web/report.py`).
- Never commit a real VIN or other data from someone's car. Tests use made-up VINs.
- Clearing codes must always need an explicit confirmation.

## Releasing

Bump `version` in `pyproject.toml` and `dashlight/__init__.py`, then push a tag such as `v0.3.0`.
The release workflow builds the wheel with the UI included and attaches it to a GitHub release.
