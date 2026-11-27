# Roleplay Chatbot

Local AI roleplay chatbot built with LangGraph, MongoDB, Qdrant, and either Ollama or Gemini.

The project currently provides a terminal CLI and a FastAPI backend. A Vue + TypeScript web frontend is planned under `web/`. It persists conversation state in MongoDB, keeps long-term facts per character, and uses Qdrant plus local embeddings for recall/archive search.

## Features

- Roleplay as configurable characters.
- Persistent conversations through LangGraph MongoDB checkpoints.
- Character definitions loaded from MongoDB at runtime.
- `configs/characters.json` is used as seed/default data for first startup.
- Long-term user facts stored in MongoDB.
- Conversation archive and semantic recall through Qdrant.
- Supports Ollama and Gemini providers.
- FastAPI MVP for character/thread/message workflows.
- Separate request/response logs with matching `call_id` values.

## Requirements

- Python 3.14+
- `uv`
- Docker and Docker Compose
- Ollama, if using the `ollama` provider
- Gemini API key, if using the `gemini` provider

## Setup

Install dependencies:

```bash
uv sync
```

Create a `.env` file:

```env
LLM_PROVIDER=ollama

API_HOST=127.0.0.1
API_PORT=8000

OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_MODEL=llama3.2:3b
OLLAMA_UTILITY_MODEL=
OLLAMA_TEMPERATURE=0.8
OLLAMA_NUM_CTX=8192
OLLAMA_EMBED_MODEL=nomic-embed-text

GEMINI_API_KEY=
GEMINI_MODEL=gemini-1.5-flash
GEMINI_UTILITY_MODEL=gemini-1.5-flash

MONGODB_USER=chatbot
MONGODB_PASSWORD=chatbot
MONGODB_HOST=localhost
MONGODB_PORT=27017
MONGODB_DB_NAME=chatbot

QDRANT_HOST=localhost
QDRANT_PORT=6333

MAX_HISTORY_MESSAGES=20
DIARY_INTERVAL=5
STREAMING=true
RAG_SCORE_THRESHOLD=0.55
RAG_MIN_MESSAGE_LENGTH=15
```

Start MongoDB and Qdrant:

```bash
docker compose up -d
```

If using Ollama, start Ollama and pull the required models:

```bash
ollama serve
ollama pull llama3.2:3b
ollama pull nomic-embed-text
```

## Run

Start the interactive CLI:

```bash
uv run cli
```

List characters:

```bash
uv run cli --list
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

Start the API server:

```bash
uv run serve
```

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
-p, --provider ollama|gemini   Override LLM_PROVIDER from environment
-c, --config                   Print effective config and exit
-l, --list                     List available characters and exit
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
GET    /api/characters/{slug}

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

Characters are stored in MongoDB collection `characters`.

On startup, the app:

1. Connects to MongoDB.
2. Creates indexes for the `characters` collection.
3. Seeds missing default characters from `configs/characters.json`.
4. Loads active characters from MongoDB into runtime cache.

Existing MongoDB character documents are not overwritten by `configs/characters.json`.

Typical character document:

```json
{
  "slug": "aria",
  "name": "Aria",
  "persona": "...",
  "background": "...",
  "greeting": "...",
  "traits": ["brave", "witty"],
  "speech_style": "...",
  "temperature": 0.85,
  "is_active": true,
  "version": 1
}
```

## Project Structure

```text
src/api/             FastAPI factory, routes, schemas, and lifecycle
src/cli/             Terminal chat and test commands
src/application/     Shared conversation workflows and runtime initialization
src/services/        Database storage, LLM providers, and logging
src/models/          Character definitions and graph state
src/graph/           Context, response generation, and diary nodes
src/paths.py         Shared configuration and runtime paths
configs/             Default character seed data
runtime/             Generated logs (ignored by Git)
tests/               Backend regression tests
web/                 Planned Vue + TypeScript frontend
.database/           MongoDB and Qdrant bind mounts (ignored by Git)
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
Frontend validation will be added when the web application is implemented.

Skip individual stages with `--no-lint`, `--no-format`, `--no-pyright`, or
`--no-pytest`. Forward pytest arguments after `--`, for example:

```bash
uv run test -- --ignore=tests/api
uv run test -- -k chat
```

Development tools are installed by `uv sync`. Tests use mocks and do not require
MongoDB, Qdrant, or an LLM server.
`uv run api` remains an alias for `uv run serve`.

## Notes

- MongoDB is required for normal CLI startup.
- Qdrant is optional at runtime; if unavailable, conversation archive recall is disabled.
- For Gemini provider, local Ollama embedding/archive features may be unavailable unless Ollama is also running.
- API endpoints currently cover the MVP only: health, config, character reads, thread metadata, messages, and thread delete.
