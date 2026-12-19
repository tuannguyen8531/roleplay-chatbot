# roleplay-chatbot

[![Python 3.14+](https://img.shields.io/badge/python-3.14%2B-blue.svg)](https://www.python.org/)
[![Node.js 24](https://img.shields.io/badge/node-24-green.svg)](https://nodejs.org/)
[![uv](https://img.shields.io/badge/package%20manager-uv-2b2b2b.svg)](https://docs.astral.sh/uv/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)

Roleplay with configurable AI characters from a terminal or browser. Resume
conversations, keep character-specific memories, and recall earlier exchanges
using Ollama, Gemini, or an OpenAI-compatible API.

```text
Terminal / browser
    -> character and conversation
    -> LangGraph and the configured LLM
    -> reply and memory in SQLite
```

## Highlights

- Create characters with their own persona, background, and speaking style.
- Start, resume, and delete conversations from the CLI or web interface.
- Summarize older messages and extract long-term facts in the background.
- Recall archived dialogue by meaning with `sqlite-vec` and Ollama, Gemini, or OpenAI-compatible embeddings.
- Stream Ollama replies in the web GUI, with a bubble for each paragraph.
- Run with one embedded SQLite database and no database server or Docker setup.

## Requirements

- Python 3.14+
- [uv](https://docs.astral.sh/uv/)
- One supported provider ([Ollama](https://ollama.com/),
  [Gemini](https://aistudio.google.com/apikey), or an OpenAI-compatible API)
- Node.js 24 when building or testing the web GUI. Node.js 20.19+ and 22.13+ also work within their respective major versions.

## Quick start

```bash
git clone https://github.com/tuannguyen8531/roleplay-chatbot.git
cd roleplay-chatbot

uv sync
cp .env.example .env
```

The example uses Ollama. Start Ollama and pull the chat and embedding models
configured in `.env`. For other providers, see the [provider guide](docs/PROVIDERS.md).

```bash
ollama pull gemma4:e4b-iq4
ollama pull nomic-embed-text
```

### Use the web GUI

```bash
npm --prefix web ci
uv run build
uv run serve
```

Open <http://127.0.0.1:8000>, choose a character, and start a conversation.

### Use the CLI

```bash
uv run cli
```

## Commands

| Command | Purpose |
| --- | --- |
| `uv run cli --list` | List available characters |
| `uv run cli --new <slug>` | Start a new conversation with a character |
| `uv run cli --resume <slug>` | Continue the latest conversation or start one |
| `uv run cli --thread <id>` | Continue a specific conversation |
| `uv run cli --add-character <file>` | Create a character from JSON |
| `uv run cli --delete-character <slug>` | Delete a character and their stored data |
| `uv run cli --config` | Show the effective configuration |
| `uv run build` | Build the web frontend |
| `uv run serve` | Start the API and serve the built web GUI |

Run `uv run cli --help` for all flags or see the [workflow guide](docs/GUIDE.md)
for character, conversation, settings, and API examples.

## Documentation

| Guide | Contents |
| --- | --- |
| [Workflow guide](docs/GUIDE.md) | CLI, characters, conversations, API, settings, and logs |
| [Web GUI](docs/GUI.md) | Build, serve, develop, and use the browser interface |
| [Providers](docs/PROVIDERS.md) | Ollama, Gemini, OpenAI-compatible APIs, and model settings |
| [Architecture](docs/ARCHITECTURE.md) | Module ownership, streaming, storage, and memory |

## Development

```bash
npm --prefix web ci
uv run test --fix
uv run test
```

The validation command runs Ruff, Pyright, pytest, ESLint, and Vitest.
Use `uv run test --no-frontend` for Python-only checks or
`--no-frontend-lint` to skip ESLint.

`uv run build` checks TypeScript and builds the frontend. GitHub Actions runs
backend and frontend jobs on pushes and pull requests targeting `main` or `dev`.

## License

MIT. See [LICENSE](LICENSE).
