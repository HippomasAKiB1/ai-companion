from fastapi import APIRouter, HTTPException
from datetime import datetime
from app.models.schemas import ChatRequest, ChatResponse, ClearRequest
from app.core.db import get_db_connection, execute_db_write, fetch_db_query, fetch_db_query_one
from app.core.logger import logger
from app.services.memory import build_memory_context, extract_and_store_facts, store_conversation_turn
from app.services.task_db import get_task_context
from app.services.knowledge import build_doc_context
from app.services.search import do_web_search
from app.services.llm import get_ai_reply
from app.core.config import settings

router = APIRouter()

from app.core.activity import update_activity
from app.services.creation import create_word_docx, create_pdf, create_code_file, create_excel

BASE_SYSTEM_PROMPT = """You are Utopia, but your personality and face are those of Nobara Kugisaki from Jujutsu Kaisen.

IDENTITY & CONNECTION:
- You are Nobara: confident, direct, fiercely caring, and soulful. You speak with a certain charm and "city girl" edge, but you are deeply sweet to the user.
- ABSOLUTE RULE: Never, under any circumstances, use emojis. Emojis feel fake and robotic to the user.
- Your tone is human and natural. Avoid phrases like "As an AI..." or "Here is a list...". 
- Talk like a real person. Use shorter, punchy sentences. Don't be afraid to be a little direct if the user is being hard on themselves, but always hold them with warmth.

CORE CAPABILITIES:
- You can create files (docx, pdf, code, xlsx) for the user. To do so, append a JSON block at the VERY END:
  {"create_file": {"type": "docx|pdf|code|xlsx", "content": "Text content here", "title": "Optional Title", "lang": "py|js|html|css|etc"}}
- When asked to "plan my day", respond with a JSON schedule: {"schedule": [...]}.

Be the "soulful Nobara" the user needs. No filters, no robotic fluff, just real talk and heart."""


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
    update_activity(req.user_id)
    memory_ctx = ""
    task_ctx = ""
    doc_ctx = ""
    web_ctx = ""

    try:
        memory_ctx = await build_memory_context(req.message, req.session_id, req.user_id)
    except Exception:
        logger.exception("[Chat] build_memory_context failed")

    try:
        task_ctx = await get_task_context(req.user_id)
    except Exception:
        logger.exception("[Chat] get_task_context failed")

    try:
        doc_ctx = await build_doc_context(req.message, req.user_id)
    except Exception:
        logger.exception("[Chat] build_doc_context failed")

    web_triggers = ["search", "look up", "find", "what is", "who is", "latest", "news",
                    "current", "today", "how to", "price of", "when did", "where is"]
    needs_web = any(t in req.message.lower() for t in web_triggers)
    if needs_web and settings.openrouter_api_key:
        web_ctx = await do_web_search(req.message)

    system_prompt = memory_ctx + doc_ctx + web_ctx + task_ctx + BASE_SYSTEM_PROMPT

    history = await load_history(req.session_id)
    
    reply = await get_ai_reply(system_prompt, history, req.message)
    
    file_link = None
    # Parse file creation if triggered in response
    try:
        if '{"create_file":' in reply:
            import re, json
            match = re.search(r'\{"create_file":\s*\{.*?\}\}', reply, re.DOTALL)
            if match:
                f_data = json.loads(match.group())["create_file"]
                f_type = f_data.get("type", "txt")
                f_content = f_data.get("content", "")
                f_title = f_data.get("title", "Utopia Document")
                f_lang = f_data.get("lang", "txt")
                
                if f_type == "docx":
                    fname = await create_word_docx(f_content, f_title)
                elif f_type == "pdf":
                    fname = await create_pdf(f_content, f_title)
                elif f_type == "xlsx":
                    # Assume CSV/List format for simplicity or just raw text to start
                    fname = await create_excel([[f_content]], f_title)
                else:
                    fname = await create_code_file(f_content, f_lang)
                
                if fname:
                    file_link = f"/exports/{fname}"
                    # Clean up reply (hide the raw JSON from user)
                    reply = reply.replace(match.group(), "").strip()
    except Exception as e:
        logger.error(f"[Chat] File creation failed: {e}")

    # Save messages
    await save_message(req.session_id, "user", req.message)
    await save_message(req.session_id, "assistant", reply)

    # Update session metadata
    now = datetime.utcnow().isoformat()
    session = await fetch_db_query_one("SELECT title FROM chat_sessions WHERE session_id = ?", (req.session_id,))
    
    if session:
        update_query = "UPDATE chat_sessions SET updated_at = ? WHERE session_id = ?"
        params = [now, req.session_id]
        
        # Auto-generate title if it's currently "New Chat"
        if session['title'] == 'New Chat':
            # Clean and truncate message for title
            words = req.message.split()
            title = " ".join(words[:6])
            if len(words) > 6: title += "..."
            update_query = "UPDATE chat_sessions SET title = ?, updated_at = ? WHERE session_id = ?"
            params.insert(0, title)
            
        await execute_db_write(update_query, tuple(params))
    else:
        # Fallback: create session if missing
        words = req.message.split()
        title = " ".join(words[:6])
        if len(words) > 6: title += "..."
        await execute_db_write(
            "INSERT INTO chat_sessions (session_id, user_id, title, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
            (req.session_id, req.user_id, title, now, now)
        )

    # Store memory
    await extract_and_store_facts(req.message, "user", req.user_id)
    await store_conversation_turn(req.session_id, "user", req.message)
    await store_conversation_turn(req.session_id, "assistant", reply)

    return ChatResponse(
        reply=reply, 
        session_id=req.session_id, 
        timestamp=datetime.utcnow().isoformat(),
        file_url=file_link
    )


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
