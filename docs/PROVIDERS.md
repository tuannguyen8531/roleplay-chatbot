# Providers

Choose one provider for chat. Each provider also accepts an optional utility
model for summarization and fact extraction. An empty utility model uses the
chat model.

| Provider | `llm_provider` | Web replies |
| --- | --- | --- |
| [Ollama](#ollama) | `ollama` | Streaming by default |
| [Gemini](#gemini) | `gemini` | Streaming by default |
| [OpenAI-compatible](#openai-compatible) | `openai` | Streaming by default |

Set `LLM_PROVIDER`, `EMBED_PROVIDER`, and the model variables in `.env` before
the first startup. Once `runtime/settings.json` exists, edit its lowercase
provider and model fields and restart. Keep credentials and base URLs in `.env`.
The CLI accepts one-run overrides such as `uv run cli --provider gemini` or
`uv run cli --embed-provider openai`.

## Ollama

```dotenv
LLM_PROVIDER=ollama
OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_MODEL=gemma4:e4b-iq4
OLLAMA_UTILITY_MODEL=
OLLAMA_NUM_CTX=8192
OLLAMA_EMBED_MODEL=nomic-embed-text
```

Start Ollama and pull the chat, utility, and embedding models you configured.
`OLLAMA_NUM_CTX` sets the context window for chat requests. Point
`OLLAMA_BASE_URL` at the Ollama server if it runs on another machine.

### Conversation recall

Archive search uses the provider selected by `EMBED_PROVIDER` (`ollama` by
default, or `gemini` / `openai`). You can mix chat and embedding providers—for
example, chat with Gemini while embedding through Ollama or an OpenAI-compatible
endpoint. Archive search automatically isolates vectors by embedding provider,
model, and vector dimension so switching embedding models will not conflict with
older rows.

## Gemini

```dotenv
LLM_PROVIDER=gemini
EMBED_PROVIDER=gemini
GEMINI_API_KEY=
GEMINI_MODEL=gemma-4-31b-it
GEMINI_UTILITY_MODEL=
GEMINI_EMBED_MODEL=gemini-embedding-001
```

Supply a Gemini API key and a model available to that key. The provider also
accepts `GOOGLE_API_KEY` when `GEMINI_API_KEY` is empty. Set `EMBED_PROVIDER=gemini`
to use Gemini embeddings for archive recall without running Ollama.

## OpenAI-compatible

```dotenv
LLM_PROVIDER=openai
EMBED_PROVIDER=openai
OPENAI_BASE_URL=https://api.openai.com/v1
OPENAI_API_KEY=
OPENAI_MODEL=
OPENAI_UTILITY_MODEL=
OPENAI_EMBED_BASE_URL=
OPENAI_EMBED_API_KEY=
OPENAI_EMBED_MODEL=
```

Set `OPENAI_MODEL` to the model ID advertised by your service. Use the API root
or full `/chat/completions` URL for `OPENAI_BASE_URL`. Supply `OPENAI_API_KEY`
when the endpoint requires bearer authentication.

For OpenAI-compatible embeddings, set `EMBED_PROVIDER=openai` and
`OPENAI_EMBED_MODEL`. `OPENAI_EMBED_BASE_URL` falls back to `OPENAI_BASE_URL`
when empty. `OPENAI_EMBED_API_KEY` falls back to `OPENAI_API_KEY` only when the
embedding endpoint shares the same origin as `OPENAI_BASE_URL`; for a different
origin, set `OPENAI_EMBED_API_KEY` explicitly if authentication is required. Use
either the API root or full `/embeddings` URL.
