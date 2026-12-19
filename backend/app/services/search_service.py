import asyncio
import re
from typing import Any
from bs4 import BeautifulSoup
import httpx
from ddgs import DDGS

from app.core.config import settings

EMAIL_RE = re.compile(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}")


async def web_search(query: str, max_results: int = 6) -> list[dict[str, Any]]:
    """Perform real web search using Tavily (if configured) or DuckDuckGo."""
    if settings.TAVILY_API_KEY:
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.post(
                "https://api.tavily.com/search",
                json={
                    "api_key": settings.TAVILY_API_KEY,
                    "query": query,
                    "max_results": max_results,
                },
            )
            resp.raise_for_status()
            data = resp.json()
            return [
                {
                    "title": r.get("title", ""),
                    "url": r.get("url", ""),
                    "snippet": r.get("content", ""),
                }
                for r in data.get("results", [])
            ]

    def _ddg() -> list[dict[str, Any]]:
        for b in ("bing", "yahoo", "auto"):
            try:
                with DDGS(timeout=12) as ddgs:
                    results = list(ddgs.text(query, max_results=max_results, backend=b))
                if results:
                    return [
                        {
                            "title": r.get("title", ""),
                            "url": r.get("href", ""),
                            "snippet": r.get("body", ""),
                        }
                        for r in results
                        if str(r.get("href", "")).startswith("http")
                    ]
            except Exception:
                continue
        return []

    return await asyncio.to_thread(_ddg)


async def fetch_page_evidence(url: str, max_chars: int = 3500) -> dict[str, Any]:
    """Open and inspect a source URL to extract verified text and observed emails."""
    try:
        async with httpx.AsyncClient(
            follow_redirects=True,
            timeout=10.0,
            headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            },
        ) as client:
            resp = await client.get(url)
            resp.raise_for_status()
            ctype = resp.headers.get("content-type", "").lower()
            if "text/html" not in ctype and "text/plain" not in ctype:
                return {"fetched": False, "error": f"Non-HTML content ({ctype})", "extracted_text": "", "verified_emails": []}

            soup = BeautifulSoup(resp.text, "html.parser")
            page_title = soup.title.string.strip() if soup.title and soup.title.string else ""
            for tag in soup(["script", "style", "noscript", "svg"]):
                tag.decompose()
            text = " ".join(soup.get_text(separator=" ", strip=True).split())

            # Collect emails observed on this page (mailto + visible text)
            mailto_emails = [
                a["href"].replace("mailto:", "").split("?")[0].strip()
                for a in soup.find_all("a", href=True)
                if a["href"].lower().startswith("mailto:")
            ]
            text_emails = EMAIL_RE.findall(text[:8000])
            observed_emails = sorted(set(e for e in (mailto_emails + text_emails) if "@" in e and "." in e))[:5]

            return {
                "fetched": True,
                "final_url": str(resp.url),
                "page_title": page_title,
                "extracted_text": text[:max_chars],
                "verified_emails": observed_emails,
            }
    except Exception as exc:
        return {
            "fetched": False,
            "error": str(exc),
            "extracted_text": "",
            "verified_emails": [],
        }


async def _plan_search_queries(topic: str) -> list[str]:
    """Turn a long research prompt into 2-3 concise, high-signal search queries."""
    from app.core.gemini_client import get_gemini_llm, is_gemini_configured
    from app.agents.specialized import _extract_text
    from langchain_core.messages import HumanMessage, SystemMessage
    import json

    if not is_gemini_configured() or len(topic.split()) <= 5:
        return [topic]

    try:
        llm = get_gemini_llm(temperature=0.0)
        resp = await llm.ainvoke(
            [
                SystemMessage(
                    content=(
                        "Generate 3 very short, high-signal web search queries (2-4 words each, no punctuation) "
                        "to research the user's topic. Return ONLY a JSON array of strings."
                    )
                ),
                HumanMessage(content=topic),
            ]
        )
        raw = _extract_text(resp.content).strip().strip("`")
        if raw.startswith("json"):
            raw = raw[4:].strip()
        qs = json.loads(raw)
        if isinstance(qs, list) and qs:
            return [str(q).strip() for q in qs[:3] if str(q).strip()]
    except Exception:
        pass
    return [" ".join(topic.split()[:7])]


async def deep_web_research(query: str, max_results: int = 8) -> list[dict[str, Any]]:
    """Search the web with focused queries and open/inspect top source pages for verified evidence."""
    queries = await _plan_search_queries(query)
    search_batches = []
    for q in queries:
        try:
            batch = await web_search(q, max_results=4)
            search_batches.append(batch)
        except Exception:
            pass
        await asyncio.sleep(0.3)

    seen_urls: set[str] = set()
    raw_results: list[dict[str, Any]] = []
    for batch in search_batches:
        if isinstance(batch, Exception) or not isinstance(batch, list):
            continue
        for r in batch:
            u = r.get("url", "").strip()
            if u and u not in seen_urls:
                seen_urls.add(u)
                raw_results.append(r)
            if len(raw_results) >= max_results:
                break
        if len(raw_results) >= max_results:
            break

    if not raw_results:
        return []

    pages = await asyncio.gather(
        *(fetch_page_evidence(r["url"]) for r in raw_results),
        return_exceptions=True,
    )

    enriched = []
    for r, page in zip(raw_results, pages):
        if isinstance(page, Exception) or not isinstance(page, dict):
            page_info = {"fetched": False, "extracted_text": "", "verified_emails": []}
        else:
            page_info = page
        enriched.append(
            {
                "title": r.get("title", ""),
                "url": page_info.get("final_url") or r.get("url", ""),
                "snippet": r.get("snippet", ""),
                "fetched": bool(page_info.get("fetched")),
                "page_title": page_info.get("page_title", ""),
                "extracted_text": page_info.get("extracted_text", ""),
                "verified_emails": page_info.get("verified_emails", []),
            }
        )
    return enriched
