from typing import Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.core.security import get_current_user_required
from app.services.email_monitor import get_email_monitor_status
from app.services.mobile_service import (
    list_user_devices,
    list_whatsapp_summaries,
    register_mobile_device,
    revoke_mobile_device,
    send_expo_push_notifications,
)
from app.services.notification_service import get_notification_prefs

router = APIRouter(prefix="/api/mobile", tags=["Mobile App"])


class DeviceRegisterRequest(BaseModel):
    device_name: str = Field(..., min_length=1, max_length=120)
    platform: str = Field(..., pattern="^(android|ios|web)$")
    push_token: Optional[str] = None


@router.post("/devices/register")
async def register_device(
    payload: DeviceRegisterRequest,
    current_user: dict = Depends(get_current_user_required),
):
    return register_mobile_device(
        user_id=current_user["user_id"],
        device_name=payload.device_name,
        platform=payload.platform,
        push_token=payload.push_token,
    )


@router.get("/devices")
async def get_devices(current_user: dict = Depends(get_current_user_required)):
    return {"devices": list_user_devices(current_user["user_id"])}


@router.delete("/devices/{device_id}")
async def delete_device(
    device_id: int,
    current_user: dict = Depends(get_current_user_required),
):
    if not revoke_mobile_device(current_user["user_id"], device_id):
        raise HTTPException(status_code=404, detail="Device not found")
    return {"revoked": True, "device_id": device_id}


@router.get("/whatsapp/summaries")
async def get_wa_summaries(
    limit: int = 30,
    current_user: dict = Depends(get_current_user_required),
):
    return {"user_id": current_user["user_id"], "summaries": list_whatsapp_summaries(limit=limit)}


@router.get("/email/summaries")
async def get_email_summaries(current_user: dict = Depends(get_current_user_required)):
    mon = get_email_monitor_status()
    return {"user_id": current_user["user_id"], "summaries": mon["recent_summaries"], "sync": mon["sync"]}


@router.post("/push/test")
async def test_push(current_user: dict = Depends(get_current_user_required)):
    prefs = get_notification_prefs()
    return await send_expo_push_notifications(
        title="JARVIS Mobile Test",
        body="Push notification channel verified.",
        user_id=current_user["user_id"],
        preview_enabled=prefs.get("browser_push_enabled", False),
    )
