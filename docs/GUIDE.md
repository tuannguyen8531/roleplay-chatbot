# Guide

Manage characters and conversations from the CLI or API. For installation and
first run, see the [README](../README.md).

## Table of contents

- [CLI workflow](#cli-workflow)
- [Character profiles](#character-profiles)
- [API workflow](#api-workflow)
- [Settings and logs](#settings-and-logs)
- [Validation](#validation)

## CLI workflow

```bash
uv run cli --list
uv run cli --new dvqa3q2
uv run cli --resume dvqa3q2
uv run cli --thread dvqa3q2-1234abcd
```

`--new`, `--resume`, and `--thread` are mutually exclusive. Find character slugs
with `--list`. Replace the example thread ID with the one the CLI prints when
a session starts.

| Option or command | Purpose |
| --- | --- |
| `-p, --provider <name>` | Use `ollama`, `gemini`, or `openai` for this run |
| `-c, --config` | Print the effective configuration and exit |
| `-l, --list` | List characters and exit |
| `-n, --new <slug>` | Start a new thread |
| `-r, --resume <slug>` | Open the latest thread or start one |
| `-t, --thread <id>` | Open a particular thread |
| `quit` | Exit the interactive chat |
| `switch` | Return to character selection |
| `clear` | Start another thread with the same character |

`python main.py` also starts the CLI.

## Character profiles

The app loads the default profiles from `src/configs/characters.json` when it
initializes a new SQLite database. Create additional profiles through the
web GUI, CLI, or API.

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

```bash
uv run cli --add-character ./character.json
uv run cli --delete-character "$CHARACTER_SLUG"
```

Use `--add-character -` to read JSON from standard input. The app assigns a
seven-character slug when creating a profile. Set `CHARACTER_SLUG` to the slug
of the character to delete. Deleting a character removes the
data it owns, including threads, checkpoints, facts, and archive entries.
Provider logs follow their own retention policy. Legacy records with ambiguous
ownership are preserved.

## API workflow

Start the server with `uv run serve` or its alias `uv run api`. Open
<http://127.0.0.1:8000/docs> for the OpenAPI explorer. The canonical prefix is
`/api`. Unprefixed routes remain available for older clients.

| Endpoint | Purpose |
| --- | --- |
| `GET /api/health`, `GET /api/config` | Check service status and effective public settings |
| `GET /api/characters`, `POST /api/characters` | List and create characters |
| `GET /api/characters/{slug}`, `DELETE /api/characters/{slug}` | Read or delete a character |
| `GET /api/threads`, `POST /api/threads` | List and create threads |
| `GET /api/threads/{id}`, `DELETE /api/threads/{id}` | Read or delete a thread |
| `GET /api/threads/{id}/messages`, `POST /api/threads/{id}/messages` | Read the retained messages or send a turn |
| `POST /api/chat` | Send a turn to a character and create a thread if needed |

Create a thread, then set `THREAD_ID` to the returned thread ID.

```bash
curl -X POST http://localhost:8000/api/threads \
  -H 'Content-Type: application/json' \
  -d '{"character_slug":"dvqa3q2"}'

curl -X POST "http://localhost:8000/api/threads/$THREAD_ID/messages" \
  -H 'Content-Type: application/json' \
  -d '{"message":"Hello"}'
```

`POST /api/chat` takes a `character` slug and a `message`. Add `thread_id` to
continue a thread owned by that character. The server configures the provider
for all API requests.

With Ollama and streaming enabled, a client can send
`Accept: application/x-ndjson` to the thread message endpoint. Each line
contains a `delta`, `done`, or `error` event. The default response is one JSON
object. See [Web GUI](GUI.md#live-replies).

Character creation returns HTTP `201`. Character deletion returns `204` on
success or `404` for an unknown slug. If cleanup fails with `503`, the profile
stays inactive and the operation can be retried with the same slug.

## Settings and logs

The first CLI or API startup creates `runtime/settings.json` from `.env`,
the process environment, and application defaults. Edit the JSON and restart
the app to change the provider, models, memory settings, streaming, or log
retention. Host, port, provider URLs, credentials, and `DATABASE_PATH` are read
from the environment on startup.

The database defaults to `runtime/database/chatbot.db`. Provider logs are
written to `runtime/logs/YYYY-MM-DD/` as `request.log`, `response.log`, and
`error.log`. Use `call_id` to match a request with its response or failure. Logs
include conversation content. The retention setting `log_retention_days`
defaults to 30 daily folders.

## Validation

Run `uv run test` for Ruff lint, Ruff formatting, Pyright, pytest, ESLint, and
Vitest. Install frontend dependencies with `npm --prefix web ci` first.
Use `--fix` to apply Ruff and ESLint fixes and format Python files.
Skip a Python stage with `--no-lint`, `--no-format`, `--no-pyright`, or
`--no-pytest`. Use `--no-frontend` to run only Python checks, or
`--no-frontend-lint` to skip ESLint while keeping Vitest.

```bash
uv run test --no-frontend -- -k chat
```

Backend tests use temporary or in-memory storage and mock provider calls.
See [Web GUI](GUI.md#development) for frontend checks.
