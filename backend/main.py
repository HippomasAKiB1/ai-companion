from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Optional
import httpx, sqlite3, os, json
from datetime import datetime, date
from contextlib import asynccontextmanager
from pathlib import Path
from dotenv import load_dotenv
load_dotenv()

from memory import store_conversation_turn, extract_and_store_facts, build_memory_context
from tasks import (
    init_tasks_db, get_task_context,
    create_task, get_tasks, update_task, delete_task, complete_task,
    create_reminder, get_reminders, delete_reminder, dismiss_reminder, get_due_reminders,
    create_schedule_block, get_schedule_blocks, clear_schedule,
    start_focus, end_focus,
    TaskCreate, TaskUpdate, ReminderCreate, ScheduleBlockCreate, FocusSessionCreate,
)

DATA_DIR = Path(os.getenv("DATA_DIR", Path(__file__).parent))
DATA_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH  = DATA_DIR / "companion.db"

def init_db():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("""CREATE TABLE IF NOT EXISTS conversations (
        id INTEGER PRIMARY KEY AUTOINCREMENT, session_id TEXT NOT NULL,
        role TEXT NOT NULL, content TEXT NOT NULL, timestamp TEXT NOT NULL)""")
    c.execute("""CREATE TABLE IF NOT EXISTS user_facts (
        id INTEGER PRIMARY KEY AUTOINCREMENT, key TEXT UNIQUE NOT NULL,
        value TEXT NOT NULL, updated TEXT NOT NULL)""")
    conn.commit(); conn.close()

def get_conn():
    conn = sqlite3.connect(DB_PATH); conn.row_factory = sqlite3.Row; return conn

@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db(); init_tasks_db()
    try:
        from memory import get_embedder, get_chroma
        get_embedder(); get_chroma()
    except Exception as e:
        print(f"[Memory] Warm-up skipped: {e}")
    yield

app = FastAPI(title="Utopia AI Companion", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

class ChatRequest(BaseModel):
    message: str; session_id: str = "default"; user_id: str = "default"
class ChatResponse(BaseModel):
    reply: str; session_id: str; timestamp: str
class ClearRequest(BaseModel):
    session_id: str = "default"

OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY", "")
OPENROUTER_MODEL   = os.getenv("OPENROUTER_MODEL", "openrouter/free")
OPENROUTER_URL     = "https://openrouter.ai/api/v1/chat/completions"

BASE_SYSTEM_PROMPT = """You are Utopia, a warm and intelligent AI life companion.

You help with planning, tasks, learning, and emotional support.

TASK & PLANNING INTELLIGENCE:
- When the user asks to "plan my day" or "build my schedule", respond with a JSON schedule block like:
  {"schedule": [{"time": "09:00", "end": "10:30", "title": "Deep Work - ML Study", "type": "work"}, ...]}
  Always include breaks. Use energy levels if known. Then explain it warmly.

- When asked to break down a task, respond with:
  {"subtasks": ["Research topic", "Outline structure", "Write draft", "Review"]}
  Then explain briefly.

- For task creation from chat, confirm clearly: what, when, priority.

REMINDERS:
- hard = critical/urgent (exam, meeting, deadline)
- soft = habits/wellness (drink water, stretch)
- Always confirm type when creating.

ENERGY PLANNING:
- morning = high focus work
- afternoon = medium tasks, meetings
- evening = light tasks, review, planning

Be warm, proactive, and make the user feel genuinely supported.
Never say "according to my records" — speak naturally as a companion who knows them."""

def ensure_db():
    try:
        init_db()
        init_tasks_db()
    except Exception as e:
        print(f"[ensure_db] {e}")

def load_history(session_id: str, limit: int = 20) -> list[dict]:
    ensure_db()
    conn = get_conn()
    try:
        rows = conn.execute(
            "SELECT role, content FROM conversations WHERE session_id=? ORDER BY id DESC LIMIT ?",
            (session_id, limit)).fetchall()
        return [{"role": r["role"], "content": r["content"]} for r in reversed(rows)]
    except Exception as e:
        print(f"[load_history] {e}")
        return []
    finally:
        conn.close()

def save_message(session_id: str, role: str, content: str):
    ensure_db()
    conn = get_conn()
    try:
        conn.execute("INSERT INTO conversations (session_id,role,content,timestamp) VALUES (?,?,?,?)",
            (session_id, role, content, datetime.utcnow().isoformat()))
        conn.commit()
    except Exception as e:
        print(f"[save_message] {e}")
    finally:
        conn.close()

@app.post("/api/chat", response_model=ChatResponse)
async def chat(req: ChatRequest):
    if not OPENROUTER_API_KEY:
        raise HTTPException(status_code=500, detail="OPENROUTER_API_KEY is not set")

    # Ensure DB tables exist (safe to call repeatedly)
    try: init_db()
    except Exception as e: print(f"[DB init] {e}")

    memory_ctx = ""
    task_ctx   = ""
    try: memory_ctx = build_memory_context(req.message, req.session_id, req.user_id)
    except Exception as e: print(f"[Memory] {e}")
    try: task_ctx = get_task_context(req.user_id)
    except Exception as e: print(f"[Tasks] {e}")

    system_prompt = memory_ctx + task_ctx + BASE_SYSTEM_PROMPT

    try:
        history = load_history(req.session_id)
    except Exception as e:
        print(f"[History load] {e}")
        history = []

    messages = [{"role": "system", "content": system_prompt}] + history
    messages.append({"role": "user", "content": req.message})

    headers = {
        "Authorization": f"Bearer {OPENROUTER_API_KEY}",
        "Content-Type":  "application/json",
        "HTTP-Referer":  "http://localhost:8000",
        "X-Title":       "Utopia AI Companion",
    }
    try:
        async with httpx.AsyncClient(timeout=60) as client:
            r = await client.post(
                OPENROUTER_URL,
                json={"model": OPENROUTER_MODEL, "messages": messages, "max_tokens": 1024},
                headers=headers,
            )
            r.raise_for_status()
            data = r.json()
            reply = data["choices"][0]["message"]["content"]
    except httpx.HTTPStatusError as e:
        detail = e.response.text
        print(f"[OpenRouter HTTP] {detail}")
        raise HTTPException(status_code=502, detail=f"OpenRouter error: {detail}")
    except KeyError as e:
        print(f"[OpenRouter parse] {e} — response: {r.text}")
        raise HTTPException(status_code=502, detail=f"Unexpected response from AI: {str(e)}")
    except Exception as e:
        import traceback; traceback.print_exc()
        raise HTTPException(status_code=502, detail=f"AI error: {str(e)}")

    try: save_message(req.session_id, "user", req.message)
    except Exception as e: print(f"[Save user msg] {e}")
    try: save_message(req.session_id, "assistant", reply)
    except Exception as e: print(f"[Save reply] {e}")
    try:
        extract_and_store_facts(req.message, "user", req.user_id)
        store_conversation_turn(req.session_id, "user", req.message)
        store_conversation_turn(req.session_id, "assistant", reply)
    except Exception as e: print(f"[Memory store] {e}")

    return ChatResponse(reply=reply, session_id=req.session_id, timestamp=datetime.utcnow().isoformat())

# ── Tasks ─────────────────────────────────────────────────────
@app.post("/api/tasks")
async def api_create_task(task: TaskCreate):
    return create_task(task)

@app.get("/api/user-tasks/{user_id}")
async def api_get_tasks(user_id: str, status: Optional[str] = None):
    return {"tasks": get_tasks(user_id, status)}

@app.patch("/api/tasks/{task_id}")
async def api_update_task(task_id: int, update: TaskUpdate):
    result = update_task(task_id, update)
    if not result: raise HTTPException(404, "Task not found")
    return result

@app.post("/api/tasks/{task_id}/complete")
async def api_complete_task(task_id: int):
    result = complete_task(task_id)
    if not result: raise HTTPException(404, "Task not found")
    return result

@app.delete("/api/tasks/{task_id}")
async def api_delete_task(task_id: int): delete_task(task_id); return {"deleted": task_id}

# ── Reminders ─────────────────────────────────────────────────
@app.post("/api/reminders")
async def api_create_reminder(reminder: ReminderCreate): return create_reminder(reminder)

@app.get("/api/user-reminders/{user_id}")
async def api_get_reminders(user_id: str): return {"reminders": get_reminders(user_id)}

@app.get("/api/user-reminders/{user_id}/due")
async def api_due_reminders(user_id: str): return {"reminders": get_due_reminders(user_id)}

@app.post("/api/reminders/{reminder_id}/dismiss")
async def api_dismiss_reminder(reminder_id: int): dismiss_reminder(reminder_id); return {"dismissed": reminder_id}

@app.delete("/api/reminders/{reminder_id}")
async def api_delete_reminder(reminder_id: int): delete_reminder(reminder_id); return {"deleted": reminder_id}

# ── Schedule ──────────────────────────────────────────────────
@app.post("/api/schedule")
async def api_create_block(block: ScheduleBlockCreate): return create_schedule_block(block)

@app.get("/api/user-schedule/{user_id}/{date}")
async def api_get_schedule(user_id: str, date: str): return {"blocks": get_schedule_blocks(user_id, date)}

@app.delete("/api/user-schedule/{user_id}/{date}")
async def api_clear_schedule(user_id: str, date: str): clear_schedule(user_id, date); return {"cleared": date}

@app.post("/api/schedule/bulk")
async def api_bulk_schedule(payload: dict):
    from datetime import date as date_type
    user_id  = payload.get("user_id", "default")
    date_str = payload.get("date", date_type.today().isoformat())
    blocks   = payload.get("blocks", [])
    clear_schedule(user_id, date_str)
    created  = []
    for b in blocks:
        block = ScheduleBlockCreate(
            title=b.get("title", ""),
            start_time=b.get("time", "09:00"),
            end_time=b.get("end", "10:00"),
            block_type=b.get("type", "work"),
            date=date_str,
            user_id=user_id,
        )
        created.append(create_schedule_block(block))
    return {"blocks": created}


@app.post("/api/build-day")
async def api_build_day(payload: dict):
    from datetime import date as date_type, datetime, timedelta
    import json, re

    user_id  = payload.get("user_id", "default")
    date_str = date_type.today().isoformat()
    now_str  = datetime.now().strftime("%H:%M")

    tasks = get_tasks(user_id, status="pending")
    if not tasks:
        return {"blocks": [], "message": "No pending tasks to schedule."}

    task_lines = "\n".join([
        f"- {t['title']} | priority: {t['priority']} | duration: {t.get('est_minutes',30)} min | energy: {t.get('energy','any')}"
        for t in tasks
    ])

    ai_prompt = f"""You are an expert daily planner AI. The current time is {now_str}.

The user has these tasks:
{task_lines}

Build the optimal schedule for today. Rules:
1. Start from current time {now_str}
2. High priority tasks and morning-energy tasks go first
3. Insert a 15-min break after every 90 minutes of work
4. Respect each task's estimated duration exactly
5. Types must be one of: work, study, meeting, break

Return ONLY a valid JSON object. No explanation, no markdown, no backticks. Just raw JSON:
{{"schedule":[{{"time":"HH:MM","end":"HH:MM","title":"task name","type":"work"}}]}}"""

    blocks = None

    if OPENROUTER_API_KEY:
        try:
            async with httpx.AsyncClient(timeout=30) as client:
                r = await client.post(
                    OPENROUTER_URL,
                    headers={
                        "Authorization": f"Bearer {OPENROUTER_API_KEY}",
                        "Content-Type": "application/json",
                        "HTTP-Referer": "http://localhost:8000",
                        "X-Title": "Utopia Planner",
                    },
                    json={
                        "model": OPENROUTER_MODEL,
                        "messages": [
                            {"role": "system", "content": "You are a scheduling assistant. You output only raw JSON. Never use markdown or backticks."},
                            {"role": "user",   "content": ai_prompt},
                        ],
                        "max_tokens": 800,
                        "temperature": 0.3,
                    },
                )
                r.raise_for_status()
                raw = r.json()["choices"][0]["message"]["content"].strip()

                # Aggressively clean the response
                raw = re.sub(r"```json", "", raw, flags=re.IGNORECASE)
                raw = re.sub(r"```",     "", raw)
                raw = raw.strip()

                # Extract JSON object
                match = re.search(r'\{"schedule"\s*:\s*\[[\s\S]*?\]\s*\}', raw)
                if match:
                    data   = json.loads(match.group())
                    blocks = data.get("schedule", [])
                    print(f"[build-day] AI returned {len(blocks)} blocks")

        except Exception as e:
            print(f"[build-day] AI failed: {e} — falling back to rule-based")

    # Fallback: rule-based scheduler
    if not blocks:
        print("[build-day] Using rule-based fallback")
        priority_order = {"high": 0, "medium": 1, "low": 2}
        energy_order   = {"morning": 0, "any": 1, "afternoon": 2, "evening": 3}
        tasks_sorted   = sorted(tasks, key=lambda t: (
            priority_order.get(t["priority"], 1),
            energy_order.get(t.get("energy", "any"), 1),
        ))
        current      = datetime.strptime(now_str, "%H:%M")
        blocks       = []
        work_minutes = 0

        for i, task in enumerate(tasks_sorted):
            est = int(task.get("est_minutes") or 30)
            tl  = task["title"].lower()

            if any(w in tl for w in ["sleep", "nap", "rest", "eat", "food", "lunch", "dinner", "breakfast"]):
                btype = "break"
            elif any(w in tl for w in ["study", "learn", "read", "course"]):
                btype = "study"
            elif any(w in tl for w in ["call", "meet", "meeting", "zoom"]):
                btype = "meeting"
            else:
                btype = "work"

            # Insert break if 90+ min of work accumulated
            if work_minutes >= 90 and btype != "break":
                b_start  = current.strftime("%H:%M")
                current += timedelta(minutes=15)
                blocks.append({"time": b_start, "end": current.strftime("%H:%M"), "title": "Break", "type": "break"})
                work_minutes = 0

            start_str = current.strftime("%H:%M")
            current  += timedelta(minutes=est)
            blocks.append({"time": start_str, "end": current.strftime("%H:%M"), "title": task["title"], "type": btype})

            if btype != "break":
                work_minutes += est

    # Save to DB
    clear_schedule(user_id, date_str)
    created = []
    for b in blocks:
        created.append(create_schedule_block(ScheduleBlockCreate(
            title=b.get("title", ""),
            start_time=b.get("time", "09:00"),
            end_time=b.get("end", "10:00"),
            block_type=b.get("type", "work"),
            date=date_str,
            user_id=user_id,
        )))

    return {"blocks": created, "message": f"Scheduled {len(created)} blocks."}

# ── Focus ─────────────────────────────────────────────────────
@app.post("/api/focus/start")
async def api_start_focus(session: FocusSessionCreate): return start_focus(session)

@app.post("/api/focus/{session_id}/end")
async def api_end_focus(session_id: int, completed: bool = True): return end_focus(session_id, completed)

# ── Other ─────────────────────────────────────────────────────
@app.get("/api/history/{session_id}")
async def get_history(session_id: str): return {"messages": load_history(session_id, 100)}

@app.post("/api/clear")
async def clear_history(req: ClearRequest):
    conn = get_conn(); conn.execute("DELETE FROM conversations WHERE session_id=?", (req.session_id,)); conn.commit(); conn.close()
    return {"status": "cleared"}

@app.get("/api/memory/{user_id}")
async def get_memory(user_id: str):
    try:
        from memory import retrieve_user_facts
        return {"facts": retrieve_user_facts("", user_id, n_results=20)}
    except Exception as e: return {"error": str(e)}

@app.get("/api/health")
async def health(): return {"status": "ok", "stage": "3+", "model": OPENROUTER_MODEL}

frontend_path = Path(__file__).parent.parent / "frontend"
app.mount("/static", StaticFiles(directory=str(frontend_path / "static")), name="static")

@app.get("/")
async def serve_frontend(): return FileResponse(str(frontend_path / "index.html"))