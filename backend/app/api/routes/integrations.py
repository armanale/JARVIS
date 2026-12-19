import asyncio
import base64
from pathlib import Path
from typing import Optional
from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.agents.graph import jarvis_graph
from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.core.gemini_client import analyze_multimodal_bytes, is_gemini_configured
from app.models.entities import AutomationJob, CalendarEvent
from app.schemas.api import (
    AutomationCreate,
    CalendarEventCreate,
    WhatsAppIncomingRequest,
    WhatsAppSendRequest,
)
from app.services.doc_analyzer import answer_about_document, extract_text_from_file, summarize_text
from app.services.gmail_oauth_service import (
    create_google_calendar_event,
    get_gmail_status,
    list_google_calendar_events,
)
from app.services.local_store import local_create_event, local_list_events
from app.services.search_service import web_search
from app.services.whatsapp_bridge import (
    get_whatsapp_messages,
    get_whatsapp_status,
    send_whatsapp_message,
)
from app.services.whatsapp_command_center import (
    handle_contact_message,
    handle_owner_command,
    list_wa_command_history,
)

router = APIRouter(prefix="/api", tags=["Integrations"])

ALLOWED_IMAGE_MIMES = {"image/jpeg", "image/jpg", "image/png", "image/webp"}
ALLOWED_AUDIO_MIMES = {"audio/ogg", "audio/mpeg", "audio/mp4", "audio/wav", "audio/webm", "audio/aac", "audio/ogg; codecs=opus"}
MAX_MEDIA_BYTES = 10 * 1024 * 1024  # 10 MB


class WhatsAppIncomingMediaRequest(BaseModel):
    from_jid: str
    sender_name: Optional[str] = None
    media_type: str = Field(..., pattern="^(image|audio|document|video)$")
    mime_type: str
    media_base64: str
    caption: Optional[str] = ""
    filename: Optional[str] = None


class GoogleCalendarCreateRequest(BaseModel):
    title: str
    start_time: str
    end_time: Optional[str] = None
    description: Optional[str] = None
    approved: bool = False


# --- WhatsApp (Baileys) ---
@router.get("/whatsapp/status")
async def whatsapp_status():
    return await get_whatsapp_status()


@router.get("/whatsapp/messages")
async def whatsapp_messages(limit: int = 30):
    try:
        return await get_whatsapp_messages(limit=limit)
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"WhatsApp service unavailable: {exc}")


@router.post("/whatsapp/send")
async def whatsapp_send(payload: WhatsAppSendRequest):
    try:
        return await send_whatsapp_message(payload.to, payload.message)
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Failed to send via Baileys: {exc}")


@router.get("/whatsapp/commands")
async def whatsapp_commands(limit: int = 30):
    return {"commands": list_wa_command_history(limit=limit)}


@router.post("/whatsapp/incoming")
async def whatsapp_incoming(payload: WhatsAppIncomingRequest):
    """Route incoming WhatsApp messages:
    - Authorized owner (Arman): full private Command Center.
    - Other contacts: short, context-aware personal assistant (no privileged access).
    """
    if payload.is_owner:
        return await handle_owner_command(payload.from_jid, payload.message)
    return await handle_contact_message(
        payload.from_jid,
        payload.sender_name or payload.from_jid,
        payload.message,
    )


@router.post("/whatsapp/incoming-media")
async def whatsapp_incoming_media(payload: WhatsAppIncomingMediaRequest):
    """Analyze incoming WhatsApp image, audio voice note, or document in-memory via Gemini."""
    if payload.media_type == "video":
        return {
            "reply": "Video analysis is not enabled yet. Please send a photo, screenshot, voice note, or PDF/DOCX/XLSX/TXT document.",
            "agent_used": "media_unsupported",
        }

    if not is_gemini_configured():
        return {
            "reply": "Gemini API is not configured, so I cannot analyze media right now.",
            "agent_used": "unconfigured",
        }

    try:
        raw_bytes = base64.b64decode(payload.media_base64, validate=True)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid or corrupted base64 media payload.")

    if len(raw_bytes) == 0:
        raise HTTPException(status_code=400, detail="Empty media file received.")
    if len(raw_bytes) > MAX_MEDIA_BYTES:
        return {
            "reply": "The media file exceeds the 10 MB limit. Please send a smaller file.",
            "agent_used": "media_too_large",
        }

    caption = (payload.caption or "").strip()

    if payload.media_type == "image":
        base_mime = payload.mime_type.split(";")[0].strip().lower()
        if base_mime not in ALLOWED_IMAGE_MIMES:
            return {
                "reply": f"Unsupported image format ({base_mime}). Supported: JPEG, PNG, WebP.",
                "agent_used": "media_unsupported",
            }
        prompt = (
            f"The user sent this image on WhatsApp with caption: '{caption}'. "
            "Analyze the image carefully (objects, screenshots, documents, diagrams, or visible text) "
            "and answer their question or describe what is shown concisely and helpfully."
            if caption
            else "The user sent this image on WhatsApp without a caption. "
            "Analyze the image carefully (objects, readable text, screenshots, documents, or diagrams) "
            "and provide a clear, helpful response."
        )
        try:
            reply = await analyze_multimodal_bytes(raw_bytes, base_mime, prompt)
            return {"reply": reply, "agent_used": "gemini_vision"}
        except Exception as exc:
            raise HTTPException(status_code=502, detail=f"Gemini image analysis failed: {exc}")

    if payload.media_type == "audio":
        base_mime = payload.mime_type.split(";")[0].strip().lower()
        if base_mime not in ALLOWED_AUDIO_MIMES and not base_mime.startswith("audio/"):
            return {
                "reply": f"Unsupported audio format ({base_mime}).",
                "agent_used": "media_unsupported",
            }
        prompt = (
            "Listen to this WhatsApp voice note, transcribe the user's request briefly, "
            "and provide a helpful response."
        )
        try:
            reply = await analyze_multimodal_bytes(raw_bytes, base_mime, prompt)
            return {"reply": reply, "agent_used": "gemini_audio"}
        except Exception as exc:
            raise HTTPException(status_code=502, detail=f"Gemini audio analysis failed: {exc}")

    if payload.media_type == "document":
        safe_name = Path(payload.filename or "whatsapp_doc.pdf").name
        ext = Path(safe_name).suffix.lower()
        if ext not in {".pdf", ".docx", ".xlsx", ".txt", ".md"}:
            return {
                "reply": f"Unsupported document type ({ext}). Supported: PDF, DOCX, XLSX, TXT.",
                "agent_used": "media_unsupported",
            }
        tmp_path = Path(settings.UPLOADS_DIR) / f"_tmp_wa_{safe_name}"
        try:
            tmp_path.write_bytes(raw_bytes)
            extracted = extract_text_from_file(tmp_path)
            if caption:
                reply = await answer_about_document(extracted, safe_name, caption)
            else:
                reply = await summarize_text(extracted, safe_name)
            return {"reply": reply, "agent_used": "document_intelligence"}
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Failed to process document: {exc}")
        finally:
            if tmp_path.exists():
                tmp_path.unlink(missing_ok=True)


# --- Research ---
@router.post("/voice/command")
async def voice_command(audio: UploadFile = File(...), mime_type: str = Form(default="audio/mp4")):
    """Transcribe a mobile voice recording via Gemini and execute through LangGraph."""
    if not is_gemini_configured():
        raise HTTPException(status_code=400, detail="GEMINI_API_KEY is not configured.")
    raw = await audio.read()
    if not raw or len(raw) > MAX_MEDIA_BYTES:
        raise HTTPException(status_code=400, detail="Empty or oversized audio recording.")
    transcript = await analyze_multimodal_bytes(
        raw,
        mime_type,
        "Transcribe this spoken command verbatim in plain text. Return ONLY the transcript.",
    )
    res = await jarvis_graph.ainvoke(
        {
            "user_input": transcript,
            "preferred_agent": None,
            "selected_agent": "general",
            "history": [],
            "response": "",
            "artifacts": [],
            "trace": ["mobile_voice_command"],
        }
    )
    return {
        "transcript": transcript,
        "reply": res["response"],
        "agent_used": res["selected_agent"],
    }


@router.get("/research/search")
async def research_search(q: str, max_results: int = 5):
    try:
        results = await web_search(q, max_results=max_results)
        return {"query": q, "results": results}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


# --- Calendar (Local PostgreSQL/SQLite + Google Calendar OAuth2) ---
@router.get("/calendar/events")
async def list_calendar_events():
    try:
        async with AsyncSessionLocal() as db:
            rows = (
                await db.execute(select(CalendarEvent).order_by(CalendarEvent.start_time.asc()))
            ).scalars().all()
            return {
                "database_connected": True,
                "storage": "postgresql",
                "events": [
                    {
                        "id": e.id,
                        "title": e.title,
                        "description": e.description,
                        "start_time": e.start_time.isoformat(),
                        "end_time": e.end_time.isoformat() if e.end_time else None,
                        "location": e.location,
                    }
                    for e in rows
                ],
            }
    except Exception:
        return {
            "database_connected": False,
            "storage": "sqlite_local",
            "events": local_list_events(),
        }


@router.post("/calendar/events")
async def create_calendar_event(payload: CalendarEventCreate):
    try:
        async with AsyncSessionLocal() as db:
            ev = CalendarEvent(**payload.model_dump())
            db.add(ev)
            await db.commit()
            await db.refresh(ev)
            return {"id": ev.id, "title": ev.title, "start_time": ev.start_time.isoformat(), "storage": "postgresql"}
    except Exception:
        res = local_create_event(
            title=payload.title,
            start_time=payload.start_time.isoformat(),
            description=payload.description,
            end_time=payload.end_time.isoformat() if payload.end_time else None,
            location=payload.location,
        )
        res["storage"] = "sqlite_local"
        return res


@router.get("/calendar/google/status")
async def google_calendar_status():
    return get_gmail_status()


@router.get("/calendar/google/events")
async def google_calendar_events(max_results: int = 10):
    try:
        events = await asyncio.to_thread(list_google_calendar_events, max_results)
        return {"connected": True, "events": events}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/calendar/google/events")
async def google_calendar_create(payload: GoogleCalendarCreateRequest):
    if not payload.approved:
        raise HTTPException(
            status_code=403,
            detail="Explicit user approval (approved=true) is required to create a Google Calendar event.",
        )
    try:
        return await asyncio.to_thread(
            create_google_calendar_event,
            payload.title,
            payload.start_time,
            payload.end_time,
            payload.description,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


# --- Automations (Legacy table route kept compatible) ---
@router.get("/automations")
async def list_automations():
    try:
        async with AsyncSessionLocal() as db:
            rows = (
                await db.execute(select(AutomationJob).order_by(AutomationJob.created_at.desc()))
            ).scalars().all()
            return {
                "database_connected": True,
                "automations": [
                    {
                        "id": a.id,
                        "name": a.name,
                        "prompt_instruction": a.prompt_instruction,
                        "cron_expression": a.cron_expression,
                        "target_channel": a.target_channel,
                        "target_recipient": a.target_recipient,
                        "enabled": a.enabled,
                        "last_run_at": a.last_run_at.isoformat() if a.last_run_at else None,
                        "last_result": a.last_result,
                    }
                    for a in rows
                ],
            }
    except Exception as exc:
        return {"database_connected": False, "detail": str(exc), "automations": []}


@router.post("/automations")
async def create_automation(payload: AutomationCreate):
    try:
        async with AsyncSessionLocal() as db:
            job = AutomationJob(**payload.model_dump())
            db.add(job)
            await db.commit()
            await db.refresh(job)
            return {"id": job.id, "name": job.name, "cron_expression": job.cron_expression}
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"PostgreSQL unavailable: {exc}")
