from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager
from pathlib import Path

from app.core.config import settings
from app.core.db import init_db_schema
from app.core.logger import logger

from app.api.chat import router as chat_router
from app.api.tasks import router as tasks_router
from app.api.docs import router as docs_router
from app.api.focus import router as focus_router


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
        
    yield


app = FastAPI(title="Utopia AI Companion", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount Routers
app.include_router(chat_router, prefix="/api")
app.include_router(tasks_router, prefix="/api")
app.include_router(focus_router, prefix="/api")
app.include_router(docs_router, prefix="/api/documents")

# Mount Static Frontend
frontend_path = Path(__file__).parent.parent.parent / "frontend"
app.mount("/static", StaticFiles(directory=str(frontend_path / "static")), name="static")

@app.get("/")
async def serve_frontend():
    return FileResponse(str(frontend_path / "index.html"))
