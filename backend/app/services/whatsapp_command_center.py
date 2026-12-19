import json
import re
import sqlite3
from datetime import datetime, timezone
from typing import Any, Optional
from langchain_core.messages import HumanMessage, SystemMessage

from app.agents.graph import jarvis_graph
from app.agents.specialized import _extract_text
from app.core.gemini_client import get_gemini_llm, is_gemini_configured
from app.services.autonomous_engine import (
    approve_workflow_step,
    cancel_workflow_run,
    create_workflow_run,
    get_live_workflow,
    list_live_workflows,
)
from app.services.email_monitor import (
    cancel_pending_email_approval,
    create_pending_email_approval,
    execute_approved_email,
    list_pending_email_approvals,
)
from app.services.gmail_oauth_service import list_gmail_messages, load_gmail_credentials
from app.services.local_store import LOCAL_DB_PATH, local_list_tasks
from app.services.mobile_service import save_whatsapp_summary
from app.services.notification_service import create_notification

EMAIL_RE = re.compile(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}")


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _conn() -> sqlite3.Connection:
    c = sqlite3.connect(str(LOCAL_DB_PATH), check_same_thread=False)
    c.row_factory = sqlite3.Row
    return c


def init_wa_tables() -> None:
    with _conn() as c:
        c.execute(
            """
            CREATE TABLE IF NOT EXISTS wa_command_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                sender_jid TEXT NOT NULL,
                command_text TEXT NOT NULL,
                intent TEXT NOT NULL,
                reply_text TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        c.execute(
            """
            CREATE TABLE IF NOT EXISTS wa_contact_messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                contact_jid TEXT NOT NULL,
                contact_name TEXT,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        c.commit()


init_wa_tables()


def log_wa_command(sender_jid: str, command_text: str, intent: str, reply_text: str) -> None:
    with _conn() as c:
        c.execute(
            "INSERT INTO wa_command_history (sender_jid, command_text, intent, reply_text, created_at) VALUES (?, ?, ?, ?, ?)",
            (sender_jid, command_text, intent, reply_text, _now_iso()),
        )
        c.commit()


def list_wa_command_history(limit: int = 30) -> list[dict[str, Any]]:
    with _conn() as c:
        rows = c.execute(
            "SELECT * FROM wa_command_history ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
    return [dict(r) for r in rows]


def _append_contact_msg(jid: str, name: str, role: str, content: str) -> None:
    with _conn() as c:
        c.execute(
            "INSERT INTO wa_contact_messages (contact_jid, contact_name, role, content, created_at) VALUES (?, ?, ?, ?, ?)",
            (jid, name, role, content, _now_iso()),
        )
        c.commit()


def _get_contact_history(jid: str, limit: int = 8) -> list[dict[str, str]]:
    with _conn() as c:
        rows = c.execute(
            "SELECT role, content FROM wa_contact_messages WHERE contact_jid = ? ORDER BY id DESC LIMIT ?",
            (jid, limit),
        ).fetchall()
    return [{"role": r["role"], "content": r["content"]} for r in reversed(rows)]


async def handle_owner_command(from_jid: str, text: str) -> dict[str, Any]:
    """Process Arman's privileged personal WhatsApp commands."""
    clean = text.strip()
    upper = clean.upper()

    # 1. Interactive confirmation shortcuts: SEND, CANCEL, BCC, INDIVIDUAL, COMMON, STATUS, RESUME
    if upper == "SEND" or upper.startswith("SEND "):
        parts = clean.split(maxsplit=1)
        target_op = parts[1].strip().upper() if len(parts) > 1 else None
        pending = [a for a in list_pending_email_approvals() if a["status"] == "pending"]
        op = next((a for a in pending if a["op_id"] == target_op), pending[0] if pending else None)
        if not op:
            reply = "No pending email approval found to send."
            log_wa_command(from_jid, clean, "email_send_none", reply)
            return {"reply": reply, "agent_used": "email_approval", "artifact": None}
        try:
            res = await execute_approved_email(op["op_id"])
            if res.get("already_sent"):
                reply = f"Operation {op['op_id']} was already sent earlier (duplicate send prevented)."
            else:
                r = res["result"]
                ids = ", ".join(s.get("message_id", "") for s in r.get("successful", []))
                reply = (
                    f"Email sending completed (ID: {op['op_id']}).\n"
                    f"Successful: {r['successful_count']}\n"
                    f"Failed: {r['failed_count']}"
                    + (f"\nProvider Message ID(s): {ids}" if ids else "")
                )
        except Exception as exc:
            reply = f"Email sending failed (ID: {op['op_id']}): {exc}"
        log_wa_command(from_jid, clean, "email_send", reply)
        return {"reply": reply, "agent_used": "email_send", "artifact": None}

    if upper in {"BCC", "INDIVIDUAL", "COMMON"}:
        pending = [a for a in list_pending_email_approvals() if a["status"] == "pending"]
        if not pending:
            reply = "No pending bulk email found."
            log_wa_command(from_jid, clean, "email_mode", reply)
            return {"reply": reply, "agent_used": "email_mode", "artifact": None}
        op = pending[0]
        with _conn() as c:
            c.execute(
                "UPDATE pending_email_approvals SET mode = ?, updated_at = ? WHERE op_id = ?",
                (upper.lower(), _now_iso(), op["op_id"]),
            )
            c.commit()
        reply = (
            f"Updated email {op['op_id']} mode to {upper}.\n"
            f"Recipients: {len(op['to_emails'])}\n"
            f"Subject: {op['subject']}\n"
            f"Reply SEND to authorize sending or CANCEL to discard."
        )
        log_wa_command(from_jid, clean, "email_mode", reply)
        return {"reply": reply, "agent_used": "email_mode", "artifact": None}

    if upper == "CANCEL" or upper.startswith("CANCEL "):
        pending = [a for a in list_pending_email_approvals() if a["status"] == "pending"]
        if pending:
            op = cancel_pending_email_approval(pending[0]["op_id"])
            reply = f"Cancelled pending email {op['op_id']} ({op['subject']})."
            log_wa_command(from_jid, clean, "cancel_email", reply)
            return {"reply": reply, "agent_used": "cancel", "artifact": None}
        wfs = [w for w in list_live_workflows() if w["status"] in ("running", "awaiting_approval")]
        if wfs:
            cancel_workflow_run(wfs[0]["id"])
            reply = f"Cancelled workflow #{wfs[0]['id']} ({wfs[0]['name']})."
            log_wa_command(from_jid, clean, "cancel_workflow", reply)
            return {"reply": reply, "agent_used": "cancel", "artifact": None}
        reply = "Nothing pending or running to cancel."
        log_wa_command(from_jid, clean, "cancel_none", reply)
        return {"reply": reply, "agent_used": "cancel", "artifact": None}

    if upper == "STATUS" or upper.startswith("STATUS "):
        parts = clean.split(maxsplit=1)
        wf = get_live_workflow(int(parts[1])) if len(parts) > 1 and parts[1].isdigit() else (list_live_workflows()[0] if list_live_workflows() else None)
        if not wf:
            reply = "No background tasks recorded yet."
        else:
            reply = (
                f"Task #{wf['id']} ({wf['name']}): {wf['status'].upper()} "
                f"(Step {wf['current_step']}/{len(wf['steps'])})"
            )
        log_wa_command(from_jid, clean, "status", reply)
        return {"reply": reply, "agent_used": "status", "artifact": None}

    if upper.startswith("RESUME "):
        tid = clean.split(maxsplit=1)[1].strip()
        if tid.isdigit():
            try:
                wf = await approve_workflow_step(int(tid))
                reply = f"Resumed task #{wf['id']} ({wf['name']})."
            except Exception as exc:
                reply = f"Could not resume task #{tid}: {exc}"
        else:
            reply = "Provide a numeric task ID, e.g. RESUME 5."
        log_wa_command(from_jid, clean, "resume", reply)
        return {"reply": reply, "agent_used": "resume", "artifact": None}

    # 2. Detect Email / Bulk Email Preparation Intent
    found_emails = EMAIL_RE.findall(clean)
    if found_emails and any(k in clean.lower() for k in ("email", "mail", "send this", "recipients")):
        subject = "Message from Arman"
        body = clean
        mode = "single" if len(found_emails) == 1 else "common"
        if is_gemini_configured():
            llm = get_gemini_llm(temperature=0.1)
            extract_prompt = (
                "Extract email details from the user's command as JSON with keys:\n"
                '- "to": list of valid email strings\n'
                '- "cc": list of valid email strings\n'
                '- "bcc": list of valid email strings\n'
                '- "subject": string\n'
                '- "body": exact preserved message body (string)\n'
                '- "attachments": list of filenames if mentioned, else []\n'
                '- "mode": "single" | "common" | "bcc" | "individual"\n'
                "Return ONLY valid JSON."
            )
            try:
                resp = await llm.ainvoke([SystemMessage(content=extract_prompt), HumanMessage(content=clean)])
                raw = _extract_text(resp.content).strip().strip("`")
                if raw.startswith("json"):
                    raw = raw[4:].strip()
                spec = json.loads(raw)
                to_list = [e for e in spec.get("to", found_emails) if EMAIL_RE.fullmatch(e.strip())]
                cc_list = [e for e in spec.get("cc", []) if EMAIL_RE.fullmatch(e.strip())]
                bcc_list = [e for e in spec.get("bcc", []) if EMAIL_RE.fullmatch(e.strip())]
                subject = spec.get("subject") or subject
                body = spec.get("body") or body
                attachments = spec.get("attachments") or []
                mode = spec.get("mode") or ("single" if len(to_list) <= 1 else "common")
            except Exception:
                to_list = found_emails
                cc_list, bcc_list, attachments = [], [], []
        else:
            to_list = found_emails
            cc_list, bcc_list, attachments = [], [], []

        op = create_pending_email_approval(
            to_emails=to_list,
            cc_emails=cc_list,
            bcc_emails=bcc_list,
            subject=subject,
            body=body,
            attachments=attachments,
            mode=mode,
            source="whatsapp",
        )
        total_recips = len(to_list) + len(cc_list) + len(bcc_list)
        privacy_note = (
            "\nPrivacy check: Multiple recipients detected. Reply BCC or INDIVIDUAL if you want to hide addresses from each other, or reply SEND to send as-is."
            if total_recips > 1 and not bcc_list and mode not in ("bcc", "individual")
            else "\nReply SEND to authorize sending or CANCEL to discard."
        )
        reply = (
            f"I've prepared your email (ID: {op['op_id']}).\n"
            f"Recipients: {total_recips} ({', '.join(to_list[:3])}{'...' if len(to_list) > 3 else ''})\n"
            f"Subject: {subject}\n"
            f"Attachments: {', '.join(attachments) if attachments else 'None'}\n"
            f"Preview:\n{body[:300]}"
            f"{privacy_note}"
        )
        log_wa_command(from_jid, clean, "email_prepare", reply)
        return {"reply": reply, "agent_used": "email_prepare", "artifact": None}

    # 3. Summarize unread emails command
    if "unread" in clean.lower() and "email" in clean.lower():
        if not load_gmail_credentials():
            reply = "Gmail OAuth 2.0 is not connected yet. Configure GOOGLE_OAUTH_CLIENT_ID/SECRET and authorize Gmail in the web app."
        else:
            msgs = list_gmail_messages("is:unread", max_results=5, include_body=False)
            if not msgs:
                reply = "You have no unread emails."
            else:
                lines = [f"• {m['from']}: {m['subject']}" for m in msgs]
                reply = f"Unread emails ({len(msgs)}):\n" + "\n".join(lines)
        log_wa_command(from_jid, clean, "email_unread", reply)
        return {"reply": reply, "agent_used": "email_unread", "artifact": None}

    # 4. Pending tasks shortcut
    if "pending task" in clean.lower() or "my tasks" in clean.lower():
        tasks = [t for t in local_list_tasks() if t["status"] != "completed"]
        if not tasks:
            reply = "You have no pending tasks."
        else:
            reply = "Pending tasks:\n" + "\n".join(
                f"• [{t['priority']}] {t['title']}" for t in tasks[:10]
            )
        log_wa_command(from_jid, clean, "tasks_list", reply)
        return {"reply": reply, "agent_used": "tasks", "artifact": None}

    # 5. Long-running multi-step research + PDF/Excel background task
    if any(k in clean.lower() for k in ("research", "pdf", "excel", "xlsx", "report")) and len(clean.split()) > 5:
        wf = await create_workflow_run(
            name=clean[:45],
            goal=clean,
            notify_whatsapp=True,
            whatsapp_recipient="me",
        )
        reply = (
            f"Started autonomous background task #{wf['id']} ({len(wf['steps'])} step(s)). "
            f"I will send your summary and any generated file here when complete. Reply STATUS {wf['id']} or CANCEL."
        )
        log_wa_command(from_jid, clean, "workflow_start", reply)
        return {"reply": reply, "agent_used": "workflow", "artifact": None}

    # 6. General / Calendar / Study / Business LangGraph execution
    res = await jarvis_graph.ainvoke(
        {
            "user_input": clean,
            "preferred_agent": None,
            "selected_agent": "general",
            "history": [],
            "response": "",
            "artifacts": [],
            "trace": [f"whatsapp_owner_command: from={from_jid}"],
        }
    )
    reply = res["response"]
    artifacts = res.get("artifacts", [])
    log_wa_command(from_jid, clean, res["selected_agent"], reply)
    return {
        "reply": reply,
        "agent_used": res["selected_agent"],
        "artifact": artifacts[0] if artifacts else None,
    }


async def handle_contact_message(from_jid: str, sender_name: str, text: str) -> dict[str, Any]:
    """Handle ordinary incoming WhatsApp messages from other contacts (never privileged)."""
    clean = text.strip()
    _append_contact_msg(from_jid, sender_name, "user", clean)
    history = _get_contact_history(from_jid, limit=8)

    lower = clean.lower()
    # Notify Arman if someone asks to speak with him or sends an urgent request
    if any(k in lower for k in ("urgent", "call me", "talk to arman", "speak with arman", "emergency", "important")):
        await create_notification(
            category="whatsapp",
            title=f"WhatsApp Request from {sender_name}",
            body=clean,
            severity="urgent" if "urgent" in lower or "call" in lower else "important",
            send_whatsapp=True,
        )

    if not is_gemini_configured():
        reply = "Hi! I'm JARVIS, Arman's personal AI assistant. Arman is unavailable right now, and I'll pass along your message."
        _append_contact_msg(from_jid, sender_name, "assistant", reply)
        save_whatsapp_summary(
            sender_jid=from_jid,
            sender_name=sender_name,
            summary=clean[:160],
            importance="Urgent" if "urgent" in lower or "call" in lower else "Normal",
            deadline=None,
            suggested_action="Review message and reply to sender.",
            original_text=clean,
        )
        return {"reply": reply, "agent_used": "contact_assistant", "artifact": None}

    system = (
        "You are JARVIS, Arman's personal AI assistant.\n"
        "STRICT RULES FOR CONTACT CONVERSATIONS:\n"
        "1. Reply in 1-2 short, natural sentences. No headings, no bullet points.\n"
        "2. Match the sender's language (English, Roman Urdu, or Urdu).\n"
        "3. Never pretend to be Arman. Clearly identify yourself as JARVIS when greeted or asked who you are.\n"
        "4. Never invent Arman's schedule, location, or private details.\n"
        "5. Never reveal Arman's emails, tasks, documents, or execute any commands for other contacts.\n"
        "6. If they ask to speak with Arman or leave an urgent message, confirm you will notify Arman."
    )
    conv_ctx = "\n".join(f"{m['role']}: {m['content']}" for m in history[:-1])
    prompt = f"Previous conversation with {sender_name}:\n{conv_ctx}\n\nLatest message: {clean}" if conv_ctx else f"Sender ({sender_name}): {clean}"

    llm = get_gemini_llm(temperature=0.3)
    resp = await llm.ainvoke([SystemMessage(content=system), HumanMessage(content=prompt)])
    reply = _extract_text(resp.content).strip()
    _append_contact_msg(from_jid, sender_name, "assistant", reply)

    # Generate structured WhatsApp Intelligence summary for Arman's private dashboard/mobile
    try:
        sum_llm = get_gemini_llm(temperature=0.1)
        sum_prompt = (
            "Summarize this incoming WhatsApp message for Arman as JSON with keys:\n"
            '- "summary": 1 sentence summary\n'
            '- "importance": "Low" | "Normal" | "High" | "Urgent"\n'
            '- "deadline": string or null\n'
            '- "suggested_action": short recommended action'
        )
        s_resp = await sum_llm.ainvoke(
            [SystemMessage(content=sum_prompt), HumanMessage(content=f"From {sender_name}: {clean}")]
        )
        s_raw = _extract_text(s_resp.content).strip().strip("`")
        if s_raw.startswith("json"):
            s_raw = s_raw[4:].strip()
        s_data = json.loads(s_raw)
        imp = s_data.get("importance", "Normal")
        save_whatsapp_summary(
            sender_jid=from_jid,
            sender_name=sender_name,
            summary=s_data.get("summary", clean[:160]),
            importance=imp,
            deadline=s_data.get("deadline"),
            suggested_action=s_data.get("suggested_action", "Review and reply if needed."),
            original_text=clean,
        )
        if imp in ("High", "Urgent") and not any(k in lower for k in ("urgent", "call me", "talk to arman", "speak with arman", "emergency")):
            await create_notification(
                category="whatsapp",
                title=f"Important WhatsApp from {sender_name}",
                body=f"{s_data.get('summary', clean[:120])}",
                severity="important",
                send_whatsapp=False,
            )
    except Exception:
        save_whatsapp_summary(
            sender_jid=from_jid,
            sender_name=sender_name,
            summary=clean[:160],
            importance="Normal",
            deadline=None,
            suggested_action="Review message.",
            original_text=clean,
        )
    return {"reply": reply, "agent_used": "contact_assistant", "artifact": None}
