import sqlite3
from datetime import datetime, timezone
from typing import Any, Optional
import httpx

from app.services.local_store import LOCAL_DB_PATH

EXPO_PUSH_URL = "https://exp.host/--/api/v2/push/send"


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _conn() -> sqlite3.Connection:
    c = sqlite3.connect(str(LOCAL_DB_PATH), check_same_thread=False)
    c.row_factory = sqlite3.Row
    return c


def init_mobile_tables() -> None:
    with _conn() as c:
        c.execute(
            """
            CREATE TABLE IF NOT EXISTS mobile_devices (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                device_name TEXT NOT NULL,
                platform TEXT NOT NULL,
                push_token TEXT,
                active INTEGER NOT NULL DEFAULT 1,
                last_seen_at TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        c.execute(
            """
            CREATE TABLE IF NOT EXISTS whatsapp_summaries (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                sender_jid TEXT NOT NULL,
                sender_name TEXT NOT NULL,
                summary TEXT NOT NULL,
                importance TEXT NOT NULL DEFAULT 'Normal',
                deadline TEXT,
                suggested_action TEXT,
                original_text TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        c.commit()


init_mobile_tables()


def register_mobile_device(
    user_id: int,
    device_name: str,
    platform: str,
    push_token: Optional[str] = None,
) -> dict[str, Any]:
    now = _now_iso()
    with _conn() as c:
        if push_token:
            existing = c.execute(
                "SELECT id FROM mobile_devices WHERE user_id = ? AND push_token = ?",
                (user_id, push_token),
            ).fetchone()
            if existing:
                c.execute(
                    "UPDATE mobile_devices SET device_name = ?, platform = ?, active = 1, last_seen_at = ? WHERE id = ?",
                    (device_name, platform, now, existing["id"]),
                )
                c.commit()
                row = c.execute("SELECT * FROM mobile_devices WHERE id = ?", (existing["id"],)).fetchone()
                return dict(row)

        cur = c.execute(
            """
            INSERT INTO mobile_devices (user_id, device_name, platform, push_token, active, last_seen_at, created_at)
            VALUES (?, ?, ?, ?, 1, ?, ?)
            """,
            (user_id, device_name, platform, push_token, now, now),
        )
        c.commit()
        row = c.execute("SELECT * FROM mobile_devices WHERE id = ?", (cur.lastrowid,)).fetchone()
    return dict(row)


def list_user_devices(user_id: int) -> list[dict[str, Any]]:
    with _conn() as c:
        rows = c.execute(
            "SELECT * FROM mobile_devices WHERE user_id = ? AND active = 1 ORDER BY id DESC",
            (user_id,),
        ).fetchall()
    return [dict(r) for r in rows]


def revoke_mobile_device(user_id: int, device_id: int) -> bool:
    with _conn() as c:
        cur = c.execute(
            "UPDATE mobile_devices SET active = 0 WHERE id = ? AND user_id = ?",
            (device_id, user_id),
        )
        c.commit()
        return cur.rowcount > 0


def save_whatsapp_summary(
    sender_jid: str,
    sender_name: str,
    summary: str,
    importance: str,
    deadline: Optional[str],
    suggested_action: str,
    original_text: str,
) -> dict[str, Any]:
    now = _now_iso()
    with _conn() as c:
        cur = c.execute(
            """
            INSERT INTO whatsapp_summaries (
                sender_jid, sender_name, summary, importance, deadline, suggested_action, original_text, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (sender_jid, sender_name, summary, importance, deadline, suggested_action, original_text, now),
        )
        c.commit()
        row = c.execute("SELECT * FROM whatsapp_summaries WHERE id = ?", (cur.lastrowid,)).fetchone()
    return dict(row)


def list_whatsapp_summaries(limit: int = 30) -> list[dict[str, Any]]:
    with _conn() as c:
        rows = c.execute(
            "SELECT * FROM whatsapp_summaries ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
    return [dict(r) for r in rows]


async def send_expo_push_notifications(
    title: str,
    body: str,
    user_id: Optional[int] = None,
    preview_enabled: bool = False,
) -> dict[str, Any]:
    """Send real Expo push notifications to registered ExponentPushToken[...] devices."""
    with _conn() as c:
        if user_id is not None:
            rows = c.execute(
                "SELECT push_token FROM mobile_devices WHERE user_id = ? AND active = 1 AND push_token IS NOT NULL",
                (user_id,),
            ).fetchall()
        else:
            rows = c.execute(
                "SELECT push_token FROM mobile_devices WHERE active = 1 AND push_token IS NOT NULL"
            ).fetchall()

    tokens = [
        r["push_token"]
        for r in rows
        if str(r["push_token"]).startswith("ExponentPushToken[") or str(r["push_token"]).startswith("ExpoPushToken[")
    ]
    if not tokens:
        return {"sent": 0, "detail": "No valid Expo push tokens registered."}

    safe_body = body[:180] if preview_enabled else "Open JARVIS Mobile to view private details."
    messages = [
        {
            "to": tok,
            "sound": "default",
            "title": title,
            "body": safe_body,
        }
        for tok in tokens
    ]
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(EXPO_PUSH_URL, json=messages)
            resp.raise_for_status()
            return {"sent": len(tokens), "expo_response": resp.json()}
    except Exception as exc:
        return {"sent": 0, "error": str(exc)}
