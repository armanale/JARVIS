from fastapi import APIRouter

from app.core.database import check_database_health
from app.core.gemini_client import check_gemini_health
from app.services.email_service import get_email_health
from app.services.local_store import check_sqlite_health
from app.services.whatsapp_bridge import get_whatsapp_status
from app.services.workforce_scheduler import get_scheduler_health

router = APIRouter(prefix="/api/health", tags=["Health"])


@router.get("")
async def get_system_health():
    db_health = await check_database_health()
    sqlite_health = check_sqlite_health()
    gemini_health = await check_gemini_health()
    whatsapp_health = await get_whatsapp_status()
    email_health = get_email_health()
    scheduler_health = get_scheduler_health()

    return {
        "backend": {"status": "online", "service": "FastAPI + LangGraph"},
        "database": db_health,
        "sqlite": sqlite_health,
        "ai": gemini_health,
        "gemini": gemini_health,
        "whatsapp": whatsapp_health,
        "email": email_health,
        "scheduler": scheduler_health,
    }
