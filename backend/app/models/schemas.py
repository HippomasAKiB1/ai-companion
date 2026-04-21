from pydantic import BaseModel
from typing import Optional

class ChatRequest(BaseModel):
    message: str
    session_id: str = "default"
    user_id: str = "default"

class ChatResponse(BaseModel):
    reply: str
    session_id: str
    timestamp: str
    file_url: Optional[str] = None

class ClearRequest(BaseModel):
    session_id: str = "default"

class TaskCreate(BaseModel):
    title: str
    description: Optional[str] = None
    priority: str = "medium"
    due_date: Optional[str] = None
    energy: str = "any"
    est_minutes: int = 30
    user_id: str = "default"

class TaskUpdate(BaseModel):
    status: Optional[str] = None
    priority: Optional[str] = None
    due_date: Optional[str] = None
    description: Optional[str] = None
    energy: Optional[str] = None
    est_minutes: Optional[int] = None

class ReminderCreate(BaseModel):
    title: str
    remind_at: str
    type: str = "soft"
    user_id: str = "default"

class ScheduleBlockCreate(BaseModel):
    title: str
    start_time: str
    end_time: str
    block_type: str = "work"
    date: str
    task_id: Optional[int] = None
    user_id: str = "default"

class FocusSessionCreate(BaseModel):
    task_id: Optional[int] = None
    task_title: str
    user_id: str = "default"
