# Web frontend

Vue 3 + TypeScript + Vite + Tailwind CSS v4 frontend for the Roleplay Chatbot API.

## Development

Install dependencies:

```bash
npm --prefix web install
```

Start the FastAPI backend (in one terminal) and Vite dev server (in another):

```bash
uv run serve
npm --prefix web run dev
```

Open `http://localhost:5173`. Vite proxies `/api` to `http://127.0.0.1:8000`.

## Validation & Build

```bash
npm --prefix web run test
uv run build
```

The build checks TypeScript types and writes the production assets to `web/dist/`.
Run `uv run serve` from the project root to open the built interface at
`http://localhost:8000` alongside the API.

## Structure

```text
web/src/
├── api/          Typed /api fetch client, response models, prose formatter, and tests
├── assets/       Tailwind v4 @theme design tokens (dark/light)
├── components/   CharacterCard, ThreadSidebar, ChatMessage
├── composables/  useChat state and conversation actions
└── views/        CharacterSelectView and ChatView
```
