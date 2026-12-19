import asyncio
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional
from langchain_core.messages import HumanMessage, SystemMessage

from app.agents.graph import jarvis_graph
from app.agents.specialized import _extract_text
from app.core.config import BACKEND_DIR
from app.core.gemini_client import get_gemini_llm, is_gemini_configured
from app.services.whatsapp_bridge import send_whatsapp_document, send_whatsapp_message

WORKFORCE_DB_PATH = Path(BACKEND_DIR) / "jarvis_workforce.db"


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(str(WORKFORCE_DB_PATH), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_workforce_db() -> None:
    with _get_conn() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS workflow_runs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                goal TEXT NOT NULL,
                status TEXT NOT NULL,
                steps_json TEXT NOT NULL,
                logs_json TEXT NOT NULL,
                artifacts_json TEXT NOT NULL,
                current_step INTEGER NOT NULL DEFAULT 0,
                requires_approval INTEGER NOT NULL DEFAULT 0,
                approval_action TEXT,
                final_output TEXT,
                cancelled INTEGER NOT NULL DEFAULT 0,
                notify_whatsapp INTEGER NOT NULL DEFAULT 0,
                whatsapp_recipient TEXT DEFAULT 'me',
                scheduled_task_id INTEGER,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS scheduled_tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                goal TEXT NOT NULL,
                cron_expression TEXT NOT NULL,
                notify_whatsapp INTEGER NOT NULL DEFAULT 1,
                whatsapp_recipient TEXT DEFAULT 'me',
                enabled INTEGER NOT NULL DEFAULT 1,
                last_run_at TEXT,
                last_status TEXT,
                created_at TEXT NOT NULL
            )
            """
        )
        conn.commit()


init_workforce_db()


def _row_to_workflow(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "name": row["name"],
        "goal": row["goal"],
        "status": row["status"],
        "steps": json.loads(row["steps_json"]),
        "logs": json.loads(row["logs_json"]),
        "artifacts": json.loads(row["artifacts_json"]),
        "current_step": row["current_step"],
        "requires_approval": bool(row["requires_approval"]),
        "approval_action": row["approval_action"],
        "final_output": row["final_output"],
        "cancelled": bool(row["cancelled"]),
        "notify_whatsapp": bool(row["notify_whatsapp"]),
        "whatsapp_recipient": row["whatsapp_recipient"] or "me",
        "scheduled_task_id": row["scheduled_task_id"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def _save_workflow(wf: dict[str, Any]) -> None:
    wf["updated_at"] = _now_iso()
    with _get_conn() as conn:
        conn.execute(
            """
            UPDATE workflow_runs SET
                status = ?,
                steps_json = ?,
                logs_json = ?,
                artifacts_json = ?,
                current_step = ?,
                requires_approval = ?,
                approval_action = ?,
                final_output = ?,
                cancelled = ?,
                updated_at = ?
            WHERE id = ?
            """,
            (
                wf["status"],
                json.dumps(wf["steps"]),
                json.dumps(wf["logs"]),
                json.dumps(wf["artifacts"]),
                wf["current_step"],
                1 if wf["requires_approval"] else 0,
                wf["approval_action"],
                wf["final_output"],
                1 if wf["cancelled"] else 0,
                wf["updated_at"],
                wf["id"],
            ),
        )
        conn.commit()


def list_live_workflows() -> list[dict[str, Any]]:
    with _get_conn() as conn:
        rows = conn.execute("SELECT * FROM workflow_runs ORDER BY id DESC LIMIT 50").fetchall()
    return [_row_to_workflow(r) for r in rows]


def get_live_workflow(wf_id: int) -> Optional[dict[str, Any]]:
    with _get_conn() as conn:
        row = conn.execute("SELECT * FROM workflow_runs WHERE id = ?", (wf_id,)).fetchone()
    return _row_to_workflow(row) if row else None


def get_workforce_stats() -> dict[str, int]:
    with _get_conn() as conn:
        rows = conn.execute("SELECT status, COUNT(*) as cnt FROM workflow_runs GROUP BY status").fetchall()
        sched_cnt = conn.execute("SELECT COUNT(*) FROM scheduled_tasks WHERE enabled = 1").fetchone()[0]
    counts = {r["status"]: r["cnt"] for r in rows}
    return {
        "running": counts.get("running", 0),
        "awaiting_approval": counts.get("awaiting_approval", 0),
        "completed": counts.get("completed", 0),
        "failed": counts.get("failed", 0),
        "cancelled": counts.get("cancelled", 0),
        "scheduled_active": sched_cnt,
    }


async def plan_workflow_steps(goal: str) -> list[dict[str, Any]]:
    """Break a complex natural-language goal into verifiable sequential steps."""
    if not is_gemini_configured():
        return [
            {
                "step": 1,
                "agent": "general",
                "action": goal,
                "sensitive": False,
                "status": "pending",
                "output": None,
            }
        ]

    llm = get_gemini_llm(temperature=0.2)
    prompt = (
        "You are JARVIS Autonomous Task Planner. Break the user's goal into 2 to 4 concrete sequential steps.\n"
        "Return ONLY valid JSON array of objects, each with keys:\n"
        '- "step": integer (1, 2, ...)\n'
        '- "agent": one of ["research", "document", "study", "business", "email", "calendar", "general"]\n'
        '- "action": clear instruction for that agent\n'
        '- "sensitive": boolean (true ONLY if the step sends an email to an external person, deletes files, or makes a purchase; false for research, document generation, or summarizing)\n'
        "Note: Do NOT add a whatsapp step if WhatsApp delivery is handled automatically by the proactive notifier.\n"
    )
    resp = await llm.ainvoke([SystemMessage(content=prompt), HumanMessage(content=goal)])
    raw = _extract_text(resp.content).strip().strip("`")
    if raw.startswith("json"):
        raw = raw[4:].strip()
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, list) and parsed:
            steps = []
            for idx, item in enumerate(parsed, start=1):
                steps.append(
                    {
                        "step": idx,
                        "agent": str(item.get("agent", "general")).lower(),
                        "action": str(item.get("action", goal)),
                        "sensitive": bool(item.get("sensitive", False)),
                        "status": "pending",
                        "output": None,
                    }
                )
            return steps
    except Exception:
        pass

    return [
        {
            "step": 1,
            "agent": "general",
            "action": goal,
            "sensitive": False,
            "status": "pending",
            "output": None,
        }
    ]


async def create_workflow_run(
    name: str,
    goal: str,
    notify_whatsapp: bool = False,
    whatsapp_recipient: str = "me",
    scheduled_task_id: Optional[int] = None,
    start_async: bool = True,
) -> dict[str, Any]:
    steps = await plan_workflow_steps(goal)
    now = _now_iso()
    logs = [f"[{now}] Planned {len(steps)} step(s) for goal."]

    with _get_conn() as conn:
        cur = conn.execute(
            """
            INSERT INTO workflow_runs (
                name, goal, status, steps_json, logs_json, artifacts_json,
                current_step, requires_approval, approval_action, final_output,
                cancelled, notify_whatsapp, whatsapp_recipient, scheduled_task_id,
                created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                name or goal[:50],
                goal,
                "running",
                json.dumps(steps),
                json.dumps(logs),
                json.dumps([]),
                0,
                0,
                None,
                None,
                0,
                1 if notify_whatsapp else 0,
                whatsapp_recipient or "me",
                scheduled_task_id,
                now,
                now,
            ),
        )
        conn.commit()
        wf_id = cur.lastrowid

    wf = get_live_workflow(wf_id)
    assert wf is not None
    if start_async:
        asyncio.create_task(_execute_workflow(wf_id))
    return wf


async def _notify_whatsapp_completion(wf: dict[str, Any]) -> None:
    if not wf.get("notify_whatsapp"):
        return
    target = wf.get("whatsapp_recipient") or "me"
    summary_text = (wf.get("final_output") or "Task completed.")[:1200]
    header = f"🤖 *JARVIS Autonomous Report: {wf['name']}*\nStatus: {wf['status'].upper()}\n\n{summary_text}"

    try:
        await send_whatsapp_message(target, header)
        wf["logs"].append(f"[{_now_iso()}] Proactive WhatsApp summary sent to {target}.")
        for art in wf.get("artifacts", []):
            if art.get("filename"):
                await send_whatsapp_document(
                    to=target,
                    filename=art["filename"],
                    doc_type=art.get("doc_type", "pdf"),
                    caption=f"📎 {art.get('title') or art['filename']}",
                )
                wf["logs"].append(f"[{_now_iso()}] Proactive WhatsApp document sent: {art['filename']}.")
    except Exception as exc:
        wf["logs"].append(f"[{_now_iso()}] Proactive WhatsApp notification failed: {exc}")
    _save_workflow(wf)


async def _execute_workflow(wf_id: int, approved_step: Optional[int] = None) -> None:
    wf = get_live_workflow(wf_id)
    if not wf:
        return

    wf["status"] = "running"
    _save_workflow(wf)
    steps = wf["steps"]
    context_summary = ""

    for idx, step in enumerate(steps):
        # Reload cancellation flag from persistent DB
        fresh = get_live_workflow(wf_id)
        if fresh and fresh.get("cancelled"):
            fresh["status"] = "cancelled"
            fresh["logs"].append(f"[{_now_iso()}] Workflow cancelled by user.")
            _save_workflow(fresh)
            return

        if step["status"] == "completed":
            if step.get("output"):
                context_summary += f"\nStep {step['step']} ({step['agent']}): {step['output'][:600]}"
            continue

        wf["current_step"] = idx + 1

        if step.get("sensitive") and approved_step != step["step"]:
            wf["status"] = "awaiting_approval"
            wf["requires_approval"] = True
            wf["approval_action"] = f"Step {step['step']} ({step['agent']}): {step['action']}"
            wf["logs"].append(f"[{_now_iso()}] Paused for explicit user approval: {wf['approval_action']}")
            _save_workflow(wf)
            return

        step["status"] = "running"
        wf["logs"].append(f"[{_now_iso()}] Executing Step {step['step']} via {step['agent']} agent...")
        _save_workflow(wf)

        prompt_with_ctx = step["action"]
        if context_summary:
            prompt_with_ctx = f"{step['action']}\n\nContext from previous steps:{context_summary}"

        last_err = None
        for attempt in range(1, 3):
            try:
                res = await jarvis_graph.ainvoke(
                    {
                        "user_input": prompt_with_ctx,
                        "preferred_agent": step["agent"],
                        "selected_agent": step["agent"],
                        "history": [],
                        "response": "",
                        "artifacts": [],
                        "trace": [],
                    }
                )
                step["status"] = "completed"
                step["output"] = res["response"]
                if res.get("artifacts"):
                    wf["artifacts"].extend(res["artifacts"])
                context_summary += f"\nStep {step['step']} ({step['agent']}): {res['response'][:600]}"
                wf["logs"].append(f"[{_now_iso()}] Step {step['step']} verified and completed.")
                _save_workflow(wf)
                last_err = None
                break
            except Exception as exc:
                last_err = exc
                wf["logs"].append(f"[{_now_iso()}] Step {step['step']} attempt {attempt} failed: {exc}")
                _save_workflow(wf)
                await asyncio.sleep(1.5)

        if last_err is not None:
            step["status"] = "failed"
            step["output"] = str(last_err)
            wf["status"] = "failed"
            wf["final_output"] = f"Failed at Step {step['step']}: {last_err}"
            wf["logs"].append(f"[{_now_iso()}] Workflow stopped due to error.")
            _save_workflow(wf)
            await _notify_whatsapp_completion(wf)
            return

    wf["requires_approval"] = False
    wf["approval_action"] = None
    wf["status"] = "completed"
    wf["final_output"] = steps[-1].get("output") if steps else ""
    wf["logs"].append(f"[{_now_iso()}] All {len(steps)} step(s) completed and verified.")
    _save_workflow(wf)
    await _notify_whatsapp_completion(wf)


async def recover_interrupted_workflows() -> int:
    """Resume any workflows that were left 'running' when the backend restarted."""
    with _get_conn() as conn:
        rows = conn.execute("SELECT id FROM workflow_runs WHERE status = 'running' AND cancelled = 0").fetchall()
    resumed = 0
    for r in rows:
        wf = get_live_workflow(r["id"])
        if wf:
            wf["logs"].append(f"[{_now_iso()}] Recovered after backend restart; resuming...")
            _save_workflow(wf)
            asyncio.create_task(_execute_workflow(wf["id"]))
            resumed += 1
    return resumed


async def approve_workflow_step(wf_id: int) -> dict[str, Any]:
    wf = get_live_workflow(wf_id)
    if not wf:
        raise KeyError("Workflow not found")
    if wf["status"] != "awaiting_approval":
        return wf
    step_num = wf["current_step"]
    wf["requires_approval"] = False
    wf["approval_action"] = None
    wf["logs"].append(f"[{_now_iso()}] User approved Step {step_num}. Resuming...")
    _save_workflow(wf)
    asyncio.create_task(_execute_workflow(wf_id, approved_step=step_num))
    return wf


def cancel_workflow_run(wf_id: int) -> dict[str, Any]:
    wf = get_live_workflow(wf_id)
    if not wf:
        raise KeyError("Workflow not found")
    wf["cancelled"] = True
    wf["status"] = "cancelled"
    wf["requires_approval"] = False
    wf["logs"].append(f"[{_now_iso()}] Cancellation requested.")
    _save_workflow(wf)
    return wf
