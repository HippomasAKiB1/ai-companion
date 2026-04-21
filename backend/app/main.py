from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager
from pathlib import Path
import asyncio
import json
from datetime import datetime

from app.core.config import settings
from app.core.db import init_db_schema
from app.core.logger import logger

from app.api.chat import router as chat_router
from app.api.tasks import router as tasks_router
from app.api.docs import router as docs_router
from app.api.focus import router as focus_router
from app.api.sessions import router as sessions_router


from app.core.activity import LAST_INTERACTIONS, update_activity

async def proactive_heartbeat():
    while True:
        await asyncio.sleep(60) # Check every minute
        now = datetime.utcnow()
        for user_id, last_time in list(LAST_INTERACTIONS.items()):
            # If idle for 30 mins, send a check-in
            idle_mins = (now - last_time).total_seconds() / 60
            if 30 <= idle_mins < 31: # Trigger once in that minute window
                await manager.send_personal_message(
                    json.dumps({"type": "proactive", "content": "How are you feeling, friend? You've been quiet for a bit. I'm here if you want to talk."}),
                    user_id
                )

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Setup DB mapping and basic tables
    init_db_schema()
    
    # Warm up ChromaDB/SentenceTransformers in background
    try:
        from app.services.memory import get_embedder, get_chroma
        get_embedder()
        get_chroma()
    except Exception as e:
        logger.error(f"[Lifespan] Warm-up skipped: {e}")
    
    # Start proactive monitoring
    asyncio.create_task(proactive_heartbeat())
    
    yield


app = FastAPI(title="Utopia AI Companion", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount Routers
app.include_router(sessions_router, prefix="/api", tags=["sessions"])
app.include_router(chat_router, prefix="/api", tags=["chat"])
app.include_router(tasks_router, prefix="/api")
app.include_router(focus_router, prefix="/api")
app.include_router(docs_router, prefix="/api/documents")

# WebSocket for Proactive Communication
from fastapi import WebSocket, WebSocketDisconnect
from typing import List, Dict

class ConnectionManager:
    def __init__(self):
        self.active_connections: Dict[str, WebSocket] = {}

    async def connect(self, user_id: str, websocket: WebSocket):
        await websocket.accept()
        self.active_connections[user_id] = websocket

    def disconnect(self, user_id: str):
        if user_id in self.active_connections:
            del self.active_connections[user_id]

    async def send_personal_message(self, message: str, user_id: str):
        if user_id in self.active_connections:
            await self.active_connections[user_id].send_text(message)

manager = ConnectionManager()

@app.websocket("/ws/{user_id}")
async def websocket_endpoint(websocket: WebSocket, user_id: str):
    await manager.connect(user_id, websocket)
    update_activity(user_id)
    try:
        while True:
            await websocket.receive_text()
            update_activity(user_id)
    except WebSocketDisconnect:
        manager.disconnect(user_id)

# Mount Static Frontend
frontend_path = Path(__file__).parent.parent.parent / "frontend"
app.mount("/static", StaticFiles(directory=str(frontend_path / "static")), name="static")

# Mount Exports
from app.core.config import DATA_PATH
exports_path = DATA_PATH / "exports"
exports_path.mkdir(parents=True, exist_ok=True)
app.mount("/exports", StaticFiles(directory=str(exports_path)), name="exports")

@app.get("/")
async def serve_frontend():
    return FileResponse(str(frontend_path / "index.html"))
