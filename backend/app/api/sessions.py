from fastapi import APIRouter, HTTPException
from datetime import datetime
from pydantic import BaseModel
from typing import List, Optional
from app.core.db import execute_db_write, fetch_db_query, fetch_db_query_one
import uuid

router = APIRouter()

class SessionBase(BaseModel):
    user_id: str

class SessionCreate(SessionBase):
    pass

class SessionUpdate(BaseModel):
    title: str

class SessionInfo(BaseModel):
    session_id: str
    user_id: str
    title: str
    created_at: str
    updated_at: str

@router.get("/sessions/{user_id}", response_model=List[SessionInfo])
async def list_sessions(user_id: str):
    query = "SELECT * FROM chat_sessions WHERE user_id = ? ORDER BY updated_at DESC"
    return await fetch_db_query(query, (user_id,))

@router.post("/sessions", response_model=SessionInfo)
async def create_session(req: SessionCreate):
    session_id = str(uuid.uuid4())
    now = datetime.utcnow().isoformat()
    title = "New Chat"
    
    query = """INSERT INTO chat_sessions (session_id, user_id, title, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?)"""
    await execute_db_write(query, (session_id, req.user_id, title, now, now))
    
    return SessionInfo(
        session_id=session_id,
        user_id=req.user_id,
        title=title,
        created_at=now,
        updated_at=now
    )

@router.patch("/sessions/{session_id}", response_model=SessionInfo)
async def update_session(session_id: str, req: SessionUpdate):
    now = datetime.utcnow().isoformat()
    query = "UPDATE chat_sessions SET title = ?, updated_at = ? WHERE session_id = ?"
    await execute_db_write(query, (req.title, now, session_id))
    
    session = await fetch_db_query_one("SELECT * FROM chat_sessions WHERE session_id = ?", (session_id,))
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    return SessionInfo(**session)

@router.delete("/sessions/{session_id}")
async def delete_session(session_id: str):
    # Delete associated messages first
    await execute_db_write("DELETE FROM conversations WHERE session_id = ?", (session_id,))
    # Delete the session
    await execute_db_write("DELETE FROM chat_sessions WHERE session_id = ?", (session_id,))
    return {"status": "deleted"}
