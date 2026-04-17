from datetime import datetime, date, timedelta
from typing import Optional, List, Dict, Any
from app.core.db import execute_db_write, fetch_db_query, fetch_db_query_one
from app.models.schemas import TaskCreate, TaskUpdate, ReminderCreate, ScheduleBlockCreate, FocusSessionCreate

# ── Task CRUD ─────────────────────────────────────────────────

async def create_task(task: TaskCreate) -> Dict[str, Any]:
    now = datetime.utcnow().isoformat()
    query = """INSERT INTO tasks (user_id,title,description,priority,status,energy,due_date,est_minutes,created_at,updated_at)
               VALUES (?,?,?,?,?,?,?,?,?,?)"""
    params = (task.user_id, task.title, task.description, task.priority,
              "pending", task.energy, task.due_date, task.est_minutes, now, now)
    last_id = await execute_db_write(query, params)
    return await fetch_db_query_one("SELECT * FROM tasks WHERE id=?", (last_id,))

async def get_tasks(user_id: str, status: Optional[str] = None) -> List[Dict[str, Any]]:
    if status:
        query = "SELECT * FROM tasks WHERE user_id=? AND status=? ORDER BY priority DESC, due_date ASC"
        return await fetch_db_query(query, (user_id, status))
    else:
        query = "SELECT * FROM tasks WHERE user_id=? ORDER BY status ASC, priority DESC, due_date ASC"
        return await fetch_db_query(query, (user_id,))

async def update_task(task_id: int, update: TaskUpdate) -> Optional[Dict[str, Any]]:
    fields = {k: v for k, v in update.model_dump().items() if v is not None}
    if not fields:
        return None
    fields["updated_at"] = datetime.utcnow().isoformat()
    set_clause = ", ".join(f"{k}=?" for k in fields)
    query = f"UPDATE tasks SET {set_clause} WHERE id=?"
    params = tuple(fields.values()) + (task_id,)
    await execute_db_write(query, params)
    return await fetch_db_query_one("SELECT * FROM tasks WHERE id=?", (task_id,))

async def delete_task(task_id: int):
    await execute_db_write("DELETE FROM tasks WHERE id=?", (task_id,))

async def complete_task(task_id: int):
    return await update_task(task_id, TaskUpdate(status="completed"))

# ── Reminder CRUD ─────────────────────────────────────────────

async def create_reminder(reminder: ReminderCreate) -> Dict[str, Any]:
    now = datetime.utcnow().isoformat()
    query = "INSERT INTO reminders (user_id,title,remind_at,type,status,created_at) VALUES (?,?,?,?,?,?)"
    params = (reminder.user_id, reminder.title, reminder.remind_at, reminder.type, "pending", now)
    last_id = await execute_db_write(query, params)
    return await fetch_db_query_one("SELECT * FROM reminders WHERE id=?", (last_id,))

async def get_reminders(user_id: str, status: Optional[str] = None) -> List[Dict[str, Any]]:
    if status:
        query = "SELECT * FROM reminders WHERE user_id=? AND status=? ORDER BY remind_at ASC"
        return await fetch_db_query(query, (user_id, status))
    else:
        query = "SELECT * FROM reminders WHERE user_id=? ORDER BY remind_at ASC"
        return await fetch_db_query(query, (user_id,))

async def dismiss_reminder(reminder_id: int):
    await execute_db_write("UPDATE reminders SET status='dismissed' WHERE id=?", (reminder_id,))

async def delete_reminder(reminder_id: int):
    await execute_db_write("DELETE FROM reminders WHERE id=?", (reminder_id,))

async def get_due_reminders(user_id: str) -> List[Dict[str, Any]]:
    now = datetime.utcnow()
    two_min_ago = (now - timedelta(minutes=2)).isoformat()
    query = """SELECT * FROM reminders
               WHERE user_id=? AND status='pending'
               AND remind_at <= ? AND remind_at >= ?
               ORDER BY remind_at ASC"""
    return await fetch_db_query(query, (user_id, now.isoformat(), two_min_ago))

# ── Schedule blocks ───────────────────────────────────────────

async def create_schedule_block(block: ScheduleBlockCreate) -> Dict[str, Any]:
    now = datetime.utcnow().isoformat()
    query = """INSERT INTO schedule_blocks (user_id,task_id,title,start_time,end_time,block_type,date,created_at)
               VALUES (?,?,?,?,?,?,?,?)"""
    params = (block.user_id, block.task_id, block.title, block.start_time,
              block.end_time, block.block_type, block.date, now)
    last_id = await execute_db_write(query, params)
    return await fetch_db_query_one("SELECT * FROM schedule_blocks WHERE id=?", (last_id,))

async def get_schedule_blocks(user_id: str, day: str) -> List[Dict[str, Any]]:
    query = "SELECT * FROM schedule_blocks WHERE user_id=? AND date=? ORDER BY start_time ASC"
    return await fetch_db_query(query, (user_id, day))

async def clear_schedule(user_id: str, day: str):
    await execute_db_write("DELETE FROM schedule_blocks WHERE user_id=? AND date=?", (user_id, day))

# ── Focus sessions ────────────────────────────────────────────

async def start_focus(session: FocusSessionCreate) -> Dict[str, Any]:
    now = datetime.utcnow().isoformat()
    query = "INSERT INTO focus_sessions (user_id,task_id,task_title,started_at) VALUES (?,?,?,?)"
    params = (session.user_id, session.task_id, session.task_title, now)
    last_id = await execute_db_write(query, params)
    return await fetch_db_query_one("SELECT * FROM focus_sessions WHERE id=?", (last_id,))

async def end_focus(session_id: int, completed: bool = True) -> Dict[str, Any]:
    now = datetime.utcnow()
    session = await fetch_db_query_one("SELECT * FROM focus_sessions WHERE id=?", (session_id,))
    duration = 0
    if session:
        # Convert to UTC string before parsing to avoid timezone-naive issues on different platforms if stored weirdly.
        started = datetime.fromisoformat(session["started_at"])
        duration = int((now - started).total_seconds() / 60)
    
    query = "UPDATE focus_sessions SET ended_at=?, duration_min=?, completed=? WHERE id=?"
    params = (now.isoformat(), duration, 1 if completed else 0, session_id)
    await execute_db_write(query, params)
    return await fetch_db_query_one("SELECT * FROM focus_sessions WHERE id=?", (session_id,))

# ── AI context ────────────────────────────────────────────────

async def get_task_context(user_id: str) -> str:
    tasks = await get_tasks(user_id, status="pending")
    reminders = await get_reminders(user_id, status="pending")
    today = date.today().isoformat()
    blocks = await get_schedule_blocks(user_id, today)
    lines = []

    if tasks:
        lines.append("── Pending tasks ──")
        for t in tasks[:8]:
            due = f" (due {t['due_date']})" if t['due_date'] else ""
            lines.append(f"• #{t['id']} [{t['priority']}] {t['title']}{due} ~{t['est_minutes']}min energy:{t['energy']}")

    if blocks:
        lines.append(f"\\n── Today's schedule ({today}) ──")
        for b in blocks:
            lines.append(f"• {b['start_time']}–{b['end_time']} {b['title']} [{b['block_type']}]")

    if reminders:
        lines.append("\\n── Upcoming reminders ──")
        for r in reminders[:5]:
            lines.append(f"• [{r['type']}] {r['title']} @ {r['remind_at']}")

    if not lines:
        return ""

    return "\\n\\n[PLANNER CONTEXT]\\n" + "\\n".join(lines) + "\\n[END PLANNER]\\n"
