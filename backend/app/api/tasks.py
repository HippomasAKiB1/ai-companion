from fastapi import APIRouter, HTTPException
from typing import Optional
from datetime import date
from pydantic import BaseModel

from app.models.schemas import TaskCreate, TaskUpdate, ReminderCreate, ScheduleBlockCreate
from app.services.task_db import (
    create_task, get_tasks, update_task, delete_task, complete_task,
    create_reminder, get_reminders, get_due_reminders, dismiss_reminder, delete_reminder,
    create_schedule_block, get_schedule_blocks, clear_schedule
)
from app.services.llm import get_ai_json_schedule

router = APIRouter()

# ── Tasks ─────────────────────────────────────────────────────
@router.post("/tasks")
async def api_create_task(task: TaskCreate):
    return await create_task(task)

@router.get("/user-tasks/{user_id}")
async def api_get_tasks(user_id: str, status: Optional[str] = None):
    return {"tasks": await get_tasks(user_id, status)}

@router.patch("/tasks/{task_id}")
async def api_update_task(task_id: int, update: TaskUpdate):
    result = await update_task(task_id, update)
    if not result: 
        raise HTTPException(status_code=404, detail="Task not found")
    return result

@router.post("/tasks/{task_id}/complete")
async def api_complete_task(task_id: int):
    result = await complete_task(task_id)
    if not result: 
        raise HTTPException(status_code=404, detail="Task not found")
    return result

@router.delete("/tasks/{task_id}")
async def api_delete_task(task_id: int): 
    await delete_task(task_id)
    return {"deleted": task_id}


# ── Reminders ─────────────────────────────────────────────────
@router.post("/reminders")
async def api_create_reminder(reminder: ReminderCreate): 
    return await create_reminder(reminder)

@router.get("/user-reminders/{user_id}")
async def api_get_reminders(user_id: str): 
    return {"reminders": await get_reminders(user_id)}

@router.get("/user-reminders/{user_id}/due")
async def api_due_reminders(user_id: str): 
    return {"reminders": await get_due_reminders(user_id)}

@router.post("/reminders/{reminder_id}/dismiss")
async def api_dismiss_reminder(reminder_id: int): 
    await dismiss_reminder(reminder_id)
    return {"dismissed": reminder_id}

@router.delete("/reminders/{reminder_id}")
async def api_delete_reminder(reminder_id: int): 
    await delete_reminder(reminder_id)
    return {"deleted": reminder_id}


# ── Schedule ──────────────────────────────────────────────────
@router.post("/schedule")
async def api_create_block(block: ScheduleBlockCreate): 
    return await create_schedule_block(block)

@router.get("/user-schedule/{user_id}/{target_date}")
async def api_get_schedule(user_id: str, target_date: str): 
    return {"blocks": await get_schedule_blocks(user_id, target_date)}

@router.delete("/user-schedule/{user_id}/{target_date}")
async def api_clear_schedule(user_id: str, target_date: str): 
    await clear_schedule(user_id, target_date)
    return {"cleared": target_date}

@router.post("/schedule/bulk")
async def api_bulk_schedule(payload: dict):
    user_id  = payload.get("user_id", "default")
    date_str = payload.get("date", date.today().isoformat())
    blocks   = payload.get("blocks", [])
    
    await clear_schedule(user_id, date_str)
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
        created.append(await create_schedule_block(block))
    return {"blocks": created}


@router.post("/build-day")
async def api_build_day(payload: dict):
    from datetime import datetime, timedelta
    
    user_id  = payload.get("user_id", "default")
    date_str = date.today().isoformat()
    now_str  = datetime.now().strftime("%H:%M")

    tasks = await get_tasks(user_id, status="pending")
    if not tasks:
        return {"blocks": [], "message": "No pending tasks to schedule."}

    task_lines = "\\n".join([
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
5. Types must be one of: work, study, meeting, break"""

    blocks = await get_ai_json_schedule(ai_prompt)

    # Fallback: rule-based scheduler if AI returned empty or failed parsing
    if not blocks:
        priority_order = {"high": 0, "medium": 1, "low": 2}
        energy_order   = {"morning": 0, "any": 1, "afternoon": 2, "evening": 3}
        tasks_sorted   = sorted(tasks, key=lambda t: (
            priority_order.get(t["priority"], 1),
            energy_order.get(t.get("energy", "any"), 1),
        ))
        current      = datetime.strptime(now_str, "%H:%M")
        blocks       = []
        work_minutes = 0

        for task in tasks_sorted:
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
    await clear_schedule(user_id, date_str)
    created = []
    for b in blocks:
        created.append(await create_schedule_block(ScheduleBlockCreate(
            title=b.get("title", ""),
            start_time=b.get("time", "09:00"),
            end_time=b.get("end", "10:00"),
            block_type=b.get("type", "work"),
            date=date_str,
            user_id=user_id,
        )))

    return {"blocks": created, "message": f"Scheduled {len(created)} blocks."}
