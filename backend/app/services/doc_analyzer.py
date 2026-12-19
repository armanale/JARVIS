from pathlib import Path
from typing import Any
from docx import Document as DocxDocument
from openpyxl import load_workbook
from pypdf import PdfReader

from app.agents.specialized import _extract_text
from app.core.gemini_client import get_gemini_llm, is_gemini_configured
from langchain_core.messages import HumanMessage, SystemMessage

# Session cache for uploaded documents when PostgreSQL is disconnected
_SESSION_UPLOADED_DOCS: dict[int, dict[str, Any]] = {}
_NEXT_UPLOAD_ID = 1


def extract_text_from_file(file_path: Path) -> str:
    ext = file_path.suffix.lower()
    if ext == ".txt" or ext == ".md":
        return file_path.read_text(encoding="utf-8", errors="replace")

    if ext == ".pdf":
        reader = PdfReader(str(file_path))
        pages = []
        for idx, page in enumerate(reader.pages, start=1):
            txt = page.extract_text() or ""
            if txt.strip():
                pages.append(f"--- Page {idx} ---\n{txt}")
        return "\n\n".join(pages)

    if ext == ".docx":
        doc = DocxDocument(str(file_path))
        return "\n".join(p.text for p in doc.paragraphs if p.text.strip())

    if ext == ".xlsx":
        wb = load_workbook(str(file_path), data_only=True)
        lines = []
        for sheet_name in wb.sheetnames:
            ws = wb[sheet_name]
            lines.append(f"=== Sheet: {sheet_name} ===")
            for row in ws.iter_rows(values_only=True):
                vals = [str(v) if v is not None else "" for v in row]
                if any(vals):
                    lines.append(" | ".join(vals))
        return "\n".join(lines)

    raise ValueError(f"Unsupported file type: {ext}. Supported: .pdf, .docx, .xlsx, .txt")


def store_session_upload(filename: str, doc_type: str, file_path: str, extracted_text: str, summary: str | None) -> dict[str, Any]:
    global _NEXT_UPLOAD_ID
    doc_id = _NEXT_UPLOAD_ID
    _NEXT_UPLOAD_ID += 1
    rec = {
        "id": doc_id,
        "filename": filename,
        "doc_type": doc_type,
        "file_path": file_path,
        "extracted_text": extracted_text,
        "char_count": len(extracted_text),
        "summary": summary,
    }
    _SESSION_UPLOADED_DOCS[doc_id] = rec
    return rec


def list_session_uploads() -> list[dict[str, Any]]:
    return [
        {
            "id": d["id"],
            "filename": d["filename"],
            "doc_type": d["doc_type"],
            "char_count": d["char_count"],
            "summary": d["summary"],
        }
        for d in sorted(_SESSION_UPLOADED_DOCS.values(), key=lambda x: x["id"], reverse=True)
    ]


def get_session_upload(doc_id: int) -> dict[str, Any] | None:
    return _SESSION_UPLOADED_DOCS.get(doc_id)


async def summarize_text(text: str, filename: str) -> str:
    if not is_gemini_configured():
        return "Gemini API not configured; text extracted and ready."
    llm = get_gemini_llm(temperature=0.2)
    snippet = text[:18000]
    resp = await llm.ainvoke(
        [
            SystemMessage(content="Summarize this uploaded document clearly with key takeaways and bullet points."),
            HumanMessage(content=f"Filename: {filename}\n\nContent:\n{snippet}"),
        ]
    )
    return _extract_text(resp.content)


async def answer_about_document(text: str, filename: str, question: str) -> str:
    if not is_gemini_configured():
        return "Gemini API is not configured. Set GEMINI_API_KEY in .env to analyze documents."
    llm = get_gemini_llm(temperature=0.2)
    snippet = text[:24000]
    resp = await llm.ainvoke(
        [
            SystemMessage(
                content="Answer the user's question strictly using the provided document content. Quote relevant facts."
            ),
            HumanMessage(content=f"Document ({filename}):\n{snippet}\n\nQuestion: {question}"),
        ]
    )
    return _extract_text(resp.content)
