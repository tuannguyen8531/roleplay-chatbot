# Web frontend

Reserved for the Vue 3 + TypeScript + Vite frontend, following `novel-ai-trans`.
There is no frontend application or Node dependency installation in this phase.

When frontend implementation begins, organize it as:

```text
web/
├── src/
│   ├── api/          HTTP client and backend contract types
│   ├── components/   Character cards, conversation list, and chat messages
│   ├── composables/  Async state and conversation actions
│   ├── views/        Character selection and chat screens
│   └── assets/       Styles and visual assets
├── package.json
└── vite.config.ts
```

Use `/api` as the backend base path. During development, proxy `/api` from Vite
(port 5173) to FastAPI (port 8000). Keep LLM credentials on the backend. Frontend
build output will belong in `web/dist/`, which Git already ignores.

Initial workflows: browse characters, create/list/resume/delete conversations,
send messages, and display loading/error states. Authentication, user-specific
memory, complete message history, and production deployment remain future work.
