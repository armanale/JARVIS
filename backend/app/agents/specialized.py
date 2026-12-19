import asyncio
import json
from langchain_core.messages import HumanMessage, SystemMessage

from app.agents.state import AgentState
from app.core.gemini_client import get_gemini_llm, is_gemini_configured
from app.services.doc_generator import generate_document
from app.services.email_service import is_email_configured
from app.services.search_service import deep_web_research
from app.services.whatsapp_bridge import get_whatsapp_status


def _build_messages(system_prompt: str, state: AgentState) -> list:
    msgs = [SystemMessage(content=system_prompt)]
    for item in state.get("history", [])[-6:]:
        role = item.get("role", "user")
        content = item.get("content", "")
        if role == "user":
            msgs.append(HumanMessage(content=content))
        else:
            msgs.append(SystemMessage(content=f"Previous assistant response: {content}"))
    msgs.append(HumanMessage(content=state["user_input"]))
    return msgs


def _extract_text(content) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for item in content:
            if isinstance(item, dict) and "text" in item:
                parts.append(str(item["text"]))
            elif isinstance(item, str):
                parts.append(item)
        return "\n".join(parts) if parts else str(content)
    return str(content)


async def _invoke_gemini(system_prompt: str, state: AgentState, temperature: float = 0.4) -> str:
    if not is_gemini_configured():
        return (
            "Google Gemini API is not configured yet. Please set `GEMINI_API_KEY` in your `.env` file "
            "and restart the backend to enable autonomous AI reasoning."
        )
    llm = get_gemini_llm(temperature=temperature)
    msgs = _build_messages(system_prompt, state)
    last_exc = None
    for attempt in range(1, 4):
        try:
            resp = await llm.ainvoke(msgs)
            return _extract_text(resp.content)
        except Exception as exc:
            last_exc = exc
            if "503" in str(exc) or "UNAVAILABLE" in str(exc) or "429" in str(exc):
                await asyncio.sleep(1.5 * attempt)
                continue
            raise
    raise last_exc  # type: ignore[misc]


async def research_agent(state: AgentState) -> AgentState:
    trace = list(state.get("trace", []))
    trace.append("research_agent: executing deep web search & page inspection")
    try:
        results = await deep_web_research(state["user_input"], max_results=6)
        blocks = []
        for idx, r in enumerate(results, start=1):
            emails_str = ", ".join(r["verified_emails"]) if r["verified_emails"] else "None observed on page"
            body = r["extracted_text"] or r["snippet"]
            blocks.append(
                f"[{idx}] Title: {r['title']}\n"
                f"URL: {r['url']}\n"
                f"Page Inspected: {r['fetched']}\n"
                f"Observed Emails: {emails_str}\n"
                f"Evidence: {body[:2200]}"
            )
        context = "\n\n".join(blocks)
    except Exception as exc:
        results = []
        context = f"Web search error: {exc}"

    system = (
        "You are JARVIS Research Agent. Follow these strict evidence rules:\n"
        "1. ONLY state facts directly supported by the inspected sources below. Attach clickable markdown citations `[Source](URL)` next to specific claims.\n"
        "2. NEVER invent divisions, products, email addresses, website URLs, or headquarters from memory.\n"
        "3. Explicitly distinguish commercial companies, universities, government organizations, and national research consortiums.\n"
        "4. Distinguish global headquarters vs. local offices.\n"
        "5. If any field (website, headquarters, email, service) is not directly verified in the evidence below, write `Not verified`.\n"
        "6. Do not call a list 'Top N' unless you state the selection criteria.\n"
        "7. End with a `## Verified Sources` section listing every URL used as clickable `[Title](URL)` links.\n\n"
        f"Inspected Sources:\n{context}"
    )
    reply = await _invoke_gemini(system, state, temperature=0.2)
    return {**state, "response": reply, "trace": trace}


async def document_agent(state: AgentState) -> AgentState:
    trace = list(state.get("trace", []))
    artifacts = list(state.get("artifacts", []))
    trace.append("document_agent: structuring document content")

    if not is_gemini_configured():
        reply = (
            "Google Gemini API is not configured yet (`GEMINI_API_KEY` missing). "
            "You can still generate PDF, DOCX, XLSX, or PPTX files directly from the Document Studio."
        )
        return {**state, "response": reply, "trace": trace}

    llm = get_gemini_llm(temperature=0.3)
    planner_prompt = (
        "Extract document generation instructions as JSON with keys: "
        '`doc_type` ("pdf"|"docx"|"xlsx"|"pptx"|"csv"|"txt"), `title` (string), `content` (rich markdown/text body). '
        "Return ONLY valid JSON."
    )
    raw = await llm.ainvoke([SystemMessage(content=planner_prompt), HumanMessage(content=state["user_input"])])
    raw_text = _extract_text(raw.content).strip().strip("`")
    if raw_text.startswith("json"):
        raw_text = raw_text[4:].strip()

    try:
        spec = json.loads(raw_text)
        doc_type = spec.get("doc_type", "pdf")
        title = spec.get("title", "JARVIS Document")
        content = spec.get("content", state["user_input"])
        out_path = generate_document(doc_type=doc_type, title=title, content=content)
        artifacts.append(
            {
                "type": "document",
                "doc_type": doc_type,
                "title": title,
                "filename": out_path.name,
                "download_url": f"/api/documents/download/{out_path.name}",
            }
        )
        trace.append(f"document_agent: generated {out_path.name}")
        reply = f"I have generated **{title}** (`{out_path.name}`). You can download it using the attachment card below."
    except Exception as exc:
        trace.append(f"document_agent: fallback text response ({exc})")
        reply = await _invoke_gemini("You are JARVIS Document Agent. Draft the requested document clearly.", state)

    return {**state, "response": reply, "artifacts": artifacts, "trace": trace}


async def email_agent(state: AgentState) -> AgentState:
    trace = list(state.get("trace", []))
    smtp_state = "configured" if is_email_configured() else "unconfigured (SMTP credentials not set in .env)"
    trace.append(f"email_agent: SMTP is {smtp_state}")
    system = (
        f"You are JARVIS Email Agent. Current SMTP status: {smtp_state}. "
        "Help the user draft professional emails, summarize threads, or prepare an email payload. "
        "If SMTP is unconfigured, inform the user honestly that they can copy the draft or configure SMTP in .env."
    )
    reply = await _invoke_gemini(system, state)
    return {**state, "response": reply, "trace": trace}


async def calendar_agent(state: AgentState) -> AgentState:
    from datetime import datetime
    from zoneinfo import ZoneInfo
    from app.core.database import AsyncSessionLocal
    from app.models.entities import CalendarEvent, Reminder, TodoTask
    from app.services.local_store import (
        local_create_event,
        local_create_reminder,
        local_create_task,
        local_list_events,
        local_list_reminders,
        local_list_tasks,
    )

    trace = list(state.get("trace", []))
    now_pkt = datetime.now(ZoneInfo("Asia/Karachi"))

    if is_gemini_configured():
        llm = get_gemini_llm(temperature=0.1)
        extractor_prompt = (
            f"Current Date & Time (Asia/Karachi): {now_pkt.strftime('%Y-%m-%d %H:%M %Z')}.\n"
            "Analyze the user's message. If they want to CREATE a task, reminder, or calendar event, "
            "return ONLY valid JSON with:\n"
            '- "action": "create_task" | "create_reminder" | "create_event" | "query"\n'
            '- "title": short title (string)\n'
            '- "priority": "low" | "medium" | "high" (for tasks)\n'
            '- "datetime_iso": ISO-8601 string with +05:00 offset (e.g. "2026-12-17T10:00:00+05:00") if a date/time is mentioned, else null\n'
            "If they are just asking about their schedule, return {\"action\": \"query\"}."
        )
        try:
            raw = await llm.ainvoke(
                [SystemMessage(content=extractor_prompt), HumanMessage(content=state["user_input"])]
            )
            raw_txt = _extract_text(raw.content).strip().strip("`")
            if raw_txt.startswith("json"):
                raw_txt = raw_txt[4:].strip()
            spec = json.loads(raw_txt)
            action = spec.get("action", "query")
            title = (spec.get("title") or "").strip()
            dt_iso = spec.get("datetime_iso")

            if action == "create_task" and title:
                priority = spec.get("priority", "medium")
                if priority not in {"low", "medium", "high"}:
                    priority = "medium"
                created = None
                try:
                    async with AsyncSessionLocal() as db:
                        t = TodoTask(
                            title=title,
                            priority=priority,
                            due_date=datetime.fromisoformat(dt_iso) if dt_iso else None,
                        )
                        db.add(t)
                        await db.commit()
                        await db.refresh(t)
                        created = {"id": t.id, "title": t.title, "storage": "postgresql"}
                except Exception:
                    created = local_create_task(title=title, priority=priority, due_date=dt_iso)
                    created["storage"] = "sqlite_local"
                trace.append(f"calendar_agent: created task id={created['id']} ({created['storage']})")
                due_note = f" (due {dt_iso})" if dt_iso else ""
                return {
                    **state,
                    "response": f"Task created: **{title}**{due_note} [priority: {priority}, stored in {created['storage']}].",
                    "trace": trace,
                }

            if action == "create_reminder" and title:
                remind_at = dt_iso or now_pkt.isoformat()
                created = None
                try:
                    async with AsyncSessionLocal() as db:
                        r = Reminder(title=title, remind_at=datetime.fromisoformat(remind_at))
                        db.add(r)
                        await db.commit()
                        await db.refresh(r)
                        created = {"id": r.id, "storage": "postgresql"}
                except Exception:
                    created = local_create_reminder(title=title, remind_at=remind_at)
                    created["storage"] = "sqlite_local"
                trace.append(f"calendar_agent: created reminder id={created['id']} ({created['storage']})")
                return {
                    **state,
                    "response": f"Reminder saved: **{title}** at {remind_at} [stored in {created['storage']}].",
                    "trace": trace,
                }

            if action == "create_event" and title:
                start_at = dt_iso or now_pkt.isoformat()
                created = None
                try:
                    async with AsyncSessionLocal() as db:
                        ev = CalendarEvent(title=title, start_time=datetime.fromisoformat(start_at))
                        db.add(ev)
                        await db.commit()
                        await db.refresh(ev)
                        created = {"id": ev.id, "storage": "postgresql"}
                except Exception:
                    created = local_create_event(title=title, start_time=start_at)
                    created["storage"] = "sqlite_local"
                trace.append(f"calendar_agent: created event id={created['id']} ({created['storage']})")
                return {
                    **state,
                    "response": f"Calendar event created: **{title}** at {start_at} [stored in {created['storage']}].",
                    "trace": trace,
                }
        except Exception as exc:
            trace.append(f"calendar_agent: extraction fallback ({exc})")

    trace.append("calendar_agent: checking stored schedule, reminders & tasks")
    events = local_list_events()[:5]
    reminders = [r for r in local_list_reminders() if not r.get("sent")][:5]
    tasks = [t for t in local_list_tasks() if t.get("status") != "completed"][:5]
    ctx = (
        f"Current Time (Asia/Karachi): {now_pkt.strftime('%Y-%m-%d %H:%M %Z')}\n"
        f"Upcoming events: {json.dumps(events)}\n"
        f"Pending reminders: {json.dumps(reminders)}\n"
        f"Open tasks: {json.dumps(tasks)}"
    )
    system = (
        "You are JARVIS Calendar & Task Agent. Answer using ONLY the real stored records below. "
        "Never claim to have created a task/reminder/event unless confirmed.\n\n"
        f"{ctx}"
    )
    reply = await _invoke_gemini(system, state)
    return {**state, "response": reply, "trace": trace}


async def study_agent(state: AgentState) -> AgentState:
    trace = list(state.get("trace", []))
    trace.append("study_agent: generating mathematically verified study guide")
    system = (
        "You are JARVIS Study Agent — an expert STEM & Robotics tutor. Follow these rules strictly:\n"
        "1. Use the column-vector convention ($p' = T p$) for homogeneous transformations and explain "
        "why right-multiplication ($T_0^n = A_1 A_2 \\cdots A_n$) applies each subsequent transformation in the current/moving frame.\n"
        "2. For Denavit-Hartenberg (DH) or matrix problems, show the COMPLETE 4x4 element-by-element "
        "row-by-column multiplication (including trigonometric angle-sum identities), never skipping straight to final X/Y equations.\n"
        "3. Explain physical geometry accurately: e.g., in a 2-link planar arm with relative joint angle $\\theta_2 = 180^\\circ$ "
        "from Link 1, Link 2 folds back onto Link 1 so $X = L_1 \\cos(\\theta_1) + L_2 \\cos(\\theta_1 + 180^\\circ) = L_1 - L_2$ (when $\\theta_1=0^\\circ$).\n"
        "4. Independently verify every numerical value before presenting it."
    )
    reply = await _invoke_gemini(system, state, temperature=0.1)
    return {**state, "response": reply, "trace": trace}


async def business_agent(state: AgentState) -> AgentState:
    trace = list(state.get("trace", []))
    trace.append("business_agent: strategic analysis")
    system = (
        "You are JARVIS Business & Strategy Agent. Provide executive-grade analysis, KPIs, "
        "financial modeling frameworks, and actionable business recommendations."
    )
    reply = await _invoke_gemini(system, state)
    return {**state, "response": reply, "trace": trace}


async def automation_agent(state: AgentState) -> AgentState:
    trace = list(state.get("trace", []))
    trace.append("automation_agent: designing workflow")
    system = (
        "You are JARVIS Automation Agent. Help the user design recurring cron automations, "
        "triggers, and autonomous multi-step workflows."
    )
    reply = await _invoke_gemini(system, state)
    return {**state, "response": reply, "trace": trace}


async def whatsapp_agent(state: AgentState) -> AgentState:
    trace = list(state.get("trace", []))
    wa = await get_whatsapp_status()
    trace.append(f"whatsapp_agent: Baileys status={wa.get('status')}")
    system = (
        f"You are JARVIS Personal WhatsApp Agent (powered by Baileys). "
        f"Live Baileys connection state: {json.dumps(wa)}. "
        "Help the user draft WhatsApp messages or check their connection state. "
        "Never claim a message was sent unless confirmed by the WhatsApp bridge."
    )
    reply = await _invoke_gemini(system, state)
    return {**state, "response": reply, "trace": trace}


async def general_agent(state: AgentState) -> AgentState:
    trace = list(state.get("trace", []))
    trace.append("general_agent: direct Gemini response")
    system = (
        "You are JARVIS, a capable, concise, and honest autonomous AI personal assistant. "
        "Never fabricate tool outputs or connection statuses."
    )
    reply = await _invoke_gemini(system, state)
    return {**state, "response": reply, "trace": trace}
