# Architecture

The layout follows `novel-ai-trans`, scaled to the current chatbot backend:

```text
src/
├── api/                 HTTP adapters and application assembly
│   ├── app.py           FastAPI factory and router registration
│   ├── dependencies.py  Runtime lifecycle and HTTP response helpers
│   ├── routes/          System, character, chat, and thread endpoints
│   └── schemas.py       Pydantic request/response contracts
├── cli/                 Terminal chat and test commands
├── application/
│   ├── chat.py          Shared graph invocation and diary scheduling
│   └── runtime.py       Dependency initialization and background workers
├── services/            SQLite + sqlite-vec persistence, LLM providers, and logs
│   └── llm/             Provider factory and direct HTTP chat adapters
├── models/              Character definitions and LangGraph state
├── graph/               Context preparation, generation, and diary extraction
├── config.py            Environment configuration
├── utils/               Shared helpers and enums
└── paths.py             Checkout-anchored paths
runtime/locks/           Application lock files (ignored)
tests/                   Regression tests grouped by source responsibility
web/                     Future Vue + TypeScript frontend
```

CLI and API share `application.chat.run_chat_turn`, including diary scheduling.
Storage operations belong in `services/`; API adapters serialize results using
Pydantic models. Models do not import services, graph, CLI, or API modules.
Graph nodes depend on models, configuration, and services, never on adapters.
Runtime initialization injects database clients and background workers into the
existing graph nodes; this remains process-wide state, not per-user state.

`/api/*` is the canonical API namespace for the future web frontend. Existing
unprefixed endpoints remain available for compatibility, but are omitted from
OpenAPI. Swagger documentation remains at `/docs`.

The Python target is 3.14, matching `novel-ai-trans`. It was already configured
in `.python-version`, `pyproject.toml`, and `uv.lock` before this reorganization.

## Migration

- Imports under `app.*` now use their owners under `src.*`; internal Python
  imports are not kept as compatibility shims.
- Character defaults now live in `src/configs/characters.json`.
  Existing SQLite character rows are preserved during seeding.
- New LLM logs go to `runtime/logs/`; old `logs/` files are left untouched.
- `uv run cli`, `uv run api`, and `python main.py` retain their existing roles.
  `uv run serve` is the equivalent server command used by `novel-ai-trans`.
- Storage uses a single SQLite file (`runtime/database/chatbot.db`) in WAL mode
  for characters, threads, LangGraph checkpoints, facts, and `sqlite-vec`
  conversation archive vectors — no Docker containers required.

## Web phase

See `web/README.md` for the planned frontend layout and integration contract.
There is no web UI in this phase. Current message reads expose the graph's
retained context window; complete user-visible history needs dedicated message
storage before a full chat UI. Authentication and per-user memory isolation
also need implementation before a multi-user deployment.

## Validation

Run `uv run test` for the backend validation pipeline, matching `novel-ai-trans`:
Ruff lint, Ruff formatting, Pyright, then pytest. `uv run test --fix` applies safe
lint fixes and formatting. The development dependency group includes all three
tools; `uv sync` installs them. Python checks target 3.14; caches live in `.cache/`.

Use `--no-lint`, `--no-format`, `--no-pyright`, or `--no-pytest` to skip a stage.
Arguments after `--` go to pytest. Each stage reports PASS/FAIL; all selected
stages run, and any failure produces a nonzero exit code. Frontend checks are
deferred until the web application is implemented.

Tests use in-memory SQLite and mock LLM collaborators; they verify graph execution,
CLI/API integration, route compatibility, resource paths, model-layer dependencies,
and validation command behavior. Real LLM provider connectivity must be
checked separately in a configured environment.
