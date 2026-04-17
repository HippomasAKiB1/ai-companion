from fastapi import APIRouter
from app.models.schemas import FocusSessionCreate
from app.services.task_db import start_focus, end_focus

router = APIRouter()

@router.post("/focus/start")
async def api_start_focus(session: FocusSessionCreate): 
    return await start_focus(session)

@router.post("/focus/{session_id}/end")
async def api_end_focus(session_id: int, completed: bool = True): 
    return await end_focus(session_id, completed)
