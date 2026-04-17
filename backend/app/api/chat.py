from fastapi import APIRouter, HTTPException
from datetime import datetime
from app.models.schemas import ChatRequest, ChatResponse, ClearRequest
from app.core.db import get_db_connection, execute_db_write, fetch_db_query
from app.services.memory import build_memory_context, extract_and_store_facts, store_conversation_turn
from app.services.task_db import get_task_context
from app.services.knowledge import build_doc_context
from app.services.search import do_web_search
from app.services.llm import get_ai_reply
from app.core.config import settings

router = APIRouter()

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


async def load_history(session_id: str, limit: int = 20) -> list[dict]:
    query = "SELECT role, content FROM conversations WHERE session_id=? ORDER BY id DESC LIMIT ?"
    rows = await fetch_db_query(query, (session_id, limit))
    return [{"role": r["role"], "content": r["content"]} for r in reversed(rows)]


async def save_message(session_id: str, role: str, content: str):
    query = "INSERT INTO conversations (session_id,role,content,timestamp) VALUES (?,?,?,?)"
    params = (session_id, role, content, datetime.utcnow().isoformat())
    await execute_db_write(query, params)


@router.post("/chat", response_model=ChatResponse)
async def chat(req: ChatRequest):
    memory_ctx = ""
    task_ctx = ""
    doc_ctx = ""
    web_ctx = ""

    try:
        memory_ctx = await build_memory_context(req.message, req.session_id, req.user_id)
    except Exception as e:
        pass

    try:
        task_ctx = await get_task_context(req.user_id)
    except Exception as e:
        pass

    try:
        doc_ctx = await build_doc_context(req.message, req.user_id)
    except Exception as e:
        pass

    web_triggers = ["search", "look up", "find", "what is", "who is", "latest", "news",
                    "current", "today", "how to", "price of", "when did", "where is"]
    needs_web = any(t in req.message.lower() for t in web_triggers)
    if needs_web and settings.openrouter_api_key:
        web_ctx = await do_web_search(req.message)

    system_prompt = memory_ctx + doc_ctx + web_ctx + task_ctx + BASE_SYSTEM_PROMPT

    history = await load_history(req.session_id)
    
    reply = await get_ai_reply(system_prompt, history, req.message)
    
    # Save messages
    await save_message(req.session_id, "user", req.message)
    await save_message(req.session_id, "assistant", reply)

    # Store memory
    await extract_and_store_facts(req.message, "user", req.user_id)
    await store_conversation_turn(req.session_id, "user", req.message)
    await store_conversation_turn(req.session_id, "assistant", reply)

    return ChatResponse(reply=reply, session_id=req.session_id, timestamp=datetime.utcnow().isoformat())


@router.get("/history/{session_id}")
async def get_history(session_id: str): 
    return {"messages": await load_history(session_id, 100)}


@router.post("/clear")
async def clear_history(req: ClearRequest):
    await execute_db_write("DELETE FROM conversations WHERE session_id=?", (req.session_id,))
    return {"status": "cleared"}


@router.get("/memory/{user_id}")
async def get_memory(user_id: str):
    from app.services.memory import retrieve_user_facts
    try:
        return {"facts": await retrieve_user_facts("", user_id, n_results=20)}
    except Exception as e:
        return {"error": str(e)}

@router.get("/health")
async def health(): 
    return {"status": "ok", "stage": "production", "model": settings.openrouter_model}
