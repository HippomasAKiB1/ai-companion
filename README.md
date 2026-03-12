# Aria — AI Personal Companion
### Stage 1: Core Chat System

A warm, intelligent AI companion built with FastAPI + Anthropic Claude + Vanilla JS.

---

## Project Structure

```
ai-companion/
├── backend/
│   ├── main.py              # FastAPI app — chat, history, API endpoints
│   ├── requirements.txt     # Python dependencies
│   └── companion.db         # SQLite database (auto-created on first run)
├── frontend/
│   ├── index.html           # Main chat UI
│   └── static/
│       ├── css/style.css    # Styling
│       └── js/app.js        # Frontend logic
├── .env.example             # Environment variables template
├── run.sh                   # Quick start script
└── README.md
```

---

## Quick Start

### 1. Install dependencies

```bash
cd backend
pip install -r requirements.txt
```

### 2. Set your API key

```bash
cp .env.example .env
# Edit .env and add: ANTHROPIC_API_KEY=sk-ant-...
```

### 3. Run

```bash
chmod +x run.sh
./run.sh
```

Open **http://localhost:8000** in your browser.

---

## API Endpoints

| Method | Endpoint                  | Description                     |
|--------|---------------------------|---------------------------------|
| POST   | `/api/chat`               | Send a message, get a reply     |
| GET    | `/api/history/{session}`  | Load conversation history       |
| POST   | `/api/clear`              | Clear a session's history       |
| GET    | `/api/health`             | Health check                    |

### Chat request example

```json
POST /api/chat
{
  "message": "Help me plan my day",
  "session_id": "user_123"
}
```

```json
Response:
{
  "reply": "Sure! Let's start with your top priorities...",
  "session_id": "user_123",
  "timestamp": "2025-01-15T09:00:00"
}
```

---

## What's Built (Stage 1)

- [x] FastAPI backend with CORS
- [x] SQLite persistence (conversations + user_facts tables)
- [x] Conversation history loaded per session
- [x] Claude claude-sonnet-4-5 integration with companion persona ("Aria")
- [x] Clean dark chat UI with ambient design
- [x] Quick prompt shortcuts
- [x] Auto-resizing textarea
- [x] Typing indicator
- [x] Clear / new session controls

---

## Roadmap

| Stage | Feature                          | Status     |
|-------|----------------------------------|------------|
| 1     | Core chat system                 | ✅ Complete |
| 2     | Long-term memory (vector DB)     | 🔜 Next    |
| 3     | Tasks & reminders module         | 📋 Planned |
| 4     | RAG knowledge retrieval          | 📋 Planned |
| 5     | Emotion / sentiment detection    | 📋 Planned |
| 6     | Personalization engine           | 📋 Planned |

---

## Tech Stack

- **Backend**: FastAPI, Python 3.11+
- **AI Model**: Anthropic Claude (claude-sonnet-4-5)
- **Database**: SQLite (via Python stdlib)
- **Frontend**: HTML, CSS, Vanilla JavaScript
- **Fonts**: Instrument Serif + DM Sans
