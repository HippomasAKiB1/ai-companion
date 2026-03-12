"""
Stage 3 — Tasks & Reminders Module
Handles CRUD for tasks, reminders, and daily planning.
"""

import sqlite3
import os
from datetime import datetime, date
from pathlib import Path
from typing import Optional
from pydantic import BaseModel

DATA_DIR = Path(os.getenv("DATA_DIR", Path(__file__).parent))
DB_PATH  = DATA_DIR / "companion.db"


def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


# ── Schema init (called from main.py lifespan) ────────────────────────────

def init_tasks_db():
    conn = get_conn()
    c = conn.cursor()

    c.execute("""
        CREATE TABLE IF NOT EXISTS tasks (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id     TEXT    NOT NULL DEFAULT 'default',
            title       TEXT    NOT NULL,
            description TEXT,
            priority    TEXT    NOT NULL DEFAULT 'medium',
            status      TEXT    NOT NULL DEFAULT 'pending',
            due_date    TEXT,
            created_at  TEXT    NOT NULL,
            updated_at  TEXT    NOT NULL
        )
    """)

    c.execute("""
        CREATE TABLE IF NOT EXISTS reminders (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id     TEXT    NOT NULL DEFAULT 'default',
            title       TEXT    NOT NULL,
            remind_at   TEXT    NOT NULL,
            status      TEXT    NOT NULL DEFAULT 'pending',
            created_at  TEXT    NOT NULL
        )
    """)

    conn.commit()
    conn.close()


# ── Pydantic models ───────────────────────────────────────────────────────

class TaskCreate(BaseModel):
    title:       str
    description: Optional[str] = None
    priority:    str = "medium"   # low / medium / high
    due_date:    Optional[str] = None
    user_id:     str = "default"

class TaskUpdate(BaseModel):
    status:      Optional[str] = None
    priority:    Optional[str] = None
    due_date:    Optional[str] = None
    description: Optional[str] = None

class ReminderCreate(BaseModel):
    title:     str
    remind_at: str   # ISO datetime string  e.g. "2025-01-15T20:00:00"
    user_id:   str = "default"


# ── Task CRUD ─────────────────────────────────────────────────────────────

def create_task(task: TaskCreate) -> dict:
    conn = get_conn()
    now  = datetime.utcnow().isoformat()
    cur  = conn.execute(
        """INSERT INTO tasks (user_id, title, description, priority, status, due_date, created_at, updated_at)
           VALUES (?,?,?,?,?,?,?,?)""",
        (task.user_id, task.title, task.description, task.priority, "pending", task.due_date, now, now),
    )
    conn.commit()
    row = conn.execute("SELECT * FROM tasks WHERE id = ?", (cur.lastrowid,)).fetchone()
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
    conn.execute(
        f"UPDATE tasks SET {set_clause} WHERE id=?",
        (*fields.values(), task_id),
    )
    conn.commit()
    row = conn.execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone()
    conn.close()
    return dict(row) if row else None


def delete_task(task_id: int) -> bool:
    conn = get_conn()
    conn.execute("DELETE FROM tasks WHERE id=?", (task_id,))
    conn.commit()
    conn.close()
    return True


def complete_task(task_id: int) -> Optional[dict]:
    return update_task(task_id, TaskUpdate(status="completed"))


# ── Reminder CRUD ─────────────────────────────────────────────────────────

def create_reminder(reminder: ReminderCreate) -> dict:
    conn = get_conn()
    now  = datetime.utcnow().isoformat()
    cur  = conn.execute(
        "INSERT INTO reminders (user_id, title, remind_at, status, created_at) VALUES (?,?,?,?,?)",
        (reminder.user_id, reminder.title, reminder.remind_at, "pending", now),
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


def delete_reminder(reminder_id: int) -> bool:
    conn = get_conn()
    conn.execute("DELETE FROM reminders WHERE id=?", (reminder_id,))
    conn.commit()
    conn.close()
    return True


# ── Summary for AI context ────────────────────────────────────────────────

def get_task_context(user_id: str) -> str:
    """Build a compact task/reminder summary to inject into the system prompt."""
    tasks     = get_tasks(user_id, status="pending")
    reminders = get_reminders(user_id, status="pending")

    lines = []

    if tasks:
        lines.append("── Pending tasks ──")
        for t in tasks[:8]:  # top 8
            due  = f" (due {t['due_date']})" if t['due_date'] else ""
            pri  = f"[{t['priority']}]"
            lines.append(f"• #{t['id']} {pri} {t['title']}{due}")

    if reminders:
        lines.append("── Upcoming reminders ──")
        for r in reminders[:5]:
            lines.append(f"• #{r['id']} {r['title']} @ {r['remind_at']}")

    if not lines:
        return ""

    return (
        "\n\n[TASKS & REMINDERS]\n"
        + "\n".join(lines)
        + "\n[END TASKS]\n"
    )
