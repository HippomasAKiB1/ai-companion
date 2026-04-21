import sqlite3
import asyncio
from typing import List, Dict, Any, Optional
from app.core.config import DB_PATH
from app.core.logger import logger

def get_db_connection():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn

def init_db_schema():
    logger.info("Initializing database schema...")
    conn = get_db_connection()
    c = conn.cursor()
    c.execute("PRAGMA journal_mode=WAL")
    
    c.execute("""CREATE TABLE IF NOT EXISTS conversations (
        id INTEGER PRIMARY KEY AUTOINCREMENT, session_id TEXT NOT NULL,
        role TEXT NOT NULL, content TEXT NOT NULL, timestamp TEXT NOT NULL)""")
    c.execute("CREATE INDEX IF NOT EXISTS idx_conversations_session ON conversations(session_id)")

    c.execute("""CREATE TABLE IF NOT EXISTS chat_sessions (
        session_id TEXT PRIMARY KEY,
        user_id TEXT NOT NULL,
        title TEXT NOT NULL,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    )""")
    c.execute("""CREATE TABLE IF NOT EXISTS user_facts (
        id INTEGER PRIMARY KEY AUTOINCREMENT, key TEXT UNIQUE NOT NULL,
        value TEXT NOT NULL, updated TEXT NOT NULL)""")
        
    c.execute("""
        CREATE TABLE IF NOT EXISTS tasks (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id     TEXT NOT NULL DEFAULT 'default',
            title       TEXT NOT NULL,
            description TEXT,
            priority    TEXT NOT NULL DEFAULT 'medium',
            status      TEXT NOT NULL DEFAULT 'pending',
            energy      TEXT DEFAULT 'any',
            due_date    TEXT,
            est_minutes INTEGER DEFAULT 30,
            created_at  TEXT NOT NULL,
            updated_at  TEXT NOT NULL
        )
    """)

    c.execute("""
        CREATE TABLE IF NOT EXISTS reminders (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id     TEXT NOT NULL DEFAULT 'default',
            title       TEXT NOT NULL,
            remind_at   TEXT NOT NULL,
            type        TEXT NOT NULL DEFAULT 'soft',
            status      TEXT NOT NULL DEFAULT 'pending',
            created_at  TEXT NOT NULL
        )
    """)

    c.execute("""
        CREATE TABLE IF NOT EXISTS schedule_blocks (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id     TEXT NOT NULL DEFAULT 'default',
            task_id     INTEGER,
            title       TEXT NOT NULL,
            start_time  TEXT NOT NULL,
            end_time    TEXT NOT NULL,
            block_type  TEXT DEFAULT 'work',
            date        TEXT NOT NULL,
            created_at  TEXT NOT NULL
        )
    """)

    c.execute("""
        CREATE TABLE IF NOT EXISTS focus_sessions (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id     TEXT NOT NULL DEFAULT 'default',
            task_id     INTEGER,
            task_title  TEXT,
            started_at  TEXT NOT NULL,
            ended_at    TEXT,
            duration_min INTEGER,
            completed   INTEGER DEFAULT 0
        )
    """)
    conn.commit()
    conn.close()
    logger.info("Database schema initialized.")

async def execute_db_write(query: str, params: tuple = ()) -> int:
    def _execute():
        conn = get_db_connection()
        try:
            cur = conn.execute(query, params)
            conn.commit()
            return cur.lastrowid
        except Exception as e:
            logger.error(f"DB Write Error: {e}")
            raise e
        finally:
            conn.close()
    return await asyncio.to_thread(_execute)

async def fetch_db_query(query: str, params: tuple = ()) -> List[Dict[str, Any]]:
    def _fetch():
        conn = get_db_connection()
        try:
            return [dict(row) for row in conn.execute(query, params).fetchall()]
        except Exception as e:
            logger.error(f"DB Fetch Error: {e}")
            raise e
        finally:
            conn.close()
    return await asyncio.to_thread(_fetch)
    
async def fetch_db_query_one(query: str, params: tuple = ()) -> Optional[Dict[str, Any]]:
    def _fetch_one():
        conn = get_db_connection()
        try:
            row = conn.execute(query, params).fetchone()
            return dict(row) if row else None
        except Exception as e:
            logger.error(f"DB Fetch One Error: {e}")
            raise e
        finally:
            conn.close()
    return await asyncio.to_thread(_fetch_one)
