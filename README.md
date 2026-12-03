# Roleplay Chatbot

Local AI roleplay chatbot built with LangGraph, SQLite, and `sqlite-vec`.

The project provides a terminal CLI, a FastAPI backend, and a Vue + TypeScript web frontend under `web/`. It persists conversation state, characters, threads, long-term facts, and vector archive embeddings in a single SQLite database (`runtime/database/chatbot.db`) with no Docker containers required.

## Features

- Roleplay as configurable characters.
- Persistent conversations through LangGraph SQLite checkpoints (`langgraph-checkpoint-sqlite`).
- Character definitions loaded from SQLite at runtime.
- `src/configs/characters.json` supplies default profiles when a SQLite database is first initialized.
- Long-term user facts stored in SQLite.
- Conversation archive and semantic recall through `sqlite-vec` plus local embeddings.
- Supports Ollama, Gemini, and OpenAI-compatible providers over HTTP.
- FastAPI backend and Vue web interface for character/thread/message workflows.
- Daily provider request, response, and error logs with matching `call_id` values.

## Requirements

- Python 3.14+
- `uv`
- Ollama, if using the `ollama` provider (or local embeddings for RAG archive)
- Gemini API key, if using the `gemini` provider

## Setup

Install dependencies:

```bash
uv sync
```

Create a `.env` file:

```env
LLM_PROVIDER=ollama
LOG_RETENTION_DAYS=30

API_HOST=127.0.0.1
API_PORT=8000

OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_MODEL=llama3.2:3b
OLLAMA_UTILITY_MODEL=
OLLAMA_NUM_CTX=8192
OLLAMA_EMBED_MODEL=nomic-embed-text

GEMINI_API_KEY=
GEMINI_MODEL=gemini-3.5-flash-lite
GEMINI_UTILITY_MODEL=

OPENAI_BASE_URL=https://api.openai.com/v1
OPENAI_API_KEY=
OPENAI_MODEL=
OPENAI_UTILITY_MODEL=

DATABASE_PATH=runtime/database/chatbot.db

MAX_HISTORY_MESSAGES=20
DIARY_INTERVAL=5
STREAMING=true
RAG_SCORE_THRESHOLD=0.55
RAG_MIN_MESSAGE_LENGTH=15
```

No external database or Docker container is needed — the SQLite database file is created automatically on first run.

If using Ollama, start Ollama and pull the required models:

```bash
ollama serve
ollama pull llama3.2:3b
ollama pull nomic-embed-text
```

Set `LLM_PROVIDER=gemini` to use the Gemini Developer API with `GEMINI_API_KEY`
and a supported `GEMINI_MODEL`. Set `GEMINI_UTILITY_MODEL` for summarization and
fact extraction, or leave it empty to use the main model.

Set `LLM_PROVIDER=openai` to use an OpenAI-compatible API. Set `OPENAI_BASE_URL`
to the provider's API root (for example `https://api.openai.com/v1`) or full
`/chat/completions` URL, and set `OPENAI_MODEL` to the server's model ID.
Supply `OPENAI_API_KEY` when the server requires bearer authentication.
`OPENAI_UTILITY_MODEL` is optional and defaults to the main model.

## Runtime Settings and Logs

The CLI and API create `runtime/settings.json` on first startup using `.env`,
environment variables, and application defaults. Edit the JSON file and restart
the backend to change project settings such as models, conversation memory, or
log retention. Hosts, ports, provider base URLs, database connection settings,
and credentials come from `.env` or the process environment.

Provider HTTP traffic is recorded in `runtime/logs/YYYY-MM-DD/request.log` and
`response.log`. `error.log` records failures and stack traces. Entries include a
`call_id` to correlate a provider request, response, and failure. The logs include
conversation content. The app keeps the latest 30 daily log folders by default.
Use `log_retention_days` in `runtime/settings.json` to change that limit.

## Run

Start the interactive CLI:

```bash
uv run cli
```

List characters:

```bash
uv run cli --list
```

Create a character from a JSON profile or delete one by its slug:

```bash
uv run cli --add-character ./character.json
uv run cli --delete-character SLUG
```

Start a new thread with a character:

```bash
uv run cli --new aria
```

Resume the latest thread for a character:

```bash
uv run cli --resume aria
```

Resume a specific thread:

```bash
uv run cli --thread aria-1234abcd
```

Override the provider for one run:

```bash
uv run cli --provider gemini --new aria
```

Print the effective config:

```bash
uv run cli --config
```

Build the web frontend and start the server from the project root:

```bash
npm --prefix web install
uv run build
uv run serve
```

Open the web interface at `http://localhost:8000`. The server serves the built
frontend and the `/api` endpoints on the same origin.

Live replies are enabled by default in the Ollama web UI. `STREAMING` in
`.env` is read when creating `runtime/settings.json`. For an existing file,
set its `"streaming"` field to change the behavior and restart the server.
If that field is absent, streaming defaults to enabled. Each blank-line-separated
paragraph appears as its own bubble. The complete reply is saved as one message.

Open API docs:

```text
http://localhost:8000/docs
```

For development reload:

```bash
uv run uvicorn src.api.app:app --host 127.0.0.1 --port 8000 --reload
```

## CLI Flags

```text
-p, --provider ollama|gemini|openai  Override LLM_PROVIDER from environment
-c, --config                   Print effective config and exit
-l, --list                     List available characters and exit
--add-character <file>         Create a character from JSON (use - for stdin)
--delete-character <slug>      Permanently delete a character and its stored data
-n, --new <slug>               Start a new thread for a character
-r, --resume <slug>            Resume latest character thread, or create one
-t, --thread <id>              Resume a specific thread id
```

`--new`, `--resume`, and `--thread` are mutually exclusive.

## Runtime Commands

Inside the chat CLI:

```text
quit    Exit the app
switch  Return to character selection
clear   Start a new thread for the current character
```

## API MVP

The canonical API base path is `/api`. Existing unprefixed endpoints remain available for compatibility.

The API is turn-based. The server does not hold a chat loop; each message request processes one user turn and returns one AI response.

```text
GET    /api/health
GET    /api/config
POST   /api/chat
GET    /api/characters
POST   /api/characters
GET    /api/characters/{slug}
DELETE /api/characters/{slug}

POST   /api/threads
GET    /api/threads
GET    /api/threads/{thread_id}
DELETE /api/threads/{thread_id}

POST   /api/threads/{thread_id}/messages
GET    /api/threads/{thread_id}/messages
```

Send a chat message directly:

```bash
curl -X POST http://localhost:8000/api/chat \
  -H 'Content-Type: application/json' \
  -d '{"character":"aria","message":"Hello"}'
```

If `thread_id` is omitted, `/chat` creates a new thread. If `thread_id` is provided, the API verifies that the thread belongs to the requested character.

```bash
curl -X POST http://localhost:8000/api/chat \
  -H 'Content-Type: application/json' \
  -d '{"character":"aria","thread_id":"aria-1234abcd","message":"Continue."}'
```

Create a thread:

```bash
curl -X POST http://localhost:8000/api/threads \
  -H 'Content-Type: application/json' \
  -d '{"character_slug":"aria"}'
```

Send a message:

```bash
curl -X POST http://localhost:8000/api/threads/aria-1234abcd/messages \
  -H 'Content-Type: application/json' \
  -d '{"message":"Do you remember what happened last time?"}'
```

Provider selection is server-side only for the MVP. Set `LLM_PROVIDER` in `.env`; API clients cannot switch providers per request.

## Character Storage

The app reads `src/configs/characters.json` only when initializing a new
SQLite database. After that, the CLI and API read and write
character profiles in SQLite. Existing slugs stay valid for stored conversations.

Use the following JSON for `uv run cli --add-character` or `POST /api/characters`.
The app assigns a unique seven-character slug using lowercase letters and digits.

```json
{
  "name": "An Hòa",
  "persona": "A traveling merchant who collects local stories.",
  "background": "An Hòa grew up in a riverside market town.",
  "greeting": "Welcome, traveler.",
  "traits": ["curious", "patient"],
  "speech_style": "Warm and measured."
}
```

The API returns `201 Created` with the character profile and generated `slug`.
`DELETE /api/characters/{slug}` returns `204 No Content` on success and `404`
for an unknown or previously deleted character. Deletion removes the profile,
threads, checkpoints, facts, and conversation archive entries atomically. AI logs are retained
under the configured log retention policy.
If a storage step fails, the API returns `503` and retains an inactive profile
so the operation can be retried with the same slug. Legacy entries shared by
multiple characters and lacking a reliable owner are preserved.

## Prompt Templates

`src/prompts/` contains Markdown templates for roleplay responses, conversation
summaries, and fact extraction. The graph nodes add short memory-context sections
as needed. Python fills the `{...}` placeholders at runtime with character profile
or conversation data. Restart the backend after changing a template to reload it.

## Project Structure

```text
src/api/             FastAPI factory, routes, schemas, and lifecycle
src/cli/             Terminal chat and test commands
src/application/     Shared conversation workflows and runtime initialization
src/services/        Database storage, LLM providers, and logging
src/models/          Character definitions and graph state
src/graph/           Context, response generation, and diary nodes
src/paths.py         Shared configuration and runtime paths
src/configs/         Default character seed data
src/prompts/         Shared Markdown prompt templates
runtime/             Generated SQLite database, settings, locks, and logs (ignored by Git)
tests/               Backend regression tests
web/                 Vue + TypeScript frontend
main.py              Compatibility entrypoint for terminal chat
```

See [Architecture](docs/ARCHITECTURE.md) for responsibilities and migration notes,
and [Web frontend](web/README.md) for the next development phase.

## Development

```bash
uv sync
uv run test --fix
uv run test
```

The validation command follows `novel-ai-trans`: Ruff lint, Ruff formatting,
Pyright, then pytest. `--fix` applies safe lint fixes and formatting. Each stage
prints a PASS/FAIL summary, and any failed stage makes the command exit nonzero.
Build the web frontend with `uv run build` after `npm --prefix web install`.
The production assets are written to `web/dist/`.

Skip individual stages with `--no-lint`, `--no-format`, `--no-pyright`, or
`--no-pytest`. Forward pytest arguments after `--`, for example:

```bash
uv run test -- --ignore=tests/api
uv run test -- -k chat
```

Development tools are installed by `uv sync`. Tests run against in-memory SQLite
and do not require Docker or an LLM server.
`uv run api` remains an alias for `uv run serve`.

## Notes

- All persistence (characters, threads, LangGraph checkpoints, long-term facts, and vector archive) runs inside a single embedded SQLite file (`runtime/database/chatbot.db`).
- With Gemini or an OpenAI-compatible provider, local conversation recall still uses Ollama embeddings when Ollama is running.
- API endpoints currently cover the MVP only: health, config, character reads, thread metadata, messages, and thread delete.
