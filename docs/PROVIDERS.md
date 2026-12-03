# Providers

Choose one provider for chat. Each provider also accepts an optional utility
model for summarization and fact extraction. An empty utility model uses the
chat model.

| Provider | `llm_provider` | Web replies |
| --- | --- | --- |
| [Ollama](#ollama) | `ollama` | Streaming by default |
| [Gemini](#gemini) | `gemini` | Complete reply |
| [OpenAI-compatible](#openai-compatible) | `openai` | Complete reply |

Set `LLM_PROVIDER` and the model variables in `.env` before the first startup.
Once `runtime/settings.json` exists, edit its lowercase provider and model
fields and restart. Keep credentials and base URLs in `.env`. The CLI accepts a
one-run override such as `uv run cli --provider gemini`.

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

Archive search uses Ollama embeddings regardless of the chat provider. To use
semantic recall with Gemini or an OpenAI-compatible API, keep Ollama available
and pull `OLLAMA_EMBED_MODEL`. Archive search compares vectors from the active
embedding model with compatible dimensions.

## Gemini

```dotenv
LLM_PROVIDER=gemini
GEMINI_API_KEY=
GEMINI_MODEL=gemma-4-31b-it
GEMINI_UTILITY_MODEL=
```

Supply a Gemini API key and a model available to that key. The provider also
accepts `GOOGLE_API_KEY` when `GEMINI_API_KEY` is empty.

## OpenAI-compatible

```dotenv
LLM_PROVIDER=openai
OPENAI_BASE_URL=https://api.openai.com/v1
OPENAI_API_KEY=
OPENAI_MODEL=
OPENAI_UTILITY_MODEL=
```

Set `OPENAI_MODEL` to the model ID advertised by your service. Use the API root
or full `/chat/completions` URL for `OPENAI_BASE_URL`. Supply `OPENAI_API_KEY`
when the endpoint requires bearer authentication.
