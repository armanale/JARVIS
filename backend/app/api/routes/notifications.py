from typing import Optional
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.services.notification_service import (
    get_notification_prefs,
    list_notifications,
    mark_notification_read,
    update_notification_prefs,
)

router = APIRouter(prefix="/api/notifications", tags=["Notifications"])


class NotificationPrefsUpdate(BaseModel):
    whatsapp_enabled: Optional[bool] = None
    browser_push_enabled: Optional[bool] = None
    notify_promotional: Optional[bool] = None


@router.get("")
async def get_notifications(limit: int = 40):
    return list_notifications(limit=limit)


@router.patch("/{notif_id}/read")
async def read_notification(notif_id: int):
    if not mark_notification_read(notif_id):
        raise HTTPException(status_code=404, detail="Notification not found")
    return {"id": notif_id, "is_read": True}


@router.get("/preferences")
async def get_prefs():
    return get_notification_prefs()


@router.put("/preferences")
async def put_prefs(payload: NotificationPrefsUpdate):
    return update_notification_prefs(
        whatsapp_enabled=payload.whatsapp_enabled,
        browser_push_enabled=payload.browser_push_enabled,
        notify_promotional=payload.notify_promotional,
    )
