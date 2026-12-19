import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from app.core.config import BACKEND_DIR

LOCAL_DB_PATH = Path(BACKEND_DIR) / "jarvis_local.db"


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _conn() -> sqlite3.Connection:
    c = sqlite3.connect(str(LOCAL_DB_PATH), check_same_thread=False)
    c.row_factory = sqlite3.Row
    return c


def check_sqlite_health() -> dict[str, Any]:
    """Verify real Local SQLite connectivity with SELECT 1."""
    try:
        with _conn() as c:
            c.execute("SELECT 1").fetchone()
        return {
            "status": "connected",
            "engine": "Local SQLite",
            "detail": f"Local SQLite verified ({LOCAL_DB_PATH.name})",
        }
    except Exception as exc:
        return {
            "status": "disconnected",
            "engine": "Local SQLite",
            "detail": str(exc),
        }


def init_local_store() -> None:
    with _conn() as c:
        c.execute(
            """
            CREATE TABLE IF NOT EXISTS local_users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                email TEXT UNIQUE NOT NULL,
                full_name TEXT NOT NULL,
                password_hash TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        c.execute(
            """
            CREATE TABLE IF NOT EXISTS local_tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                title TEXT NOT NULL,
                description TEXT,
                status TEXT NOT NULL DEFAULT 'pending',
                priority TEXT NOT NULL DEFAULT 'medium',
                due_date TEXT,
                created_at TEXT NOT NULL
            )
            """
        )
        c.execute(
            """
            CREATE TABLE IF NOT EXISTS local_reminders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                title TEXT NOT NULL,
                remind_at TEXT NOT NULL,
                channel TEXT NOT NULL DEFAULT 'dashboard',
                recipient TEXT,
                sent INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL
            )
            """
        )
        c.execute(
            """
            CREATE TABLE IF NOT EXISTS local_calendar_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                title TEXT NOT NULL,
                description TEXT,
                start_time TEXT NOT NULL,
                end_time TEXT,
                location TEXT,
                created_at TEXT NOT NULL
            )
            """
        )
        c.execute(
            """
            CREATE TABLE IF NOT EXISTS local_conversations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                title TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        c.execute(
            """
            CREATE TABLE IF NOT EXISTS local_messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                conversation_id INTEGER NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                agent_used TEXT,
                created_at TEXT NOT NULL
            )
            """
        )
        c.commit()


init_local_store()


def check_sqlite_health() -> dict[str, Any]:
    """Verify real Local SQLite connectivity with SELECT 1."""
    try:
        with _conn() as c:
            c.execute("SELECT 1").fetchone()
        return {
            "status": "connected",
            "engine": "Local SQLite",
            "detail": f"Local SQLite verified ({LOCAL_DB_PATH.name})",
        }
    except Exception as exc:
        return {
            "status": "disconnected",
            "engine": "Local SQLite",
            "detail": str(exc),
        }


# --- Users ---
def local_get_user_by_email(email: str) -> Optional[dict[str, Any]]:
    with _conn() as c:
        row = c.execute("SELECT * FROM local_users WHERE email = ?", (email.lower(),)).fetchone()
    return dict(row) if row else None


def local_create_user(email: str, full_name: str, password_hash: str) -> dict[str, Any]:
    now = _now_iso()
    with _conn() as c:
        cur = c.execute(
            "INSERT INTO local_users (email, full_name, password_hash, created_at) VALUES (?, ?, ?, ?)",
            (email.lower(), full_name, password_hash, now),
        )
        c.commit()
        uid = cur.lastrowid
    return {"id": uid, "email": email.lower(), "full_name": full_name}


# --- Tasks ---
def local_list_tasks(user_id: Optional[int] = None) -> list[dict[str, Any]]:
    with _conn() as c:
        if user_id is not None:
            rows = c.execute(
                "SELECT * FROM local_tasks WHERE user_id = ? OR user_id IS NULL ORDER BY id DESC",
                (user_id,),
            ).fetchall()
        else:
            rows = c.execute("SELECT * FROM local_tasks WHERE user_id IS NULL ORDER BY id DESC").fetchall()
    return [dict(r) for r in rows]


def local_create_task(
    title: str, priority: str = "medium", description: Optional[str] = None, due_date: Optional[str] = None, user_id: Optional[int] = None
) -> dict[str, Any]:
    now = _now_iso()
    with _conn() as c:
        cur = c.execute(
            "INSERT INTO local_tasks (user_id, title, description, status, priority, due_date, created_at) VALUES (?, ?, ?, 'pending', ?, ?, ?)",
            (user_id, title, description, priority, due_date, now),
        )
        c.commit()
        tid = cur.lastrowid
    return {"id": tid, "title": title, "status": "pending", "priority": priority}


def local_update_task(task_id: int, status: Optional[str] = None, title: Optional[str] = None) -> Optional[dict[str, Any]]:
    with _conn() as c:
        row = c.execute("SELECT * FROM local_tasks WHERE id = ?", (task_id,)).fetchone()
        if not row:
            return None
        new_status = status or row["status"]
        new_title = title or row["title"]
        c.execute("UPDATE local_tasks SET status = ?, title = ? WHERE id = ?", (new_status, new_title, task_id))
        c.commit()
    return {"id": task_id, "status": new_status, "title": new_title}


def local_delete_task(task_id: int) -> bool:
    with _conn() as c:
        cur = c.execute("DELETE FROM local_tasks WHERE id = ?", (task_id,))
        c.commit()
        return cur.rowcount > 0


# --- Reminders ---
def local_list_reminders(user_id: Optional[int] = None) -> list[dict[str, Any]]:
    with _conn() as c:
        rows = c.execute("SELECT * FROM local_reminders ORDER BY remind_at ASC").fetchall()
    return [
        {
            "id": r["id"],
            "title": r["title"],
            "remind_at": r["remind_at"],
            "channel": r["channel"],
            "sent": bool(r["sent"]),
        }
        for r in rows
    ]


def local_create_reminder(
    title: str, remind_at: str, channel: str = "dashboard", recipient: Optional[str] = None, user_id: Optional[int] = None
) -> dict[str, Any]:
    now = _now_iso()
    with _conn() as c:
        cur = c.execute(
            "INSERT INTO local_reminders (user_id, title, remind_at, channel, recipient, sent, created_at) VALUES (?, ?, ?, ?, ?, 0, ?)",
            (user_id, title, remind_at, channel, recipient, now),
        )
        c.commit()
        rid = cur.lastrowid
    return {"id": rid, "title": title, "remind_at": remind_at, "sent": False}


def local_complete_reminder(reminder_id: int) -> Optional[dict[str, Any]]:
    with _conn() as c:
        row = c.execute("SELECT * FROM local_reminders WHERE id = ?", (reminder_id,)).fetchone()
        if not row:
            return None
        c.execute("UPDATE local_reminders SET sent = 1 WHERE id = ?", (reminder_id,))
        c.commit()
    return {"id": reminder_id, "title": row["title"], "sent": True}


# --- Calendar Events ---
def local_list_events() -> list[dict[str, Any]]:
    with _conn() as c:
        rows = c.execute("SELECT * FROM local_calendar_events ORDER BY start_time ASC").fetchall()
    return [dict(r) for r in rows]


def local_create_event(
    title: str, start_time: str, description: Optional[str] = None, end_time: Optional[str] = None, location: Optional[str] = None, user_id: Optional[int] = None
) -> dict[str, Any]:
    now = _now_iso()
    with _conn() as c:
        cur = c.execute(
            "INSERT INTO local_calendar_events (user_id, title, description, start_time, end_time, location, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (user_id, title, description, start_time, end_time, location, now),
        )
        c.commit()
        eid = cur.lastrowid
    return {"id": eid, "title": title, "start_time": start_time}


# --- Conversations & Messages ---
def local_append_turn(conversation_id: Optional[int], user_msg: str, assistant_msg: str, agent_used: str) -> int:
    now = _now_iso()
    with _conn() as c:
        if conversation_id is None:
            cur = c.execute(
                "INSERT INTO local_conversations (title, created_at, updated_at) VALUES (?, ?, ?)",
                (user_msg[:60], now, now),
            )
            conversation_id = cur.lastrowid
        else:
            c.execute("UPDATE local_conversations SET updated_at = ? WHERE id = ?", (now, conversation_id))
        c.execute(
            "INSERT INTO local_messages (conversation_id, role, content, created_at) VALUES (?, 'user', ?, ?)",
            (conversation_id, user_msg, now),
        )
        c.execute(
            "INSERT INTO local_messages (conversation_id, role, content, agent_used, created_at) VALUES (?, 'assistant', ?, ?, ?)",
            (conversation_id, assistant_msg, agent_used, now),
        )
        c.commit()
    return int(conversation_id)


def local_get_history(conversation_id: int, limit: int = 12) -> list[dict[str, str]]:
    with _conn() as c:
        rows = c.execute(
            "SELECT role, content FROM local_messages WHERE conversation_id = ? ORDER BY id ASC LIMIT ?",
            (conversation_id, limit),
        ).fetchall()
    return [{"role": r["role"], "content": r["content"]} for r in rows]
