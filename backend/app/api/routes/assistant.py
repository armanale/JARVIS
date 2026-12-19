import asyncio
from datetime import datetime
from typing import Optional
from zoneinfo import ZoneInfo
from fastapi import APIRouter, HTTPException
from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.agents.specialized import _extract_text
from app.core.database import AsyncSessionLocal
from app.core.gemini_client import get_gemini_llm, is_gemini_configured
from app.models.entities import CalendarEvent, Reminder, TodoTask
from app.services.local_store import (
    local_complete_reminder,
    local_create_reminder,
    local_create_task,
    local_delete_task,
    local_list_events,
    local_list_reminders,
    local_list_tasks,
    local_update_task,
)
from app.services.autonomous_engine import (
    approve_workflow_step,
    cancel_workflow_run,
    create_workflow_run,
    get_live_workflow,
    get_workforce_stats,
    list_live_workflows,
)
from app.services.workforce_scheduler import (
    create_scheduled_task,
    delete_scheduled_task,
    execute_scheduled_task_job,
    list_scheduled_tasks,
    parse_natural_schedule,
    toggle_scheduled_task,
)

router = APIRouter(prefix="/api", tags=["Personal Assistant & Automation"])


class TaskCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = None
    priority: str = Field(default="medium", pattern="^(low|medium|high)$")
    due_date: Optional[datetime] = None


class TaskUpdate(BaseModel):
    status: Optional[str] = Field(default=None, pattern="^(pending|in_progress|completed)$")
    title: Optional[str] = None


class ReminderCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=255)
    remind_at: datetime
    channel: str = Field(default="dashboard", pattern="^(dashboard|whatsapp)$")
    recipient: Optional[str] = None


class WorkflowCreateRequest(BaseModel):
    name: Optional[str] = None
    goal: str = Field(..., min_length=3)
    notify_whatsapp: bool = False
    whatsapp_recipient: str = "me"


class ScheduleCreateRequest(BaseModel):
    natural_instruction: Optional[str] = None
    name: Optional[str] = None
    goal: Optional[str] = None
    cron_expression: Optional[str] = None
    run_at: Optional[str] = None
    notify_whatsapp: bool = True
    whatsapp_recipient: str = "me"


class ScheduleToggleRequest(BaseModel):
    enabled: bool


# --- Tasks ---
@router.get("/tasks")
async def list_tasks():
    try:
        async with AsyncSessionLocal() as db:
            rows = (await db.execute(select(TodoTask).order_by(TodoTask.created_at.desc()))).scalars().all()
            return {
                "database_connected": True,
                "storage": "postgresql",
                "tasks": [
                    {
                        "id": t.id,
                        "title": t.title,
                        "description": t.description,
                        "status": t.status,
                        "priority": t.priority,
                        "due_date": t.due_date.isoformat() if t.due_date else None,
                        "created_at": t.created_at.isoformat(),
                    }
                    for t in rows
                ],
            }
    except Exception:
        return {
            "database_connected": False,
            "storage": "sqlite_local",
            "tasks": local_list_tasks(),
        }


@router.post("/tasks")
async def create_task(payload: TaskCreate):
    try:
        async with AsyncSessionLocal() as db:
            task = TodoTask(**payload.model_dump())
            db.add(task)
            await db.commit()
            await db.refresh(task)
            return {"id": task.id, "title": task.title, "status": task.status, "priority": task.priority, "storage": "postgresql"}
    except Exception:
        res = local_create_task(
            title=payload.title,
            priority=payload.priority,
            description=payload.description,
            due_date=payload.due_date.isoformat() if payload.due_date else None,
        )
        res["storage"] = "sqlite_local"
        return res


@router.patch("/tasks/{task_id}")
async def update_task(task_id: int, payload: TaskUpdate):
    try:
        async with AsyncSessionLocal() as db:
            task = (await db.execute(select(TodoTask).where(TodoTask.id == task_id))).scalar_one_or_none()
            if not task:
                raise HTTPException(status_code=404, detail="Task not found")
            if payload.status:
                task.status = payload.status
            if payload.title:
                task.title = payload.title
            await db.commit()
            return {"id": task.id, "status": task.status, "title": task.title}
    except HTTPException:
        raise
    except Exception:
        updated = local_update_task(task_id, payload.status, payload.title)
        if not updated:
            raise HTTPException(status_code=404, detail="Task not found")
        return updated


@router.delete("/tasks/{task_id}")
async def delete_task(task_id: int):
    try:
        async with AsyncSessionLocal() as db:
            task = (await db.execute(select(TodoTask).where(TodoTask.id == task_id))).scalar_one_or_none()
            if not task:
                raise HTTPException(status_code=404, detail="Task not found")
            await db.delete(task)
            await db.commit()
            return {"deleted": True, "id": task_id}
    except HTTPException:
        raise
    except Exception:
        if not local_delete_task(task_id):
            raise HTTPException(status_code=404, detail="Task not found")
        return {"deleted": True, "id": task_id}


# --- Reminders ---
@router.get("/reminders")
async def list_reminders():
    try:
        async with AsyncSessionLocal() as db:
            rows = (await db.execute(select(Reminder).order_by(Reminder.remind_at.asc()))).scalars().all()
            return {
                "database_connected": True,
                "storage": "postgresql",
                "reminders": [
                    {
                        "id": r.id,
                        "title": r.title,
                        "remind_at": r.remind_at.isoformat(),
                        "channel": r.channel,
                        "sent": r.sent,
                    }
                    for r in rows
                ],
            }
    except Exception:
        return {
            "database_connected": False,
            "storage": "sqlite_local",
            "reminders": local_list_reminders(),
        }


@router.post("/reminders")
async def create_reminder(payload: ReminderCreate):
    try:
        async with AsyncSessionLocal() as db:
            rem = Reminder(**payload.model_dump())
            db.add(rem)
            await db.commit()
            await db.refresh(rem)
            return {"id": rem.id, "title": rem.title, "remind_at": rem.remind_at.isoformat(), "sent": rem.sent, "storage": "postgresql"}
    except Exception:
        res = local_create_reminder(
            title=payload.title,
            remind_at=payload.remind_at.isoformat(),
            channel=payload.channel,
            recipient=payload.recipient,
        )
        res["storage"] = "sqlite_local"
        return res


@router.patch("/reminders/{reminder_id}/complete")
async def complete_reminder(reminder_id: int):
    try:
        async with AsyncSessionLocal() as db:
            rem = (await db.execute(select(Reminder).where(Reminder.id == reminder_id))).scalar_one_or_none()
            if not rem:
                raise HTTPException(status_code=404, detail="Reminder not found")
            rem.sent = True
            await db.commit()
            return {"id": rem.id, "title": rem.title, "sent": rem.sent}
    except HTTPException:
        raise
    except Exception:
        updated = local_complete_reminder(reminder_id)
        if not updated:
            raise HTTPException(status_code=404, detail="Reminder not found")
        return updated


def _fmt_pkt(val) -> str:
    tz = ZoneInfo("Asia/Karachi")
    if isinstance(val, datetime):
        dt = val if val.tzinfo else val.replace(tzinfo=tz)
        return dt.astimezone(tz).strftime("%Y-%m-%d %H:%M PKT")
    try:
        dt = datetime.fromisoformat(str(val).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=tz)
        return dt.astimezone(tz).strftime("%Y-%m-%d %H:%M PKT")
    except Exception:
        return str(val)


# --- Daily Summary ---
@router.get("/assistant/daily-summary")
async def daily_summary():
    now_pkt = datetime.now(ZoneInfo("Asia/Karachi"))
    tasks_info: list[str] = []
    reminders_info: list[str] = []
    events_info: list[str] = []
    db_ok = True
    storage = "postgresql"

    try:
        async with AsyncSessionLocal() as db:
            tasks = (await db.execute(select(TodoTask).where(TodoTask.status != "completed"))).scalars().all()
            rems = (await db.execute(select(Reminder).where(Reminder.sent == False))).scalars().all()  # noqa: E712
            evs = (await db.execute(select(CalendarEvent).order_by(CalendarEvent.start_time.asc()))).scalars().all()
            tasks_info = [
                f"- [{t.priority}] {t.title} ({t.status})"
                + (f" — due {_fmt_pkt(t.due_date)}" if t.due_date else "")
                for t in tasks
            ]
            reminders_info = [f"- {r.title} (at {_fmt_pkt(r.remind_at)})" for r in rems]
            events_info = [f"- {e.title} (at {_fmt_pkt(e.start_time)})" for e in evs]
    except Exception:
        db_ok = False
        storage = "sqlite_local"
        local_tasks = [t for t in local_list_tasks() if t["status"] != "completed"]
        local_rems = [r for r in local_list_reminders() if not r["sent"]]
        local_evs = local_list_events()
        tasks_info = [
            f"- [{t['priority']}] {t['title']} ({t['status']})"
            + (f" — due {_fmt_pkt(t['due_date'])}" if t.get("due_date") else "")
            for t in local_tasks
        ]
        reminders_info = [f"- {r['title']} (at {_fmt_pkt(r['remind_at'])})" for r in local_rems]
        events_info = [f"- {e['title']} (at {_fmt_pkt(e['start_time'])})" for e in local_evs]

    if not is_gemini_configured():
        return {
            "database_connected": db_ok,
            "storage": storage,
            "current_time_pkt": now_pkt.isoformat(),
            "summary": "Gemini API is not configured. Set GEMINI_API_KEY in .env to generate AI daily briefings.",
            "open_tasks_count": len(tasks_info),
            "pending_reminders_count": len(reminders_info),
            "events_count": len(events_info),
        }

    if not tasks_info and not reminders_info and not events_info:
        context = "No open tasks, pending reminders, or calendar events are currently stored."
    else:
        sections = []
        sections.append("Open Tasks:\n" + ("\n".join(tasks_info) if tasks_info else "None"))
        sections.append("Pending Reminders:\n" + ("\n".join(reminders_info) if reminders_info else "None"))
        sections.append("Calendar Events:\n" + ("\n".join(events_info) if events_info else "None"))
        context = "\n\n".join(sections)

    llm = get_gemini_llm(temperature=0.2)
    resp = await llm.ainvoke(
        [
            SystemMessage(
                content=(
                    "You are JARVIS. Provide a concise Daily Executive Briefing using ONLY the exact date/time "
                    "and stored records provided below. Do NOT invent tasks, reminders, events, or system errors. "
                    "If no records exist, state that clearly."
                )
            ),
            HumanMessage(
                content=(
                    f"Current Date & Time (Asia/Karachi): {now_pkt.strftime('%Y-%m-%d %H:%M %Z')}\n"
                    f"Storage Backend: {storage}\n\n{context}"
                )
            ),
        ]
    )
    return {
        "database_connected": db_ok,
        "storage": storage,
        "current_time_pkt": now_pkt.isoformat(),
        "summary": _extract_text(resp.content),
        "open_tasks_count": len(tasks_info),
        "pending_reminders_count": len(reminders_info),
        "events_count": len(events_info),
    }


# --- Autonomous Multi-Step Workflows ---
@router.get("/workflows")
async def list_workflows():
    return {"workflows": list_live_workflows(), "stats": get_workforce_stats()}


@router.post("/workflows/plan")
async def plan_and_start_workflow(payload: WorkflowCreateRequest):
    wf = await create_workflow_run(
        name=payload.name or payload.goal[:50],
        goal=payload.goal,
        notify_whatsapp=payload.notify_whatsapp,
        whatsapp_recipient=payload.whatsapp_recipient,
    )
    return wf


@router.get("/workflows/{wf_id}")
async def get_workflow(wf_id: int):
    wf = get_live_workflow(wf_id)
    if not wf:
        raise HTTPException(status_code=404, detail="Workflow not found")
    return wf


@router.post("/workflows/{wf_id}/approve")
async def approve_workflow(wf_id: int):
    try:
        return await approve_workflow_step(wf_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="Workflow not found")


@router.post("/workflows/{wf_id}/cancel")
async def cancel_workflow(wf_id: int):
    try:
        return cancel_workflow_run(wf_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="Workflow not found")


# --- Persistent Scheduled & Recurring Tasks ---
@router.get("/schedules")
async def get_schedules():
    return {"schedules": list_scheduled_tasks()}


@router.post("/schedules")
async def create_schedule(payload: ScheduleCreateRequest):
    if payload.run_at and payload.goal:
        try:
            return create_scheduled_task(
                name=payload.name or payload.goal[:50],
                goal=payload.goal,
                run_at=payload.run_at,
                notify_whatsapp=payload.notify_whatsapp,
                whatsapp_recipient=payload.whatsapp_recipient,
            )
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Invalid run_at schedule: {exc}")

    if payload.natural_instruction and not (payload.goal and payload.cron_expression):
        parsed = await parse_natural_schedule(payload.natural_instruction)
        name = payload.name or parsed["name"]
        goal = payload.goal or parsed["goal"]
        cron_expr = payload.cron_expression or parsed["cron_expression"]
        notify_wa = payload.notify_whatsapp or parsed["notify_whatsapp"]
    else:
        if not payload.goal or not payload.cron_expression:
            raise HTTPException(
                status_code=400,
                detail="Provide natural_instruction, run_at + goal, or goal + cron_expression.",
            )
        name = payload.name or payload.goal[:50]
        goal = payload.goal
        cron_expr = payload.cron_expression
        notify_wa = payload.notify_whatsapp

    try:
        return create_scheduled_task(
            name=name,
            goal=goal,
            cron_expression=cron_expr,
            notify_whatsapp=notify_wa,
            whatsapp_recipient=payload.whatsapp_recipient,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Invalid cron schedule: {exc}")


@router.post("/schedules/{task_id}/run-now")
async def run_schedule_now(task_id: int):
    asyncio.create_task(execute_scheduled_task_job(task_id))
    return {"triggered": True, "task_id": task_id}


@router.patch("/schedules/{task_id}")
async def patch_schedule(task_id: int, payload: ScheduleToggleRequest):
    try:
        return toggle_scheduled_task(task_id, payload.enabled)
    except KeyError:
        raise HTTPException(status_code=404, detail="Scheduled task not found")


@router.delete("/schedules/{task_id}")
async def remove_schedule(task_id: int):
    delete_scheduled_task(task_id)
    return {"deleted": True, "task_id": task_id}
