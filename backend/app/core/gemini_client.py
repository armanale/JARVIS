import asyncio
import time
from typing import Optional
from google import genai
from langchain_google_genai import ChatGoogleGenerativeAI

from app.core.config import settings

DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"
DEPRECATED_MODELS = {"gemini-2.5-flash"}

_HEALTH_CACHE: dict = {"ts": 0.0, "result": None}
_HEALTH_TTL_SECONDS = 60.0


def resolve_gemini_model(model: Optional[str] = None) -> str:
    chosen = (model or settings.GEMINI_MODEL or DEFAULT_GEMINI_MODEL).strip()
    if chosen in DEPRECATED_MODELS:
        return DEFAULT_GEMINI_MODEL
    return chosen


def is_gemini_configured() -> bool:
    return bool(settings.GEMINI_API_KEY and settings.GEMINI_API_KEY.strip())


def get_gemini_llm(
    model: Optional[str] = None,
    temperature: float = 0.4,
) -> ChatGoogleGenerativeAI:
    if not is_gemini_configured():
        raise RuntimeError(
            "GEMINI_API_KEY is not configured. Set GEMINI_API_KEY in .env to enable Google Gemini."
        )
    return ChatGoogleGenerativeAI(
        model=resolve_gemini_model(model),
        google_api_key=settings.GEMINI_API_KEY,
        temperature=temperature,
    )


async def check_gemini_health() -> dict:
    """Verify real Google Gemini API connectivity without burning generation quota every 15s."""
    active_model = resolve_gemini_model()
    if not is_gemini_configured():
        return {
            "status": "unconfigured",
            "model": active_model,
            "detail": "GEMINI_API_KEY is not set in .env",
        }

    now = time.monotonic()
    if _HEALTH_CACHE["result"] and (now - _HEALTH_CACHE["ts"]) < _HEALTH_TTL_SECONDS:
        return _HEALTH_CACHE["result"]

    def _verify():
        client = genai.Client(api_key=settings.GEMINI_API_KEY)
        info = client.models.get(model=active_model)
        return getattr(info, "name", active_model)

    last_exc = None
    for attempt in range(1, 3):
        try:
            verified_name = await asyncio.to_thread(_verify)
            res = {
                "status": "connected",
                "model": active_model,
                "detail": f"Google Gemini API authenticated ({verified_name})",
            }
            _HEALTH_CACHE["ts"] = now
            _HEALTH_CACHE["result"] = res
            return res
        except Exception as exc:
            last_exc = exc
            if "503" in str(exc) or "UNAVAILABLE" in str(exc):
                await asyncio.sleep(1.0)
                continue
            break

    return {
        "status": "error",
        "model": active_model,
        "detail": str(last_exc),
    }


async def analyze_multimodal_bytes(
    data: bytes, mime_type: str, prompt_text: str
) -> str:
    """Analyze image or audio bytes in-memory using Google Gemini multimodal API."""
    if not is_gemini_configured():
        raise RuntimeError("GEMINI_API_KEY is not configured.")
    from google.genai import types

    active_model = resolve_gemini_model()

    def _run() -> str:
        client = genai.Client(api_key=settings.GEMINI_API_KEY)
        part = types.Part.from_bytes(data=data, mime_type=mime_type)
        resp = client.models.generate_content(
            model=active_model,
            contents=[part, prompt_text],
        )
        return (resp.text or "").strip()

    last_exc = None
    for attempt in range(1, 3):
        try:
            text = await asyncio.to_thread(_run)
            if not text:
                raise RuntimeError("Gemini returned an empty multimodal response.")
            return text
        except Exception as exc:
            last_exc = exc
            if "503" in str(exc) or "UNAVAILABLE" in str(exc) or "429" in str(exc):
                await asyncio.sleep(1.5)
                continue
            raise
    raise last_exc  # type: ignore[misc]
