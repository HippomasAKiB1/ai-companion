"""
Stage 2 — Long-Term Memory System
Uses ChromaDB for vector storage + sentence-transformers for embeddings.
Automatically extracts and recalls facts across sessions.
"""

import chromadb
from chromadb.config import Settings
from sentence_transformers import SentenceTransformer
from pathlib import Path
from datetime import datetime
import hashlib
import json
import re

# ── Paths ──────────────────────────────────────────────────────────────────
import os
BASE_DIR   = Path(__file__).parent
DATA_DIR   = Path(os.getenv("DATA_DIR", BASE_DIR))
CHROMA_DIR = DATA_DIR / "chroma_db"
CHROMA_DIR.mkdir(parents=True, exist_ok=True)

# ── Model (runs locally, downloads once ~90MB) ─────────────────────────────
# all-MiniLM-L6-v2 is fast, small, and excellent for semantic similarity
EMBED_MODEL_NAME = "all-MiniLM-L6-v2"

_embedder  = None
_chroma    = None
_conv_col  = None   # conversation embeddings
_fact_col  = None   # extracted user facts


def get_embedder() -> SentenceTransformer:
    global _embedder
    if _embedder is None:
        print("[Memory] Loading embedding model...")
        _embedder = SentenceTransformer(EMBED_MODEL_NAME)
        print("[Memory] Embedding model ready.")
    return _embedder


def get_chroma():
    global _chroma, _conv_col, _fact_col
    if _chroma is None:
        _chroma = chromadb.PersistentClient(
            path=str(CHROMA_DIR),
            settings=Settings(anonymized_telemetry=False),
        )
        _conv_col = _chroma.get_or_create_collection(
            name="conversations",
            metadata={"hnsw:space": "cosine"},
        )
        _fact_col = _chroma.get_or_create_collection(
            name="user_facts",
            metadata={"hnsw:space": "cosine"},
        )
        print("[Memory] ChromaDB collections ready.")
    return _chroma, _conv_col, _fact_col


# ── Embedding helper ───────────────────────────────────────────────────────

def embed(text: str) -> list[float]:
    return get_embedder().encode(text, normalize_embeddings=True).tolist()


# ── Store a conversation turn ──────────────────────────────────────────────

def store_conversation_turn(session_id: str, role: str, content: str):
    """Embed and store a single message for later retrieval."""
    _, conv_col, _ = get_chroma()

    doc_id = hashlib.md5(f"{session_id}:{role}:{content}:{datetime.utcnow().isoformat()}".encode()).hexdigest()

    conv_col.upsert(
        ids=[doc_id],
        embeddings=[embed(content)],
        documents=[content],
        metadatas=[{
            "session_id": session_id,
            "role":       role,
            "timestamp":  datetime.utcnow().isoformat(),
        }],
    )


# ── Retrieve relevant memories ─────────────────────────────────────────────

def retrieve_relevant_memories(query: str, session_id: str, n_results: int = 5) -> list[dict]:
    """
    Find past conversation turns semantically similar to the current query.
    Excludes current session to surface cross-session memory.
    """
    _, conv_col, _ = get_chroma()

    count = conv_col.count()
    if count == 0:
        return []

    results = conv_col.query(
        query_embeddings=[embed(query)],
        n_results=min(n_results, count),
    )

    memories = []
    if results and results["documents"]:
        for doc, meta in zip(results["documents"][0], results["metadatas"][0]):
            # Skip current session — those are already in history
            if meta.get("session_id") == session_id:
                continue
            memories.append({
                "content":   doc,
                "timestamp": meta.get("timestamp", ""),
                "session":   meta.get("session_id", ""),
            })
    return memories


# ── Store a user fact ──────────────────────────────────────────────────────

def store_user_fact(key: str, value: str, user_id: str = "default"):
    """Store a structured fact about the user (name, goals, preferences, etc.)"""
    _, _, fact_col = get_chroma()

    fact_text = f"{key}: {value}"
    doc_id    = hashlib.md5(f"{user_id}:{key}".encode()).hexdigest()

    fact_col.upsert(
        ids=[doc_id],
        embeddings=[embed(fact_text)],
        documents=[fact_text],
        metadatas=[{
            "user_id":   user_id,
            "key":       key,
            "value":     value,
            "updated":   datetime.utcnow().isoformat(),
        }],
    )


# ── Retrieve user facts ────────────────────────────────────────────────────

def retrieve_user_facts(query: str, user_id: str = "default", n_results: int = 5) -> list[str]:
    """Find stored facts about the user relevant to the current query."""
    _, _, fact_col = get_chroma()

    count = fact_col.count()
    if count == 0:
        return []

    results = fact_col.query(
        query_embeddings=[embed(query)],
        n_results=min(n_results, count),
        where={"user_id": user_id},
    )

    facts = []
    if results and results["documents"]:
        for doc in results["documents"][0]:
            facts.append(doc)
    return facts


# ── Extract facts from a conversation turn ─────────────────────────────────

FACT_PATTERNS = [
    # Name
    (r"(?:my name is|i(?:'m| am) called|call me)\s+([A-Z][a-z]+)", "user_name"),
    # Goals
    (r"(?:my goal is|i want to|i'm trying to|i aim to)\s+(.{10,80}?)(?:\.|$)", "goal"),
    # Study / exams
    (r"(?:studying|exam|test|assignment|deadline)\s+(?:for\s+)?(.{5,60}?)(?:\s+(?:on|by|next|this|tomorrow|in)\s+.{0,30})?(?:\.|$)", "study_topic"),
    # Occupation
    (r"i(?:'m| am) (?:a |an )?([a-z]+ (?:student|developer|engineer|designer|teacher|doctor|manager|analyst))", "occupation"),
    # Preferences
    (r"i (?:love|enjoy|prefer|like|hate|dislike)\s+(.{5,50}?)(?:\.|$)", "preference"),
    # Location
    (r"(?:i live in|i'm from|i'm based in)\s+([A-Z][a-zA-Z\s,]+?)(?:\.|$)", "location"),
]

def extract_and_store_facts(text: str, role: str, user_id: str = "default"):
    """
    Scan a message for structured facts and store them.
    Only processes user messages.
    """
    if role != "user":
        return

    text_lower = text.lower()
    for pattern, fact_key in FACT_PATTERNS:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            value = match.group(1).strip().rstrip('.')
            if len(value) > 2:
                store_user_fact(fact_key, value, user_id)
                print(f"[Memory] Stored fact → {fact_key}: {value}")


# ── Build memory context string ────────────────────────────────────────────

def build_memory_context(query: str, session_id: str, user_id: str = "default") -> str:
    # Always retrieve facts even if query is short
    if not query.strip():
        query = "general information about user"
    """
    Assemble a memory context block to prepend to the system prompt.
    Combines retrieved facts + relevant past conversation snippets.
    """
    facts    = retrieve_user_facts(query, user_id)
    memories = retrieve_relevant_memories(query, session_id)

    parts = []

    if facts:
        parts.append("── What I know about you ──")
        for f in facts:
            parts.append(f"• {f}")

    if memories:
        parts.append("\n── Relevant things from our past conversations ──")
        for m in memories[:3]:  # top 3 most relevant
            ts = m["timestamp"][:10] if m["timestamp"] else ""
            snippet = m["content"][:200] + ("…" if len(m["content"]) > 200 else "")
            parts.append(f"• [{ts}] {snippet}")

    if not parts:
        return ""

    return (
        "\n\n[MEMORY CONTEXT — use naturally, don't recite verbatim]\n"
        + "\n".join(parts)
        + "\n[END MEMORY CONTEXT]\n"
    )