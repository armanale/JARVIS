from pathlib import Path
from fastapi import APIRouter, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, Field

from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.core.gemini_client import get_gemini_llm, is_gemini_configured
from app.models.entities import DocumentRecord, UploadedDocument
from app.schemas.api import DocumentGenerateRequest
from app.services.doc_analyzer import (
    answer_about_document,
    extract_text_from_file,
    get_session_upload,
    list_session_uploads,
    store_session_upload,
    summarize_text,
)
from app.services.doc_generator import generate_document

router = APIRouter(prefix="/api/documents", tags=["Documents"])


@router.post("/generate")
async def create_document(payload: DocumentGenerateRequest):
    content = payload.content or ""

    if not content and payload.prompt:
        if is_gemini_configured():
            llm = get_gemini_llm(temperature=0.3)
            resp = await llm.ainvoke(
                [
                    SystemMessage(
                        content=f"Generate well-structured content for a {payload.doc_type.upper()} titled '{payload.title}'."
                    ),
                    HumanMessage(content=payload.prompt),
                ]
            )
            if isinstance(resp.content, list):
                content = "\n".join(
                    str(b.get("text", "")) for b in resp.content if isinstance(b, dict)
                )
            else:
                content = str(resp.content)
        else:
            content = payload.prompt

    if not content and not payload.structured_data:
        raise HTTPException(status_code=400, detail="Provide content, prompt, or structured_data.")

    out_path = generate_document(
        doc_type=payload.doc_type,
        title=payload.title,
        content=content,
        structured_data=payload.structured_data,
    )

    # Record in PostgreSQL if available
    try:
        async with AsyncSessionLocal() as db:
            db.add(
                DocumentRecord(
                    title=payload.title,
                    doc_type=payload.doc_type,
                    filename=out_path.name,
                    file_path=str(out_path),
                )
            )
            await db.commit()
    except Exception:
        pass

    return {
        "title": payload.title,
        "doc_type": payload.doc_type,
        "filename": out_path.name,
        "download_url": f"/api/documents/download/{out_path.name}",
    }


@router.get("")
async def list_generated_documents():
    docs_dir = Path(settings.GENERATED_DOCS_DIR)
    files = []
    if docs_dir.exists():
        for p in sorted(docs_dir.iterdir(), key=lambda x: x.stat().st_mtime, reverse=True):
            if p.is_file():
                files.append(
                    {
                        "filename": p.name,
                        "doc_type": p.suffix.lstrip("."),
                        "size_bytes": p.stat().st_size,
                        "download_url": f"/api/documents/download/{p.name}",
                    }
                )
    return {"documents": files}


@router.get("/download/{filename}")
async def download_document(filename: str):
    safe_name = Path(filename).name
    target = Path(settings.GENERATED_DOCS_DIR) / safe_name
    if not target.exists() or not target.is_file():
        raise HTTPException(status_code=404, detail="Document not found")
    return FileResponse(path=str(target), filename=safe_name)


class DocumentAskRequest(BaseModel):
    document_id: int
    question: str = Field(..., min_length=1)


@router.post("/upload")
async def upload_and_analyze(file: UploadFile = File(...)):
    safe_name = Path(file.filename or "upload.txt").name
    ext = Path(safe_name).suffix.lower()
    if ext not in {".pdf", ".docx", ".xlsx", ".txt", ".md"}:
        raise HTTPException(status_code=400, detail="Unsupported file format. Upload PDF, DOCX, XLSX, or TXT.")

    dest = Path(settings.UPLOADS_DIR) / safe_name
    data = await file.read()
    dest.write_bytes(data)

    try:
        extracted = extract_text_from_file(dest)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Failed to parse file: {exc}")

    summary = await summarize_text(extracted, safe_name)
    rec = store_session_upload(
        filename=safe_name,
        doc_type=ext.lstrip("."),
        file_path=str(dest),
        extracted_text=extracted,
        summary=summary,
    )

    try:
        async with AsyncSessionLocal() as db:
            db.add(
                UploadedDocument(
                    filename=safe_name,
                    doc_type=ext.lstrip("."),
                    file_path=str(dest),
                    extracted_text=extracted,
                    summary=summary,
                )
            )
            await db.commit()
    except Exception:
        pass

    return {
        "id": rec["id"],
        "filename": safe_name,
        "doc_type": rec["doc_type"],
        "char_count": rec["char_count"],
        "summary": summary,
    }


@router.get("/uploaded")
async def list_uploaded_documents():
    return {"documents": list_session_uploads()}


@router.post("/ask")
async def ask_document(payload: DocumentAskRequest):
    doc = get_session_upload(payload.document_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Uploaded document not found in current session.")
    answer = await answer_about_document(doc["extracted_text"], doc["filename"], payload.question)
    return {"document_id": doc["id"], "filename": doc["filename"], "answer": answer}
