import chromadb
from chromadb.config import Settings
from sentence_transformers import SentenceTransformer
from app.core.config import CHROMA_DIR
from app.core.logger import logger
from datetime import datetime
import hashlib
import json
import re
import asyncio

EMBED_MODEL_NAME = "all-MiniLM-L6-v2"

_embedder = None
_chroma = None
_conv_col = None
_fact_col = None

def get_embedder() -> SentenceTransformer:
    global _embedder
    if _embedder is None:
        logger.info("[Memory] Loading embedding model...")
        _embedder = SentenceTransformer(EMBED_MODEL_NAME)
        logger.info("[Memory] Embedding model ready.")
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
        logger.info("[Memory] ChromaDB collections ready.")
    return _chroma, _conv_col, _fact_col

# Ensure sync embedder runs in threadpool
async def embed(text: str) -> list[float]:
    def _encode():
        return get_embedder().encode(text, normalize_embeddings=True).tolist()
    return await asyncio.to_thread(_encode)

async def store_conversation_turn(session_id: str, role: str, content: str):
    _, conv_col, _ = get_chroma()
    doc_id = hashlib.md5(f"{session_id}:{role}:{content}:{datetime.utcnow().isoformat()}".encode()).hexdigest()
    embedded_content = await embed(content)
    
    def _upsert():
        conv_col.upsert(
            ids=[doc_id],
            embeddings=[embedded_content],
            documents=[content],
            metadatas=[{
                "session_id": session_id,
                "role":       role,
                "timestamp":  datetime.utcnow().isoformat(),
            }],
        )
    await asyncio.to_thread(_upsert)

async def retrieve_relevant_memories(query: str, session_id: str, n_results: int = 5) -> list[dict]:
    _, conv_col, _ = get_chroma()
    def _query(embedded_q):
        count = conv_col.count()
        if count == 0:
            return []
        return conv_col.query(
            query_embeddings=[embedded_q],
            n_results=min(n_results, count),
        )
    
    embedded_query = await embed(query)
    results = await asyncio.to_thread(_query, embedded_query)

    memories = []
    if results and type(results) is dict and "documents" in results and results["documents"] is not None and len(results["documents"]) > 0:
        for doc, meta in zip(results["documents"][0], results["metadatas"][0]):
            if meta.get("session_id") == session_id:
                continue
            memories.append({
                "content":   doc,
                "timestamp": meta.get("timestamp", ""),
                "session":   meta.get("session_id", ""),
            })
    return memories

async def store_user_fact(key: str, value: str, user_id: str = "default"):
    _, _, fact_col = get_chroma()
    fact_text = f"{key}: {value}"
    # Use appending logic to md5 to avoid overwriting existing facts of the same key
    timestamp_hash = datetime.utcnow().isoformat()
    doc_id = hashlib.md5(f"{user_id}:{key}:{timestamp_hash}".encode()).hexdigest()
    embedded_fact = await embed(fact_text)
    
    def _upsert():
        fact_col.upsert(
            ids=[doc_id],
            embeddings=[embedded_fact],
            documents=[fact_text],
            metadatas=[{
                "user_id":   user_id,
                "key":       key,
                "value":     value,
                "updated":   datetime.utcnow().isoformat(),
            }],
        )
    await asyncio.to_thread(_upsert)

async def retrieve_user_facts(query: str, user_id: str = "default", n_results: int = 5) -> list[str]:
    _, _, fact_col = get_chroma()
    
    def _query(embedded_q):
        count = fact_col.count()
        if count == 0:
            return []
        return fact_col.query(
            query_embeddings=[embedded_q],
            n_results=min(n_results, count),
            where={"user_id": user_id},
        )
        
    embedded_query = await embed(query)
    results = await asyncio.to_thread(_query, embedded_query)

    facts = []
    if results and type(results) is dict and "documents" in results and results["documents"] is not None and len(results["documents"]) > 0:
        for doc in results["documents"][0]:
            facts.append(doc)
    return facts

FACT_PATTERNS = [
    (r"(?:my name is|i(?:'m| am) called|call me)\s+([A-Z][a-z]+)", "user_name"),
    (r"(?:my goal is|i want to|i'm trying to|i aim to)\s+(.{10,80}?)(?:\.|$)", "goal"),
    (r"(?:studying|exam|test|assignment|deadline)\s+(?:for\s+)?(.{5,60}?)(?:\s+(?:on|by|next|this|tomorrow|in)\s+.{0,30})?(?:\.|$)", "study_topic"),
    (r"i(?:'m| am) (?:a |an )?([a-z]+ (?:student|developer|engineer|designer|teacher|doctor|manager|analyst))", "occupation"),
    (r"i (?:love|enjoy|prefer|like|hate|dislike)\s+(.{5,50}?)(?:\.|$)", "preference"),
    (r"(?:i live in|i'm from|i'm based in)\s+([A-Z][a-zA-Z\s,]+?)(?:\.|$)", "location"),
]

async def extract_and_store_facts(text: str, role: str, user_id: str = "default"):
    if role != "user":
        return

    for pattern, fact_key in FACT_PATTERNS:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            value = match.group(1).strip().rstrip('.')
            if len(value) > 2:
                await store_user_fact(fact_key, value, user_id)
                logger.info(f"[Memory] Stored fact -> {fact_key}: {value}")

async def build_memory_context(query: str, session_id: str, user_id: str = "default") -> str:
    if not query.strip():
        query = "general information about user"
        
    facts = await retrieve_user_facts(query, user_id)
    memories = await retrieve_relevant_memories(query, session_id)

    parts = []
    if facts:
        parts.append("── What I know about you ──")
        for f in facts:
            parts.append(f"• {f}")

    if memories:
        parts.append("\\n── Relevant things from our past conversations ──")
        for m in memories[:3]:
            ts = m["timestamp"][:10] if m["timestamp"] else ""
            snippet = m["content"][:200] + ("…" if len(m["content"]) > 200 else "")
            parts.append(f"• [{ts}] {snippet}")

    if not parts:
        return ""

    return (
        "\\n\\n[MEMORY CONTEXT — use naturally, don't recite verbatim]\\n"
        + "\\n".join(parts)
        + "\\n[END MEMORY CONTEXT]\\n"
    )
