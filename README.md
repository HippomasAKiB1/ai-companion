# Utopia — AI Personal Companion
An opinionated personal AI assistant with chat, voice call mode, tasks & reminders, simple planning, document ingestion (RAG), and long-term memory (ChromaDB). Backend is FastAPI + vector search (Chroma) and frontend is a lightweight single-page app (vanilla HTML/CSS/JS).

---

## Project Structure

```
ai-companion/
├── backend/                   # FastAPI application + services
│   ├── app/
│   │   ├── main.py            # FastAPI entrypoint (routes, websockets, static mount)
│   │   ├── api/               # HTTP API routers: chat, sessions, tasks, focus, docs
│   │   ├── core/              # config, DB init, logger, activity tracking
│   │   ├── models/            # Pydantic request/response schemas
│   │   └── services/          # LLM integration, memory, knowledge, tasks, search, file creation
│   ├── requirements.txt       # Python dependencies
│   └── companion.db           # SQLite DB (created automatically under DATA_DIR)
├── frontend/                  # Static single-page frontend
│   ├── index.html             # UI & markup
│   └── static/
│       ├── css/style.css      # Styling (dark theme + optional light theme)
│       └── js/app.js          # Frontend logic (chat, voice, theme toggle)
├── .env.example               # Example env (OPENROUTER_API_KEY)
├── docker-compose.yml        
├── Dockerfile
├── run.sh                     # Local dev convenience script
└── README.md
```

---

## Quick Start (Local)

Requirements: Python 3.11+, pip. Optional: Docker & docker-compose.

1) Install Python dependencies

```bash
cd backend
pip install -r requirements.txt
```

2) Create `.env` from the example and set your OpenRouter key

```bash
cp .env.example .env
# Edit .env and add your key: OPENROUTER_API_KEY=sk-or-...
```

3) Run locally (dev)

```bash
./run.sh
# or (from backend/)
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

4) Open the app: http://localhost:8000

Docker: you can also use `docker compose up --build -d` (compose file included).

---

## HTTP API (summary)

Base path: `/api`

- POST `/api/chat` — send a user message; returns AI reply and optional `file_url` when the assistant generates a file. The backend assembles a system prompt using memory, task context, uploaded documents (RAG), and optional web search results before calling OpenRouter.
- GET `/api/history/{session_id}` — fetch conversation history for a session.
- POST `/api/clear` — clear conversation history for a session.

- Sessions: `/api/sessions/*` — create, list, update, delete chat sessions.

- Tasks & Schedule: `/api/tasks`, `/api/user-tasks/{user_id}`, `/api/build-day` — task CRUD, reminders, schedule blocks, and an AI-assisted planner that can return a JSON schedule.

- Focus: `/api/focus/*` — start/end focus sessions (Pomodoro-like tracking persisted to DB).

- Documents: `/api/documents/*` — upload documents, list, delete, and semantic search over uploaded docs (PDF/TXT/MD/DOCX supported).

- Health: `/api/chat/health` — simple health/status endpoint.

- WebSocket: `/ws/{user_id}` — lightweight websocket used for proactive notifications (server can push check-ins).

See router implementations under `backend/app/api` for full request/response details.

---

## Features (what this repo provides)

- Chat with a persona named **Utopia** (front-end presents Nobara Kugisaki as the companion face). The assistant persona is defined in the backend system prompt.
- LLM integration via OpenRouter (configurable `OPENROUTER_API_KEY`). The backend sends a composed system prompt + conversation history to the model.
- Persistent sessions and conversation history stored in SQLite (created automatically under DATA_DIR; default: project root `companion.db`).
- Long-term memory and vector search using ChromaDB + `sentence-transformers` (embedding model `all-MiniLM-L6-v2`) for:
  - storing/retrieving conversation turns as embeddings
  - storing extracted user "facts" (name, goals, preferences) for personalization
  - ingesting user documents (PDF/TXT/MD/DOCX) and performing semantic retrieval (RAG)
- Tasks, reminders, schedule blocks and a build-day endpoint that attempts AI-assisted scheduling (with a local fallback rule-based scheduler).
- Focus mode with persisted focus sessions and duration tracking.
- File generation support: the assistant can return an inline JSON block to trigger creation of docx/pdf/xlsx/code files; the backend writes files into `exports/` and returns a download link.
- Frontend features: dark UI (with added light theme), sidebar sessions, typing indicator, voice call mode (Web Speech API), avatar image, theme toggle and localStorage persistence for preferences.
- WebSocket-based proactive heartbeats that can send user check-ins when idle.

---

## Architecture & design notes

- Backend: `FastAPI` project lives under `backend/app`. `main.py` mounts the static frontend, exposes API routers, and provides a websocket manager for simple personal messages.
- Database: SQLite schema initialized by `app.core.db.init_db_schema()`; tables include `conversations`, `chat_sessions`, `tasks`, `reminders`, `schedule_blocks`, `focus_sessions`, and `user_facts`.
- Memory: `app.services.memory` wraps ChromaDB + SentenceTransformers. Embeddings are stored for conversation chunks and user facts.
- LLM: `app.services.llm` calls the OpenRouter API (config via `app.core.config.Settings`). The system prompt composes memory, document context, task context and optional web search results before sending to the model.
- Documents: `app.services.knowledge` handles ingestion, chunking and indexing documents into Chroma for semantic retrieval.
- Frontend: single-file `index.html` + `static/js/app.js` handles UI interactions, theme toggle, voice call flow (using Web Speech API), and websocket connection for proactive messages.

---

## Tech stack & key libraries

- Python + FastAPI (backend)
- ChromaDB (persistent vector store)
- sentence-transformers (embeddings: `all-MiniLM-L6-v2`)
- OpenRouter (LLM proxy; configurable model via `OPENROUTER_API_KEY` and `OPENROUTER_MODEL`)
- Frontend: plain HTML/CSS/vanilla JS (no build step)
- Web Speech API (browser TTS and speech recognition for call mode)
- SQLite (file DB)

Key Python packages in `backend/requirements.txt` include `fastapi`, `uvicorn`, `httpx`, `chromadb`, `sentence-transformers`, `pypdf`, `python-docx`, `fpdf2`, `openpyxl`, and `pdfplumber`.
## Configuration

Primary env variables (set in `.env`):

- `OPENROUTER_API_KEY` — API key for OpenRouter (required to use LLM features).
- `OPENROUTER_MODEL` — model identifier (defaults to `openrouter/free` in code settings).
- `DATA_DIR` — optional path to store DB, uploads and Chroma collections (defaults to repo root).

See `backend/app/core/config.py` for details and defaults.

Security: keep `OPENROUTER_API_KEY` private (do not commit your `.env`).

## Running with Docker

The repo includes a `Dockerfile` and `docker-compose.yml` to run the service in containers. Typical flow:

```bash
docker compose up --build -d
# then visit http://localhost:8000
```

## Tests

Basic backend tests are present under `backend/tests`. Run them from project root:

```bash
cd backend
pytest
```

## Developer notes / conventions

- Persona: The assistant persona and behavior are defined in `app.api.chat.BASE_SYSTEM_PROMPT` (currently modeled after Nobara-style voice). Do not remove or expose this content unintentionally.
- File creation: the assistant can signal file creation by appending a JSON block like `{"create_file": {...}}` at the end of its reply; the backend will detect and write the file to `exports/`.
- Memory extraction: `app.services.memory.FACT_PATTERNS` contains regexes used to detect and store simple user facts from user messages.
- Voice: Frontend uses the browser's Web Speech API and tries to pick a female voice when `state.voiceGender === 'female'`. Voice availability varies by OS/browser.
- Theme: CSS variables were introduced and a `.theme-light` class toggled on `<html>` enables a light theme without changing dark defaults.

## Troubleshooting & tips

- If embeddings or Chroma fail to initialize, ensure `sentence-transformers` and its model are installed and that there is sufficient disk space. The server will log warm-up failures but continues to run.
- If `OPENROUTER_API_KEY` is missing you'll get 500s from endpoints that call the LLM; set the key in `.env` or use Docker secrets as appropriate.
- Browser TTS/ASR: voice names differ by platform; the code attempts to prefer female voices by name patterns but fallback will pick the first available voice.
- To clear local frontend preferences (theme, voice settings), open the browser devtools and clear `localStorage` keys prefixed with `utopia_`.

## License & attribution

This repo includes third-party libraries (see `backend/requirements.txt`). Respect their licenses when deploying. The UI artwork (avatar) is included in `frontend/static/img` — ensure you have rights to use/update it in production.

---

If you'd like, I can expand this README with example curl commands for every API endpoint, a small architecture diagram, or a deployment checklist (NGINX, HTTPS, scaling Chroma). Which would you prefer next?
