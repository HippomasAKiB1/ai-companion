from fastapi import APIRouter, UploadFile, File, Form, HTTPException
from werkzeug.utils import secure_filename
import shutil
import os
from app.core.config import UPLOADS_DIR
from app.services.knowledge import ingest_document, search_documents, list_documents, delete_document

router = APIRouter()

@router.post("/upload")
async def upload_document(
    file: UploadFile = File(...),
    user_id: str = Form(default="default"),
):
    allowed = {".pdf", ".txt", ".md", ".docx"}
    
    # Secure the filename
    safe_name = secure_filename(file.filename)
    if not safe_name:
        raise HTTPException(400, "Invalid filename.")
        
    # Extra check to ensure it doesn't try path traversal
    safe_name = os.path.basename(safe_name)
    
    suffix = os.path.splitext(safe_name)[1].lower()
    if suffix not in allowed:
        raise HTTPException(400, f"File type {suffix} not supported. Use: {', '.join(allowed)}")

    save_path = UPLOADS_DIR / f"{user_id}_{safe_name}"
    try:
        with open(save_path, "wb") as f:
            shutil.copyfileobj(file.file, f)
        result = await ingest_document(save_path, user_id, safe_name)
        return {"success": True, **result}
    except Exception as e:
        raise HTTPException(500, f"Failed to process document: {str(e)}")

@router.get("/{user_id}")
async def get_documents(user_id: str):
    return {"documents": await list_documents(user_id)}

@router.delete("/{user_id}/{doc_id}")
async def remove_document(user_id: str, doc_id: str):
    try:
        await delete_document(doc_id, user_id)
        return {"deleted": doc_id}
    except Exception as e:
        raise HTTPException(500, str(e))

@router.post("/search")
async def search_docs(payload: dict):
    query = payload.get("query", "")
    user_id = payload.get("user_id", "default")
    return {"results": await search_documents(query, user_id)}
