"""
Stage 3+ — AI Life Planner Module
Tasks, Reminders, Schedule Blocks, Habits, Focus Sessions
"""

import sqlite3
import os
from datetime import datetime, date, timedelta
from pathlib import Path
from typing import Optional
from pydantic import BaseModel

DATA_DIR = Path(os.getenv("DATA_DIR", Path(__file__).parent))
DB_PATH  = DATA_DIR / "companion.db"


def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_tasks_db():
    conn = get_conn()
    c = conn.cursor()

    c.execute("""
        CREATE TABLE IF NOT EXISTS tasks (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id     TEXT NOT NULL DEFAULT 'default',
            title       TEXT NOT NULL,
            description TEXT,
            priority    TEXT NOT NULL DEFAULT 'medium',
            status      TEXT NOT NULL DEFAULT 'pending',
            energy      TEXT DEFAULT 'any',
            due_date    TEXT,
            est_minutes INTEGER DEFAULT 30,
            created_at  TEXT NOT NULL,
            updated_at  TEXT NOT NULL
        )
    """)

    c.execute("""
        CREATE TABLE IF NOT EXISTS reminders (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id     TEXT NOT NULL DEFAULT 'default',
            title       TEXT NOT NULL,
            remind_at   TEXT NOT NULL,
            type        TEXT NOT NULL DEFAULT 'soft',
            status      TEXT NOT NULL DEFAULT 'pending',
            created_at  TEXT NOT NULL
        )
    """)

    c.execute("""
        CREATE TABLE IF NOT EXISTS schedule_blocks (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id     TEXT NOT NULL DEFAULT 'default',
            task_id     INTEGER,
            title       TEXT NOT NULL,
            start_time  TEXT NOT NULL,
            end_time    TEXT NOT NULL,
            block_type  TEXT DEFAULT 'work',
            date        TEXT NOT NULL,
            created_at  TEXT NOT NULL
        )
    """)

    c.execute("""
        CREATE TABLE IF NOT EXISTS focus_sessions (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id     TEXT NOT NULL DEFAULT 'default',
            task_id     INTEGER,
            task_title  TEXT,
            started_at  TEXT NOT NULL,
            ended_at    TEXT,
            duration_min INTEGER,
            completed   INTEGER DEFAULT 0
        )
    """)

    conn.commit()
    conn.close()


# ── Pydantic models ───────────────────────────────────────────

class TaskCreate(BaseModel):
    title:       str
    description: Optional[str] = None
    priority:    str = "medium"
    due_date:    Optional[str] = None
    energy:      str = "any"
    est_minutes: int = 30
    user_id:     str = "default"

class TaskUpdate(BaseModel):
    status:      Optional[str] = None
    priority:    Optional[str] = None
    due_date:    Optional[str] = None
    description: Optional[str] = None
    energy:      Optional[str] = None
    est_minutes: Optional[int] = None

class ReminderCreate(BaseModel):
    title:     str
    remind_at: str
    type:      str = "soft"
    user_id:   str = "default"

class ScheduleBlockCreate(BaseModel):
    title:      str
    start_time: str
    end_time:   str
    block_type: str = "work"
    date:       str
    task_id:    Optional[int] = None
    user_id:    str = "default"

class FocusSessionCreate(BaseModel):
    task_id:    Optional[int] = None
    task_title: str
    user_id:    str = "default"


# ── Task CRUD ─────────────────────────────────────────────────

def create_task(task: TaskCreate) -> dict:
    conn = get_conn()
    now  = datetime.utcnow().isoformat()
    cur  = conn.execute(
        """INSERT INTO tasks (user_id,title,description,priority,status,energy,due_date,est_minutes,created_at,updated_at)
           VALUES (?,?,?,?,?,?,?,?,?,?)""",
        (task.user_id, task.title, task.description, task.priority,
         "pending", task.energy, task.due_date, task.est_minutes, now, now),
    )
    conn.commit()
    row = conn.execute("SELECT * FROM tasks WHERE id=?", (cur.lastrowid,)).fetchone()
    conn.close()
    return dict(row)

def get_tasks(user_id: str, status: Optional[str] = None) -> list[dict]:
    conn = get_conn()
    if status:
        rows = conn.execute(
            "SELECT * FROM tasks WHERE user_id=? AND status=? ORDER BY priority DESC, due_date ASC",
            (user_id, status),
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM tasks WHERE user_id=? ORDER BY status ASC, priority DESC, due_date ASC",
            (user_id,),
        ).fetchall()
    conn.close()
    return [dict(r) for r in rows]

def update_task(task_id: int, update: TaskUpdate) -> Optional[dict]:
    conn   = get_conn()
    fields = {k: v for k, v in update.model_dump().items() if v is not None}
    if not fields:
        return None
    fields["updated_at"] = datetime.utcnow().isoformat()
    set_clause = ", ".join(f"{k}=?" for k in fields)
    conn.execute(f"UPDATE tasks SET {set_clause} WHERE id=?", (*fields.values(), task_id))
    conn.commit()
    row = conn.execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone()
    conn.close()
    return dict(row) if row else None

def delete_task(task_id: int):
    conn = get_conn()
    conn.execute("DELETE FROM tasks WHERE id=?", (task_id,))
    conn.commit()
    conn.close()

def complete_task(task_id: int):
    return update_task(task_id, TaskUpdate(status="completed"))


# ── Reminder CRUD ─────────────────────────────────────────────

def create_reminder(reminder: ReminderCreate) -> dict:
    conn = get_conn()
    now  = datetime.utcnow().isoformat()
    cur  = conn.execute(
        "INSERT INTO reminders (user_id,title,remind_at,type,status,created_at) VALUES (?,?,?,?,?,?)",
        (reminder.user_id, reminder.title, reminder.remind_at, reminder.type, "pending", now),
    )
    conn.commit()
    row = conn.execute("SELECT * FROM reminders WHERE id=?", (cur.lastrowid,)).fetchone()
    conn.close()
    return dict(row)

def get_reminders(user_id: str, status: Optional[str] = None) -> list[dict]:
    conn = get_conn()
    if status:
        rows = conn.execute(
            "SELECT * FROM reminders WHERE user_id=? AND status=? ORDER BY remind_at ASC",
            (user_id, status),
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM reminders WHERE user_id=? ORDER BY remind_at ASC",
            (user_id,),
        ).fetchall()
    conn.close()
    return [dict(r) for r in rows]

def dismiss_reminder(reminder_id: int):
    conn = get_conn()
    conn.execute("UPDATE reminders SET status='dismissed' WHERE id=?", (reminder_id,))
    conn.commit()
    conn.close()

def delete_reminder(reminder_id: int):
    conn = get_conn()
    conn.execute("DELETE FROM reminders WHERE id=?", (reminder_id,))
    conn.commit()
    conn.close()

def get_due_reminders(user_id: str) -> list[dict]:
    """Return reminders that are due right now (within last 2 min)."""
    conn = get_conn()
    now  = datetime.utcnow()
    two_min_ago = (now - timedelta(minutes=2)).isoformat()
    rows = conn.execute(
        """SELECT * FROM reminders
           WHERE user_id=? AND status='pending'
           AND remind_at <= ? AND remind_at >= ?
           ORDER BY remind_at ASC""",
        (user_id, now.isoformat(), two_min_ago),
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


# ── Schedule blocks ───────────────────────────────────────────

def create_schedule_block(block: ScheduleBlockCreate) -> dict:
    conn = get_conn()
    now  = datetime.utcnow().isoformat()
    cur  = conn.execute(
        """INSERT INTO schedule_blocks (user_id,task_id,title,start_time,end_time,block_type,date,created_at)
           VALUES (?,?,?,?,?,?,?,?)""",
        (block.user_id, block.task_id, block.title, block.start_time,
         block.end_time, block.block_type, block.date, now),
    )
    conn.commit()
    row = conn.execute("SELECT * FROM schedule_blocks WHERE id=?", (cur.lastrowid,)).fetchone()
    conn.close()
    return dict(row)

def get_schedule_blocks(user_id: str, date: str) -> list[dict]:
    conn = get_conn()
    rows = conn.execute(
        "SELECT * FROM schedule_blocks WHERE user_id=? AND date=? ORDER BY start_time ASC",
        (user_id, date),
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]

def clear_schedule(user_id: str, date: str):
    conn = get_conn()
    conn.execute("DELETE FROM schedule_blocks WHERE user_id=? AND date=?", (user_id, date))
    conn.commit()
    conn.close()


# ── Focus sessions ────────────────────────────────────────────

def start_focus(session: FocusSessionCreate) -> dict:
    conn = get_conn()
    now  = datetime.utcnow().isoformat()
    cur  = conn.execute(
        "INSERT INTO focus_sessions (user_id,task_id,task_title,started_at) VALUES (?,?,?,?)",
        (session.user_id, session.task_id, session.task_title, now),
    )
    conn.commit()
    row = conn.execute("SELECT * FROM focus_sessions WHERE id=?", (cur.lastrowid,)).fetchone()
    conn.close()
    return dict(row)

def end_focus(session_id: int, completed: bool = True) -> dict:
    conn     = get_conn()
    now      = datetime.utcnow()
    session  = conn.execute("SELECT * FROM focus_sessions WHERE id=?", (session_id,)).fetchone()
    duration = 0
    if session:
        started = datetime.fromisoformat(session["started_at"])
        duration = int((now - started).total_seconds() / 60)
    conn.execute(
        "UPDATE focus_sessions SET ended_at=?, duration_min=?, completed=? WHERE id=?",
        (now.isoformat(), duration, 1 if completed else 0, session_id),
    )
    conn.commit()
    row = conn.execute("SELECT * FROM focus_sessions WHERE id=?", (session_id,)).fetchone()
    conn.close()
    return dict(row) if row else {}


# ── AI context ────────────────────────────────────────────────

def get_task_context(user_id: str) -> str:
    tasks     = get_tasks(user_id, status="pending")
    reminders = get_reminders(user_id, status="pending")
    today     = date.today().isoformat()
    blocks    = get_schedule_blocks(user_id, today)
    lines     = []

    if tasks:
        lines.append("── Pending tasks ──")
        for t in tasks[:8]:
            due = f" (due {t['due_date']})" if t['due_date'] else ""
            lines.append(f"• #{t['id']} [{t['priority']}] {t['title']}{due} ~{t['est_minutes']}min energy:{t['energy']}")

    if blocks:
        lines.append(f"\n── Today's schedule ({today}) ──")
        for b in blocks:
            lines.append(f"• {b['start_time']}–{b['end_time']} {b['title']} [{b['block_type']}]")

    if reminders:
        lines.append("\n── Upcoming reminders ──")
        for r in reminders[:5]:
            lines.append(f"• [{r['type']}] {r['title']} @ {r['remind_at']}")

    if not lines:
        return ""

    return "\n\n[PLANNER CONTEXT]\n" + "\n".join(lines) + "\n[END PLANNER]\n"