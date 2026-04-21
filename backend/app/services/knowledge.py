import os
import re
import hashlib
from pathlib import Path
from datetime import datetime
import chromadb
from chromadb.config import Settings
import asyncio

from app.core.config import CHROMA_DIR
from app.core.logger import logger
from app.services.memory import embed

_chroma = None
_doc_col = None

def get_doc_collection():
    global _chroma, _doc_col
    if _doc_col is None:
        _chroma = chromadb.PersistentClient(
            path=str(CHROMA_DIR),
            settings=Settings(anonymized_telemetry=False),
        )
        _doc_col = _chroma.get_or_create_collection(
            name="documents",
            metadata={"hnsw:space": "cosine"},
        )
    return _doc_col


def chunk_text(text: str, chunk_size: int = 500, overlap: int = 80) -> list[str]:
    """Split text into overlapping chunks for better retrieval."""
    text = re.sub(r'\\s+', ' ', text).strip()
    words = text.split()
    chunks = []
    i = 0
    while i < len(words):
        chunk = ' '.join(words[i:i + chunk_size])
        chunks.append(chunk)
        i += chunk_size - overlap
    return chunks


def extract_text_from_file(filepath: Path) -> str:
    """Extract plain text from PDF, TXT, or MD files."""
    suffix = filepath.suffix.lower()

    if suffix == '.txt' or suffix == '.md':
        return filepath.read_text(encoding='utf-8', errors='ignore')

    elif suffix == '.pdf':
        try:
            import pypdf
            reader = pypdf.PdfReader(str(filepath))
            text = '\\n'.join(page.extract_text() or '' for page in reader.pages)
            return text
        except ImportError:
            try:
                import pdfplumber
                with pdfplumber.open(str(filepath)) as pdf:
                    return '\\n'.join(p.extract_text() or '' for p in pdf.pages)
            except Exception as e:
                raise ValueError(f"PDF extraction failed: {e}. Ensure pypdf or pdfplumber is installed.")

    elif suffix in ('.docx', '.doc'):
        try:
            import docx
            doc = docx.Document(str(filepath))
            return '\\n'.join(p.text for p in doc.paragraphs)
        except Exception as e:
            raise ValueError(f"DOCX extraction failed: {e}. Ensure python-docx is installed.")

    else:
        raise ValueError(f"Unsupported file type: {suffix}")


async def ingest_document(filepath: Path, user_id: str, filename: str) -> dict:
    """Ingest a document into the vector store async."""
    def _ingest():
        col = get_doc_collection()
        text = extract_text_from_file(filepath)
        if not text.strip():
            raise ValueError("Document appears to be empty or unreadable.")

        chunks = chunk_text(text)
        doc_id = hashlib.md5(f"{user_id}:{filename}".encode()).hexdigest()
        now = datetime.utcnow().isoformat()

        # Delete old version of same doc if re-uploaded
        try:
            existing = col.get(where={"doc_id": doc_id})
            if existing and existing["ids"]:
                col.delete(ids=existing["ids"])
        except Exception as e:
            logger.exception("[Knowledge] existing document lookup/delete failed")

        return chunks, doc_id, now, text
        
    chunks, doc_id, now, text = await asyncio.to_thread(_ingest)
    
    ids, embeddings, documents, metadatas = [], [], [], []
    for i, chunk in enumerate(chunks):
        chunk_id = f"{doc_id}_chunk_{i}"
        ids.append(chunk_id)
        embeddings.append(await embed(chunk))
        documents.append(chunk)
        metadatas.append({
            "user_id":  user_id,
            "doc_id":   doc_id,
            "filename": filename,
            "chunk":    i,
            "total":    len(chunks),
            "uploaded": now,
        })

    def _upsert():
        col = get_doc_collection()
        col.upsert(ids=ids, embeddings=embeddings, documents=documents, metadatas=metadatas)
        
    await asyncio.to_thread(_upsert)

    return {
        "doc_id":   doc_id,
        "filename": filename,
        "chunks":   len(chunks),
        "chars":    len(text),
    }

async def search_documents(query: str, user_id: str, n_results: int = 4) -> list[dict]:
    embedded_q = await embed(query)
    
    def _search():
        col = get_doc_collection()
        count = col.count()
        if count == 0:
            return []

        results = col.query(
            query_embeddings=[embedded_q],
            n_results=min(n_results, count),
            where={"user_id": user_id},
        )

        hits = []
        if results and type(results) is dict and "documents" in results and results["documents"] is not None and len(results["documents"]) > 0:
            for doc, meta in zip(results["documents"][0], results["metadatas"][0]):
                hits.append({
                    "content":  doc,
                    "filename": meta.get("filename", "unknown"),
                    "chunk":    meta.get("chunk", 0),
                })
        return hits
    return await asyncio.to_thread(_search)


async def list_documents(user_id: str) -> list[dict]:
    def _list():
        col = get_doc_collection()
        try:
            results = col.get(where={"user_id": user_id})
            seen, docs = set(), []
            for meta in results.get("metadatas", []):
                did = meta.get("doc_id")
                if did not in seen:
                    seen.add(did)
                    docs.append({
                        "doc_id":   did,
                        "filename": meta.get("filename"),
                        "uploaded": meta.get("uploaded", ""),
                        "chunks":   meta.get("total", 0),
                    })
            return sorted(docs, key=lambda d: d["uploaded"], reverse=True)
        except Exception:
            return []
    return await asyncio.to_thread(_list)


async def delete_document(doc_id: str, user_id: str):
    def _delete():
        col = get_doc_collection()
        try:
            existing = col.get(where={"doc_id": doc_id, "user_id": user_id})
            if existing and existing["ids"]:
                col.delete(ids=existing["ids"])
        except Exception as e:
            raise ValueError(f"Could not delete document: {e}")
    await asyncio.to_thread(_delete)


async def build_doc_context(query: str, user_id: str) -> str:
    hits = await search_documents(query, user_id)
    if not hits:
        return ""

    lines = ["[DOCUMENT CONTEXT — from your uploaded files]"]
    seen_files = set()
    for h in hits:
        fn = h["filename"]
        if fn not in seen_files:
            lines.append(f"\\n📄 From: {fn}")
            seen_files.add(fn)
        lines.append(h["content"])

    lines.append("[END DOCUMENT CONTEXT]")
    return "\\n".join(lines) + "\\n\\n"
