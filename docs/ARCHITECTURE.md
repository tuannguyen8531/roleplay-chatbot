# Architecture and ownership

The CLI and FastAPI share the same LangGraph workflow. The browser uses the
HTTP API, and a single SQLite database stores conversation and character data.

## Backend dependency direction

```text
src/
├── api/          FastAPI routes, request and response schemas, and application lifecycle
├── cli/          Terminal chat, validation, and frontend build commands
├── application/  Turn execution, diary scheduling, and runtime assembly
├── graph/        State graph and context, generation, and diary nodes
├── services/     SQLite storage, vector archive, LLM providers, and logging
├── models/       Character definitions and LangGraph state
├── configs/      Seed profiles
├── prompts/      Markdown prompt templates
└── paths.py      Project and runtime paths
```

API and CLI adapters call `application.chat`. Graph nodes use configuration,
models, and services. The model layer owns data shapes and has no dependency on
the graph, storage, or adapters. Runtime assembly shares the database and
background workers with the graph inside each process.

## Turn lifecycle

1. The entry node loads long-term facts and searches archived exchanges when
   the message calls for recall. When the retained history exceeds its limit,
   the node summarizes older messages and queues them for archive indexing.
2. The generation node builds the prompt from the character, retained messages,
   summary, facts, and any matching archive context. It calls the configured
   provider and appends one assistant message.
3. The caller updates thread metadata and prunes older checkpoints, keeping
   the latest checkpoint for each thread and namespace.
4. Every `diary_interval` turns, the application schedules fact extraction in
   a background worker. The default interval is five turns.

See the [turn flow diagram](flow.mermaid).

## Storage and background work

| Data | Owner |
| --- | --- |
| Characters and one-time seed marker | `services.characters` |
| Thread metadata and checkpoint retention | `services.threads` |
| Graph state and pending writes | LangGraph `SqliteSaver` |
| Long-term facts | `services.facts` |
| Conversation archive and embeddings | `services.archive` |

`services.database` opens SQLite in WAL mode for on-disk databases and shares
the connection lock with the checkpointer. The archive stores embeddings in
SQLite and uses `sqlite-vec` to score candidates passing the conversation and
model filters. Writes that must check existing data first use an immediate
transaction. The runtime waits for background work before closing SQLite.

The API exposes the messages still present in graph state. Older passages can
remain in the summary or archive after their removal from the visible window.
The local runtime shares state across requests and has no authentication or
per-user memory isolation.

## Prompt assets

`src/prompts/` holds the roleplay, summary, diary, and merge templates. The
application fills their placeholders from character or conversation state.
Restart the backend after editing templates.

## Frontend dependency direction

```text
web/src/
├── views/        Character selection and conversation layouts
├── components/   Message bubbles, character cards, thread sidebar, and dialogs
├── composables/  Conversation and character state
├── api/          HTTP client, response types, and display formatting
└── assets/       Tailwind theme and styles
```

The web client uses `/api`. For Ollama live replies, the backend translates
provider chunks into newline-delimited JSON events. The web view groups reply
paragraphs into bubbles while tokens arrive. The graph commits the complete
assistant message, and the API emits the final event after updating thread
metadata. The canonical API schema is available at `/docs`.

## Enforcement

`tests/architecture/` checks import boundaries. CLI, API, application, and
service tests cover the turn lifecycle against SQLite with mocked providers.
Run `uv run test` for Python and frontend checks. See the
[Web GUI guide](GUI.md#development) for standalone frontend commands.
