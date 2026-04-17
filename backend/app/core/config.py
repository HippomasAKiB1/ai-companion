from pydantic_settings import BaseSettings
from pathlib import Path
import os

class Settings(BaseSettings):
    openrouter_api_key: str = ""
    openrouter_model: str = "openrouter/free"
    openrouter_url: str = "https://openrouter.ai/api/v1/chat/completions"
    data_dir: str = os.getenv("DATA_DIR", str(Path(__file__).parent.parent.parent)) 
    sqlite_db_name: str = "companion.db"
    cors_origins: list[str] = ["http://localhost:8000", "http://127.0.0.1:8000", "https://utopia.local"]

    class Config:
        env_file = ".env"

settings = Settings()

DATA_PATH = Path(settings.data_dir)
DATA_PATH.mkdir(parents=True, exist_ok=True)
UPLOADS_DIR = DATA_PATH / "uploads"
UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
CHROMA_DIR = DATA_PATH / "chroma_db"
CHROMA_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = DATA_PATH / settings.sqlite_db_name
