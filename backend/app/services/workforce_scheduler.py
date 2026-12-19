import json
from datetime import datetime
from typing import Any, Optional
from zoneinfo import ZoneInfo
from apscheduler.jobstores.sqlalchemy import SQLAlchemyJobStore
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.date import DateTrigger
from langchain_core.messages import HumanMessage, SystemMessage

from app.agents.specialized import _extract_text
from app.core.config import BACKEND_DIR
from app.core.gemini_client import get_gemini_llm, is_gemini_configured
from app.services.autonomous_engine import (
    _get_conn,
    _now_iso,
    create_workflow_run,
    recover_interrupted_workflows,
)

SCHEDULER_TZ = "Asia/Karachi"
SCHEDULER_DB_URL = f"sqlite:///{(BACKEND_DIR / 'jarvis_scheduler.db').as_posix()}"

scheduler = AsyncIOScheduler(
    jobstores={"default": SQLAlchemyJobStore(url=SCHEDULER_DB_URL)},
    job_defaults={"coalesce": True, "max_instances": 1, "misfire_grace_time": 300},
    timezone=SCHEDULER_TZ,
)


async def execute_scheduled_task_job(task_id: int) -> None:
    """Callback executed by APScheduler on cron trigger or manual Run Now."""
    with _get_conn() as conn:
        row = conn.execute("SELECT * FROM scheduled_tasks WHERE id = ?", (task_id,)).fetchone()
    if not row or not row["enabled"]:
        return

    now = _now_iso()
    with _get_conn() as conn:
        conn.execute(
            "UPDATE scheduled_tasks SET last_run_at = ?, last_status = ? WHERE id = ?",
            (now, "triggered", task_id),
        )
        conn.commit()

    await create_workflow_run(
        name=row["name"],
        goal=row["goal"],
        notify_whatsapp=bool(row["notify_whatsapp"]),
        whatsapp_recipient=row["whatsapp_recipient"] or "me",
        scheduled_task_id=task_id,
        start_async=True,
    )


async def parse_natural_schedule(instruction: str) -> dict[str, Any]:
    """Convert natural language (e.g. 'Every morning at 8 AM...') into a cron schedule + goal."""
    if not is_gemini_configured():
        return {
            "name": instruction[:45],
            "cron_expression": "0 8 * * *",
            "goal": instruction,
            "notify_whatsapp": "whatsapp" in instruction.lower(),
        }

    llm = get_gemini_llm(temperature=0.1)
    prompt = (
        "Extract a recurring schedule from the user's instruction as JSON with keys:\n"
        '- "name": short task name (string)\n'
        '- "cron_expression": standard 5-field cron (e.g. "0 8 * * *" for 8 AM daily, "*/30 * * * *" for every 30 min)\n'
        '- "goal": the full task goal to execute each time (string)\n'
        '- "notify_whatsapp": boolean (true if user mentions sending/notifying on WhatsApp)\n'
        "Return ONLY valid JSON."
    )
    resp = await llm.ainvoke([SystemMessage(content=prompt), HumanMessage(content=instruction)])
    raw = _extract_text(resp.content).strip().strip("`")
    if raw.startswith("json"):
        raw = raw[4:].strip()
    try:
        data = json.loads(raw)
        return {
            "name": str(data.get("name") or instruction[:45]),
            "cron_expression": str(data.get("cron_expression") or "0 8 * * *"),
            "goal": str(data.get("goal") or instruction),
            "notify_whatsapp": bool(data.get("notify_whatsapp", False)),
        }
    except Exception:
        return {
            "name": instruction[:45],
            "cron_expression": "0 8 * * *",
            "goal": instruction,
            "notify_whatsapp": "whatsapp" in instruction.lower(),
        }


def list_scheduled_tasks() -> list[dict[str, Any]]:
    with _get_conn() as conn:
        rows = conn.execute("SELECT * FROM scheduled_tasks ORDER BY id DESC").fetchall()
    result = []
    for r in rows:
        job = scheduler.get_job(f"jarvis_task_{r['id']}") if scheduler.running else None
        result.append(
            {
                "id": r["id"],
                "name": r["name"],
                "goal": r["goal"],
                "cron_expression": r["cron_expression"],
                "notify_whatsapp": bool(r["notify_whatsapp"]),
                "whatsapp_recipient": r["whatsapp_recipient"],
                "enabled": bool(r["enabled"]),
                "last_run_at": r["last_run_at"],
                "last_status": r["last_status"],
                "next_run_at": job.next_run_time.isoformat() if job and job.next_run_time else None,
                "created_at": r["created_at"],
            }
        )
    return result


def create_scheduled_task(
    name: str,
    goal: str,
    cron_expression: Optional[str] = None,
    run_at: Optional[str] = None,
    notify_whatsapp: bool = True,
    whatsapp_recipient: str = "me",
) -> dict[str, Any]:
    if run_at:
        dt = datetime.fromisoformat(run_at.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=ZoneInfo(SCHEDULER_TZ))
        trigger = DateTrigger(run_date=dt, timezone=SCHEDULER_TZ)
        label = f"once:{dt.astimezone(ZoneInfo(SCHEDULER_TZ)).strftime('%Y-%m-%d %H:%M')}"
    elif cron_expression:
        trigger = CronTrigger.from_crontab(cron_expression, timezone=SCHEDULER_TZ)
        label = cron_expression
    else:
        raise ValueError("Provide either cron_expression or run_at.")

    now = _now_iso()
    with _get_conn() as conn:
        cur = conn.execute(
            """
            INSERT INTO scheduled_tasks (
                name, goal, cron_expression, notify_whatsapp, whatsapp_recipient, enabled, created_at
            ) VALUES (?, ?, ?, ?, ?, 1, ?)
            """,
            (name, goal, label, 1 if notify_whatsapp else 0, whatsapp_recipient or "me", now),
        )
        conn.commit()
        task_id = cur.lastrowid

    scheduler.add_job(
        execute_scheduled_task_job,
        trigger=trigger,
        args=[task_id],
        id=f"jarvis_task_{task_id}",
        replace_existing=True,
    )
    return [t for t in list_scheduled_tasks() if t["id"] == task_id][0]


def toggle_scheduled_task(task_id: int, enabled: bool) -> dict[str, Any]:
    with _get_conn() as conn:
        row = conn.execute("SELECT * FROM scheduled_tasks WHERE id = ?", (task_id,)).fetchone()
        if not row:
            raise KeyError("Scheduled task not found")
        conn.execute("UPDATE scheduled_tasks SET enabled = ? WHERE id = ?", (1 if enabled else 0, task_id))
        conn.commit()

    job_id = f"jarvis_task_{task_id}"
    if enabled:
        if row["cron_expression"].startswith("once:"):
            raise ValueError("One-time schedules cannot be resumed after expiry; create a new schedule.")
        scheduler.add_job(
            execute_scheduled_task_job,
            trigger=CronTrigger.from_crontab(row["cron_expression"], timezone=SCHEDULER_TZ),
            args=[task_id],
            id=job_id,
            replace_existing=True,
        )
    else:
        if scheduler.get_job(job_id):
            scheduler.remove_job(job_id)

    return [t for t in list_scheduled_tasks() if t["id"] == task_id][0]


def delete_scheduled_task(task_id: int) -> None:
    job_id = f"jarvis_task_{task_id}"
    if scheduler.get_job(job_id):
        scheduler.remove_job(job_id)
    with _get_conn() as conn:
        conn.execute("DELETE FROM scheduled_tasks WHERE id = ?", (task_id,))
        conn.commit()


async def start_workforce_scheduler() -> None:
    from apscheduler.triggers.interval import IntervalTrigger
    from app.services.email_monitor import poll_gmail_inbox_once

    if not scheduler.running:
        scheduler.start()
    scheduler.add_job(
        poll_gmail_inbox_once,
        trigger=IntervalTrigger(minutes=2),
        id="jarvis_gmail_monitor",
        replace_existing=True,
    )
    await recover_interrupted_workflows()


def stop_workforce_scheduler() -> None:
    if scheduler.running:
        scheduler.shutdown(wait=False)


def get_scheduler_health() -> dict[str, Any]:
    jobs = scheduler.get_jobs() if scheduler.running else []
    return {
        "status": "running" if scheduler.running else "stopped",
        "store": "sqlite (persistent)",
        "timezone": SCHEDULER_TZ,
        "active_jobs": len(jobs),
    }
