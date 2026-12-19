import sqlite3
from datetime import datetime, timezone
from typing import Any, Optional

from app.services.local_store import LOCAL_DB_PATH
from app.services.whatsapp_bridge import send_whatsapp_message


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _conn() -> sqlite3.Connection:
    c = sqlite3.connect(str(LOCAL_DB_PATH), check_same_thread=False)
    c.row_factory = sqlite3.Row
    return c


def init_notification_tables() -> None:
    with _conn() as c:
        c.execute(
            """
            CREATE TABLE IF NOT EXISTS notifications (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                category TEXT NOT NULL,
                title TEXT NOT NULL,
                body TEXT NOT NULL,
                severity TEXT NOT NULL DEFAULT 'normal',
                is_read INTEGER NOT NULL DEFAULT 0,
                dedupe_key TEXT,
                whatsapp_sent INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL
            )
            """
        )
        c.execute(
            """
            CREATE TABLE IF NOT EXISTS notification_prefs (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                whatsapp_enabled INTEGER NOT NULL DEFAULT 1,
                browser_push_enabled INTEGER NOT NULL DEFAULT 1,
                notify_promotional INTEGER NOT NULL DEFAULT 0
            )
            """
        )
        c.execute(
            "INSERT OR IGNORE INTO notification_prefs (id, whatsapp_enabled, browser_push_enabled, notify_promotional) VALUES (1, 1, 1, 0)"
        )
        c.commit()


init_notification_tables()


def get_notification_prefs() -> dict[str, bool]:
    with _conn() as c:
        row = c.execute("SELECT * FROM notification_prefs WHERE id = 1").fetchone()
    return {
        "whatsapp_enabled": bool(row["whatsapp_enabled"]),
        "browser_push_enabled": bool(row["browser_push_enabled"]),
        "notify_promotional": bool(row["notify_promotional"]),
    }


def update_notification_prefs(
    whatsapp_enabled: Optional[bool] = None,
    browser_push_enabled: Optional[bool] = None,
    notify_promotional: Optional[bool] = None,
) -> dict[str, bool]:
    cur = get_notification_prefs()
    wa = cur["whatsapp_enabled"] if whatsapp_enabled is None else whatsapp_enabled
    bp = cur["browser_push_enabled"] if browser_push_enabled is None else browser_push_enabled
    np = cur["notify_promotional"] if notify_promotional is None else notify_promotional
    with _conn() as c:
        c.execute(
            "UPDATE notification_prefs SET whatsapp_enabled = ?, browser_push_enabled = ?, notify_promotional = ? WHERE id = 1",
            (1 if wa else 0, 1 if bp else 0, 1 if np else 0),
        )
        c.commit()
    return get_notification_prefs()


async def create_notification(
    category: str,
    title: str,
    body: str,
    severity: str = "normal",
    dedupe_key: Optional[str] = None,
    send_whatsapp: bool = False,
) -> dict[str, Any]:
    with _conn() as c:
        if dedupe_key:
            existing = c.execute(
                "SELECT * FROM notifications WHERE dedupe_key = ?", (dedupe_key,)
            ).fetchone()
            if existing:
                return dict(existing)

        now = _now_iso()
        cur = c.execute(
            """
            INSERT INTO notifications (category, title, body, severity, is_read, dedupe_key, whatsapp_sent, created_at)
            VALUES (?, ?, ?, ?, 0, ?, 0, ?)
            """,
            (category, title, body, severity, dedupe_key, now),
        )
        c.commit()
        nid = cur.lastrowid

    wa_delivered = False
    prefs = get_notification_prefs()
    if send_whatsapp and prefs["whatsapp_enabled"]:
        try:
            await send_whatsapp_message("me", f"🔔 *{title}*\n{body}")
            wa_delivered = True
            with _conn() as c:
                c.execute("UPDATE notifications SET whatsapp_sent = 1 WHERE id = ?", (nid,))
                c.commit()
        except Exception:
            wa_delivered = False

    # Forward to registered Expo Mobile devices (privacy-aware: no sensitive preview unless enabled)
    try:
        from app.services.mobile_service import send_expo_push_notifications

        await send_expo_push_notifications(
            title=title,
            body=body,
            preview_enabled=False,
        )
    except Exception:
        pass

    with _conn() as c:
        row = c.execute("SELECT * FROM notifications WHERE id = ?", (nid,)).fetchone()
    res = dict(row)
    res["is_read"] = bool(res["is_read"])
    res["whatsapp_sent"] = wa_delivered or bool(res["whatsapp_sent"])
    return res


def list_notifications(limit: int = 40) -> dict[str, Any]:
    with _conn() as c:
        rows = c.execute(
            "SELECT * FROM notifications ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
        unread = c.execute(
            "SELECT COUNT(*) FROM notifications WHERE is_read = 0"
        ).fetchone()[0]
    items = []
    for r in rows:
        d = dict(r)
        d["is_read"] = bool(d["is_read"])
        d["whatsapp_sent"] = bool(d["whatsapp_sent"])
        items.append(d)
    return {"unread_count": unread, "notifications": items}


def mark_notification_read(notif_id: int) -> bool:
    with _conn() as c:
        cur = c.execute("UPDATE notifications SET is_read = 1 WHERE id = ?", (notif_id,))
        c.commit()
        return cur.rowcount > 0
