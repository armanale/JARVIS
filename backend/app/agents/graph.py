from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.graph import END, StateGraph

from app.agents.specialized import (
    automation_agent,
    business_agent,
    calendar_agent,
    document_agent,
    email_agent,
    general_agent,
    research_agent,
    study_agent,
    whatsapp_agent,
)
from app.agents.state import AgentState
from app.core.gemini_client import get_gemini_llm, is_gemini_configured

VALID_AGENTS = {
    "research",
    "document",
    "email",
    "calendar",
    "study",
    "business",
    "automation",
    "whatsapp",
    "general",
}


async def supervisor_node(state: AgentState) -> AgentState:
    trace = list(state.get("trace", []))
    preferred = (state.get("preferred_agent") or "").lower().strip()
    if preferred in VALID_AGENTS:
        trace.append(f"supervisor: user selected '{preferred}'")
        return {**state, "selected_agent": preferred, "trace": trace}

    # Heuristic fallback when Gemini is not configured yet
    if not is_gemini_configured():
        text = state["user_input"].lower()
        selected = "general"
        if any(k in text for k in ["pdf", "docx", "xlsx", "pptx", "report", "slide", "spreadsheet"]):
            selected = "document"
        elif any(k in text for k in ["search", "research", "latest", "news", "find out"]):
            selected = "research"
        elif "whatsapp" in text:
            selected = "whatsapp"
        elif "email" in text:
            selected = "email"
        elif any(k in text for k in ["calendar", "schedule", "meeting", "remind"]):
            selected = "calendar"
        elif any(k in text for k in ["study", "flashcard", "learn", "exam", "quiz"]):
            selected = "study"
        elif any(k in text for k in ["business", "revenue", "strategy", "market", "kpi"]):
            selected = "business"
        elif any(k in text for k in ["automate", "cron", "workflow", "every day"]):
            selected = "automation"
        trace.append(f"supervisor: keyword routed to '{selected}' (Gemini unconfigured)")
        return {**state, "selected_agent": selected, "trace": trace}

    llm = get_gemini_llm(temperature=0.0)
    router_prompt = (
        "Route the user's request to exactly ONE agent name from: "
        "research, document, email, calendar, study, business, automation, whatsapp, general. "
        "Use 'calendar' for creating/listing tasks, to-dos, reminders, calendar events, or schedules. "
        "Reply with ONLY the single lowercase word."
    )
    resp = await llm.ainvoke([SystemMessage(content=router_prompt), HumanMessage(content=state["user_input"])])
    if isinstance(resp.content, list):
        choice_raw = " ".join(
            str(b.get("text", "")) for b in resp.content if isinstance(b, dict)
        )
    else:
        choice_raw = str(resp.content)
    choice = choice_raw.strip().lower()
    selected = choice if choice in VALID_AGENTS else "general"
    trace.append(f"supervisor: Gemini routed to '{selected}'")
    return {**state, "selected_agent": selected, "trace": trace}


def route_to_agent(state: AgentState) -> str:
    return state["selected_agent"]


def build_jarvis_graph():
    workflow = StateGraph(AgentState)
    workflow.add_node("supervisor", supervisor_node)
    workflow.add_node("research", research_agent)
    workflow.add_node("document", document_agent)
    workflow.add_node("email", email_agent)
    workflow.add_node("calendar", calendar_agent)
    workflow.add_node("study", study_agent)
    workflow.add_node("business", business_agent)
    workflow.add_node("automation", automation_agent)
    workflow.add_node("whatsapp", whatsapp_agent)
    workflow.add_node("general", general_agent)

    workflow.set_entry_point("supervisor")
    workflow.add_conditional_edges(
        "supervisor",
        route_to_agent,
        {agent: agent for agent in VALID_AGENTS},
    )
    for agent in VALID_AGENTS:
        workflow.add_edge(agent, END)

    return workflow.compile()


jarvis_graph = build_jarvis_graph()
