# Web GUI

Use the browser to choose a character, manage conversations, and read replies.
The Vue interface is served by the FastAPI backend.

## Build and start

From the project root:

```bash
npm --prefix web ci
uv run build
uv run serve
```

Open <http://127.0.0.1:8000>. The build checks TypeScript types and writes assets
to `web/dist/`. FastAPI serves those assets and `/api` on the same origin.

Set `API_HOST` and `API_PORT` in `.env` to change the listen address and port.
The default address is loopback and the app has no authentication.

## Conversations

Choose a character to start a conversation or select an existing thread in the
sidebar. The character editor creates custom profiles and assigns their slugs.
The thread and character menus also support deletion.

The transcript shows the retained message window. Once older exchanges are
summarized, the **Earlier Memory** section shows the summary.

## Live replies

Streaming is enabled by default for Ollama. In `runtime/settings.json`, set
`"streaming": false` and restart the backend to switch Ollama to complete
replies. If the setting is absent, the default is `true`. `STREAMING` in
`.env` supplies its value on first startup.

Each paragraph separated by a blank line appears in its own bubble. The server
stores the completed reply as one assistant message. Gemini and
OpenAI-compatible responses appear after the provider returns the full reply.

## Development

Start the backend and Vite in separate terminals.

```bash
uv run serve
npm --prefix web run dev
```

Open <http://localhost:5173>. Vite proxies `/api` to `http://127.0.0.1:8000`.
Run frontend checks from the project root.

```bash
npm --prefix web run lint
npm --prefix web run test:unit
npm --prefix web run typecheck
```

`uv run test` includes ESLint and Vitest. The CI frontend job also runs the
production build to check TypeScript types.
