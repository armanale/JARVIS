from typing import Optional
from fastapi import APIRouter, HTTPException
from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, Field

from app.agents.specialized import _extract_text
from app.core.gemini_client import get_gemini_llm, is_gemini_configured
from app.services.doc_analyzer import get_session_upload
from app.services.doc_generator import generate_document
from app.services.search_service import deep_web_research, web_search

router = APIRouter(prefix="/api", tags=["Research, Study & Business"])


class ResearchReportRequest(BaseModel):
    topic: str = Field(..., min_length=2)
    export_format: Optional[str] = Field(default=None, pattern="^(pdf|docx|xlsx)$")


class StudyRequest(BaseModel):
    mode: str = Field(default="notes", pattern="^(explain|notes|quiz|schedule)$")
    topic: str = Field(..., min_length=2)
    document_id: Optional[int] = None


class BusinessRequest(BaseModel):
    mode: str = Field(default="market", pattern="^(market|plan|analysis)$")
    prompt: str = Field(..., min_length=3)
    export_format: Optional[str] = Field(default=None, pattern="^(pdf|docx|xlsx|pptx)$")


@router.post("/research/report")
async def generate_research_report(payload: ResearchReportRequest):
    sources = await deep_web_research(payload.topic, max_results=6)
    blocks = []
    for idx, s in enumerate(sources, start=1):
        emails_str = ", ".join(s["verified_emails"]) if s["verified_emails"] else "None observed on page"
        body = s["extracted_text"] or s["snippet"]
        blocks.append(
            f"[{idx}] Title: {s['title']}\n"
            f"URL: {s['url']}\n"
            f"Page Inspected: {s['fetched']}\n"
            f"Observed Emails: {emails_str}\n"
            f"Evidence: {body[:2200]}"
        )
    sources_text = "\n\n".join(blocks)

    if is_gemini_configured():
        llm = get_gemini_llm(temperature=0.2)
        resp = await llm.ainvoke(
            [
                SystemMessage(
                    content=(
                        "Write a strictly evidence-grounded research report from the inspected sources below.\n"
                        "- Attach clickable markdown citations `[Source](URL)` directly to the claims they support.\n"
                        "- NEVER invent divisions, products, email addresses, website URLs, or headquarters.\n"
                        "- Distinguish commercial companies, universities, government bodies, and research consortiums.\n"
                        "- Distinguish global headquarters vs. local offices.\n"
                        "- Write `Not verified` for any detail not directly observed in the inspected sources.\n"
                        "- End with a `## Verified Sources` section listing all clickable `[Title](URL)` links."
                    )
                ),
                HumanMessage(content=f"Topic: {payload.topic}\n\nInspected Sources:\n{sources_text}"),
            ]
        )
        report = _extract_text(resp.content)
    else:
        report = f"# Research Findings: {payload.topic}\n\n{sources_text}"

    artifact = None
    if payload.export_format:
        out_path = generate_document(
            doc_type=payload.export_format,
            title=f"Research: {payload.topic[:60]}",
            content=report,
        )
        artifact = {
            "filename": out_path.name,
            "doc_type": payload.export_format,
            "download_url": f"/api/documents/download/{out_path.name}",
        }

    return {"topic": payload.topic, "sources": sources, "report": report, "artifact": artifact}


@router.post("/study/generate")
async def study_assistant(payload: StudyRequest):
    if not is_gemini_configured():
        raise HTTPException(status_code=400, detail="GEMINI_API_KEY is not configured.")

    doc_context = ""
    if payload.document_id is not None:
        doc = get_session_upload(payload.document_id)
        if not doc:
            raise HTTPException(status_code=404, detail="Uploaded document not found.")
        doc_context = f"\n\nReference Material ({doc['filename']}):\n{doc['extracted_text'][:18000]}"

    mode_prompts = {
        "explain": (
            "Explain this concept with full mathematical rigor. For homogeneous transformations / DH method: "
            "use column-vector convention, explain right-multiplication in the moving frame, show complete "
            "element-by-element 4x4 matrix multiplication, give accurate physical interpretation of relative angles "
            "(such as 180 degrees folding back), and verify every number."
        ),
        "notes": "Create structured study notes with key definitions, verified derivations, bullet points, and summary.",
        "quiz": "Generate 6 practice quiz questions (multiple choice & short answer) with a verified answer key at the bottom.",
        "schedule": "Create a realistic, day-by-day study schedule with time blocks and milestones.",
    }

    llm = get_gemini_llm(temperature=0.1)
    resp = await llm.ainvoke(
        [
            SystemMessage(content=f"You are JARVIS Study Assistant. {mode_prompts[payload.mode]}"),
            HumanMessage(content=f"Topic / Request: {payload.topic}{doc_context}"),
        ]
    )
    return {"mode": payload.mode, "topic": payload.topic, "content": _extract_text(resp.content)}


@router.post("/business/analyze")
async def business_assistant(payload: BusinessRequest):
    if not is_gemini_configured():
        raise HTTPException(status_code=400, detail="GEMINI_API_KEY is not configured.")

    sources = []
    if payload.mode == "market":
        try:
            sources = await web_search(payload.prompt, max_results=5)
        except Exception:
            sources = []

    sources_ctx = "\n".join(f"- {s['title']} ({s['url']}): {s['snippet']}" for s in sources)
    mode_prompts = {
        "market": "Conduct a market & competitor analysis with cited findings, SWOT, and strategic takeaways.",
        "plan": "Create a comprehensive business plan with value proposition, GTM strategy, and financial KPIs.",
        "analysis": "Analyze the provided business data/scenario and output actionable insights and metrics.",
    }

    llm = get_gemini_llm(temperature=0.3)
    resp = await llm.ainvoke(
        [
            SystemMessage(content=f"You are JARVIS Business Assistant. {mode_prompts[payload.mode]}"),
            HumanMessage(content=f"Request: {payload.prompt}\n\nWeb Context:\n{sources_ctx}"),
        ]
    )
    analysis = _extract_text(resp.content)

    artifact = None
    if payload.export_format:
        out_path = generate_document(
            doc_type=payload.export_format,
            title=f"Business_{payload.mode}",
            content=analysis,
        )
        artifact = {
            "filename": out_path.name,
            "doc_type": payload.export_format,
            "download_url": f"/api/documents/download/{out_path.name}",
        }

    return {"mode": payload.mode, "analysis": analysis, "sources": sources, "artifact": artifact}
