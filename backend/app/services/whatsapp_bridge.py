import httpx

from app.core.config import settings


async def get_whatsapp_status() -> dict:
    """Query the real Baileys WhatsApp bridge service."""
    try:
        async with httpx.AsyncClient(timeout=4.0) as client:
            resp = await client.get(f"{settings.WHATSAPP_SERVICE_URL}/status")
            resp.raise_for_status()
            return resp.json()
    except Exception as exc:
        return {
            "status": "offline",
            "connected": False,
            "qr": None,
            "user": None,
            "detail": f"Baileys service unreachable at {settings.WHATSAPP_SERVICE_URL}: {exc}",
        }


async def send_whatsapp_message(to: str, message: str) -> dict:
    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.post(
            f"{settings.WHATSAPP_SERVICE_URL}/send",
            json={"to": to, "message": message},
        )
        resp.raise_for_status()
        return resp.json()


async def send_whatsapp_document(
    to: str, filename: str, doc_type: str = "pdf", caption: str = ""
) -> dict:
    async with httpx.AsyncClient(timeout=25.0) as client:
        resp = await client.post(
            f"{settings.WHATSAPP_SERVICE_URL}/send-document",
            json={
                "to": to,
                "filename": filename,
                "docType": doc_type,
                "caption": caption,
            },
        )
        resp.raise_for_status()
        return resp.json()


async def get_whatsapp_messages(limit: int = 30) -> dict:
    async with httpx.AsyncClient(timeout=5.0) as client:
        resp = await client.get(
            f"{settings.WHATSAPP_SERVICE_URL}/messages",
            params={"limit": limit},
        )
        resp.raise_for_status()
        return resp.json()
