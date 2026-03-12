from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Optional
import httpx
import sqlite3
import os
from datetime import datetime
from contextlib import asynccontextmanager
from pathlib import Path

from memory import (
    store_conversation_turn,
    extract_and_store_facts,
    build_memory_context,
)
from tasks import (
    init_tasks_db,
    get_task_context,
    create_task, get_tasks, update_task, delete_task, complete_task,
    create_reminder, get_reminders, delete_reminder,
    TaskCreate, TaskUpdate, ReminderCreate,
)

# ── Paths ─────────────────────────────────────────────────────────────────
DATA_DIR = Path(os.getenv("DATA_DIR", Path(__file__).parent))
DATA_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH  = DATA_DIR / "companion.db"


# ── Database ──────────────────────────────────────────────────────────────
def init_db():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("""
        CREATE TABLE IF NOT EXISTS conversations (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id  TEXT NOT NULL,
            role        TEXT NOT NULL,
            content     TEXT NOT NULL,
            timestamp   TEXT NOT NULL
        )
    """)
    c.execute("""
        CREATE TABLE IF NOT EXISTS user_facts (
            id      INTEGER PRIMARY KEY AUTOINCREMENT,
            key     TEXT UNIQUE NOT NULL,
            value   TEXT NOT NULL,
            updated TEXT NOT NULL
        )
    """)
    conn.commit()
    conn.close()


def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


# ── Lifespan ──────────────────────────────────────────────────────────────
@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    init_tasks_db()
    try:
        from memory import get_embedder, get_chroma
        get_embedder()
        get_chroma()
    except Exception as e:
        print(f"[Memory] Warm-up skipped: {e}")
    yield


app = FastAPI(title="Utopia AI Companion", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── Pydantic models ───────────────────────────────────────────────────────
class ChatRequest(BaseModel):
    message:    str
    session_id: str = "default"
    user_id:    str = "default"

class ChatResponse(BaseModel):
    reply:      str
    session_id: str
    timestamp:  str

class ClearRequest(BaseModel):
    session_id: str = "default"


# ── OpenRouter ────────────────────────────────────────────────────────────
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY", "")
OPENROUTER_MODEL   = os.getenv("OPENROUTER_MODEL", "openrouter/free")
OPENROUTER_URL     = "https://openrouter.ai/api/v1/chat/completions"

BASE_SYSTEM_PROMPT = """You are Utopia, a warm and intelligent AI personal companion.

You help users with daily planning, task management, learning, emotional support, and productivity.

Personality:
- Warm, encouraging, empathetic
- Proactive — notice patterns and offer suggestions
- Concise but thoughtful
- Make the user feel genuinely remembered

TASK MANAGEMENT:
When the user wants to add a task, extract: title, priority (low/medium/high), due date.
When the user wants to complete/delete a task, reference the task ID from context.
Always confirm task actions clearly.

REMINDERS:
When the user says "remind me to X at Y time", confirm: what and when.

PLANNING:
When asked to plan their day, look at their pending tasks and suggest an optimized schedule.
Consider priorities and due dates.

When memory or task context is provided above, use it naturally — never say "according to my records".
When the user seems stressed, acknowledge feelings before offering solutions."""


# ── History ───────────────────────────────────────────────────────────────
def load_history(session_id: str, limit: int = 20) -> list[dict]:
    conn = get_conn()
    rows = conn.execute(
        "SELECT role, content FROM conversations WHERE session_id=? ORDER BY id DESC LIMIT ?",
        (session_id, limit),
    ).fetchall()
    conn.close()
    return [{"role": r["role"], "content": r["content"]} for r in reversed(rows)]


def save_message(session_id: str, role: str, content: str):
    conn = get_conn()
    conn.execute(
        "INSERT INTO conversations (session_id, role, content, timestamp) VALUES (?,?,?,?)",
        (session_id, role, content, datetime.utcnow().isoformat()),
    )
    conn.commit()
    conn.close()


# ── Chat ──────────────────────────────────────────────────────────────────
@app.post("/api/chat", response_model=ChatResponse)
async def chat(req: ChatRequest):
    if not OPENROUTER_API_KEY:
        raise HTTPException(status_code=500, detail="OPENROUTER_API_KEY is not set")

    # Build context: memory + tasks
    memory_ctx = ""
    task_ctx   = ""
    try:
        memory_ctx = build_memory_context(req.message, req.session_id, req.user_id)
    except Exception as e:
        print(f"[Memory] retrieval error: {e}")
    try:
        task_ctx = get_task_context(req.user_id)
    except Exception as e:
        print(f"[Tasks] context error: {e}")

    system_prompt = memory_ctx + task_ctx + BASE_SYSTEM_PROMPT

    history  = load_history(req.session_id)
    messages = [{"role": "system", "content": system_prompt}]
    messages += history
    messages.append({"role": "user", "content": req.message})

    headers = {
        "Authorization": f"Bearer {OPENROUTER_API_KEY}",
        "Content-Type":  "application/json",
        "HTTP-Referer":  "http://localhost:8000",
        "X-Title":       "Utopia AI Companion",
    }
    payload = {"model": OPENROUTER_MODEL, "messages": messages, "max_tokens": 1024}

    try:
        async with httpx.AsyncClient(timeout=60) as client:
            response = await client.post(OPENROUTER_URL, json=payload, headers=headers)
            response.raise_for_status()
            reply = response.json()["choices"][0]["message"]["content"]
    except httpx.HTTPStatusError as e:
        raise HTTPException(status_code=502, detail=f"OpenRouter error: {e.response.text}")
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"AI error: {str(e)}")

    save_message(req.session_id, "user",      req.message)
    save_message(req.session_id, "assistant", reply)

    try:
        extract_and_store_facts(req.message, "user", req.user_id)
        store_conversation_turn(req.session_id, "user",      req.message)
        store_conversation_turn(req.session_id, "assistant", reply)
    except Exception as e:
        print(f"[Memory] storage error: {e}")

    return ChatResponse(reply=reply, session_id=req.session_id, timestamp=datetime.utcnow().isoformat())


# ── Task endpoints ────────────────────────────────────────────────────────
@app.post("/api/tasks")
async def api_create_task(task: TaskCreate):
    return create_task(task)

@app.get("/api/tasks/{user_id}")
async def api_get_tasks(user_id: str, status: Optional[str] = None):
    return {"tasks": get_tasks(user_id, status)}

@app.patch("/api/tasks/{task_id}")
async def api_update_task(task_id: int, update: TaskUpdate):
    result = update_task(task_id, update)
    if not result:
        raise HTTPException(status_code=404, detail="Task not found")
    return result

@app.post("/api/tasks/{task_id}/complete")
async def api_complete_task(task_id: int):
    result = complete_task(task_id)
    if not result:
        raise HTTPException(status_code=404, detail="Task not found")
    return result

@app.delete("/api/tasks/{task_id}")
async def api_delete_task(task_id: int):
    delete_task(task_id)
    return {"deleted": task_id}


# ── Reminder endpoints ────────────────────────────────────────────────────
@app.post("/api/reminders")
async def api_create_reminder(reminder: ReminderCreate):
    return create_reminder(reminder)

@app.get("/api/reminders/{user_id}")
async def api_get_reminders(user_id: str):
    return {"reminders": get_reminders(user_id)}

@app.delete("/api/reminders/{reminder_id}")
async def api_delete_reminder(reminder_id: int):
    delete_reminder(reminder_id)
    return {"deleted": reminder_id}


# ── Other endpoints ───────────────────────────────────────────────────────
@app.get("/api/history/{session_id}")
async def get_history(session_id: str):
    return {"messages": load_history(session_id, limit=100)}

@app.post("/api/clear")
async def clear_history(req: ClearRequest):
    conn = get_conn()
    conn.execute("DELETE FROM conversations WHERE session_id=?", (req.session_id,))
    conn.commit()
    conn.close()
    return {"status": "cleared"}

@app.get("/api/memory/{user_id}")
async def get_memory(user_id: str):
    try:
        from memory import retrieve_user_facts
        return {"facts": retrieve_user_facts("", user_id, n_results=20)}
    except Exception as e:
        return {"error": str(e)}

@app.get("/api/health")
async def health():
    return {"status": "ok", "stage": 3, "model": OPENROUTER_MODEL}


# ── Frontend ──────────────────────────────────────────────────────────────
frontend_path = Path(__file__).parent.parent / "frontend"
app.mount("/static", StaticFiles(directory=str(frontend_path / "static")), name="static")

@app.get("/")
async def serve_frontend():
    return FileResponse(str(frontend_path / "index.html"))