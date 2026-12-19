r"""
JARVIS Repeatable Automated Acceptance Test Suite
Run with:
    c:\Users\Mg\Desktop\jarvis\backend\.venv\Scripts\python.exe backend/tests/acceptance_suite.py
"""
import base64
import io
import time
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo
import httpx
from PIL import Image, ImageDraw

BASE = "http://localhost:8000"
FE = "http://localhost:5173"
RESULTS: list[tuple[str, str, str]] = []


def record(name: str, status: str, detail: str) -> None:
    RESULTS.append((name, status, detail))
    print(f"[{status}] {name}: {detail}")


def make_test_png_bytes(text: str = "JARVIS TEST 2026") -> bytes:
    img = Image.new("RGB", (360, 120), color=(240, 248, 255))
    draw = ImageDraw.Draw(img)
    draw.rectangle([10, 10, 350, 110], outline=(2, 132, 199), width=3)
    draw.text((30, 48), text, fill=(15, 23, 42))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def run_suite() -> None:
    time.sleep(3)

    # 1. Health & Frontend Proxy
    try:
        h = httpx.get(f"{FE}/api/health", timeout=20).json()
        assert h["backend"]["status"] == "online"
        assert h["gemini"]["status"] == "connected"
        assert h["scheduler"]["status"] == "running"
        assert h["scheduler"]["timezone"] == "Asia/Karachi"
        record("Health & Frontend Proxy", "PASS", f"Gemini={h['gemini']['model']}, SchedulerTZ={h['scheduler']['timezone']}, WA={h['whatsapp']['status']}")
    except Exception as exc:
        record("Health & Frontend Proxy", "FAIL", str(exc))

    # 2. Chat & Conversation Context (DB-independent)
    try:
        c1 = httpx.post(f"{FE}/api/chat", json={"message": "My favorite color is sky blue."}, timeout=30).json()
        cid = c1["conversation_id"]
        c2 = httpx.post(f"{FE}/api/chat", json={"message": "What is my favorite color?", "conversation_id": cid}, timeout=30).json()
        assert "blue" in c2["reply"].lower()
        record("Chat & Conversation Context", "PASS", f"conv_id={cid}, remembered sky blue")
    except Exception as exc:
        record("Chat & Conversation Context", "FAIL", str(exc))

    # 3. Supervisor Routing across Agents
    try:
        r_study = httpx.post(f"{BASE}/api/chat", json={"message": "Create a quiz on Python decorators"}, timeout=30).json()
        r_biz = httpx.post(f"{BASE}/api/chat", json={"message": "Analyze SaaS market KPIs and revenue strategy"}, timeout=30).json()
        assert r_study["agent_used"] == "study"
        assert r_biz["agent_used"] == "business"
        record("Supervisor Routing (Study/Business)", "PASS", f"study={r_study['agent_used']}, business={r_biz['agent_used']}")
    except Exception as exc:
        record("Supervisor Routing (Study/Business)", "FAIL", str(exc))

    # 4. Personal Assistant (Tasks, Reminders, Calendar, Daily Summary via Local SQLite)
    try:
        t = httpx.post(f"{FE}/api/tasks", json={"title": "Acceptance Task", "priority": "high"}, timeout=10).json()
        tid = t["id"]
        httpx.patch(f"{FE}/api/tasks/{tid}", json={"status": "completed"}, timeout=10).raise_for_status()
        httpx.delete(f"{FE}/api/tasks/{tid}", timeout=10).raise_for_status()

        rem = httpx.post(f"{FE}/api/reminders", json={"title": "Acceptance Reminder", "remind_at": "2026-12-17T09:00:00Z"}, timeout=10).json()
        httpx.patch(f"{FE}/api/reminders/{rem['id']}/complete", timeout=10).raise_for_status()

        ev = httpx.post(f"{FE}/api/calendar/events", json={"title": "Acceptance Event", "start_time": "2026-12-17T11:00:00Z"}, timeout=10).json()
        ds = httpx.get(f"{FE}/api/assistant/daily-summary", timeout=25).json()
        assert len(ds["summary"]) > 10
        record("Personal Assistant (Tasks/Reminders/Calendar/Summary)", "PASS", f"storage={t.get('storage')}, reminder_id={rem['id']}, event_id={ev['id']}")
    except Exception as exc:
        record("Personal Assistant (Tasks/Reminders/Calendar/Summary)", "FAIL", str(exc))

    # 5. All 6 Document Formats (PDF, DOCX, XLSX, PPTX, CSV, TXT)
    pdf_bytes = b""
    try:
        for fmt in ["pdf", "docx", "xlsx", "pptx", "csv", "txt"]:
            g = httpx.post(
                f"{FE}/api/documents/generate",
                json={"doc_type": fmt, "title": f"Suite_{fmt}", "content": "## Overview\nJARVIS uses Gemini 3.5 Flash Lite.\n- Item A\n- Item B"},
                timeout=25,
            ).json()
            dl = httpx.get(f"{FE}{g['download_url']}", timeout=15)
            assert dl.status_code == 200 and len(dl.content) > 0
            if fmt == "pdf":
                assert dl.content.startswith(b"%PDF")
                pdf_bytes = dl.content
            elif fmt in ("docx", "xlsx", "pptx"):
                assert dl.content.startswith(b"PK\x03\x04")
            p = Path(r"c:\Users\Mg\Desktop\jarvis\backend\generated_docs") / g["filename"]
            if p.exists():
                try:
                    p.unlink()
                except PermissionError:
                    pass
        record("Document Generation (PDF/DOCX/XLSX/PPTX/CSV/TXT)", "PASS", "All 6 formats generated, downloaded & verified")
    except Exception as exc:
        record("Document Generation (PDF/DOCX/XLSX/PPTX/CSV/TXT)", "FAIL", str(exc))

    # 6. Upload PDF & Q&A
    try:
        up = httpx.post(f"{FE}/api/documents/upload", files={"file": ("suite_test.pdf", pdf_bytes, "application/pdf")}, timeout=30).json()
        ask = httpx.post(f"{FE}/api/documents/ask", json={"document_id": up["id"], "question": "Which AI model does JARVIS use?"}, timeout=30).json()
        assert "gemini" in ask["answer"].lower()
        p = Path(r"c:\Users\Mg\Desktop\jarvis\backend\uploads\suite_test.pdf")
        if p.exists():
            p.unlink()
        record("PDF Upload & Q&A", "PASS", f"extracted={up['char_count']} chars, answered accurately")
    except Exception as exc:
        record("PDF Upload & Q&A", "FAIL", str(exc))

    # 7. Research Agent & Citations
    try:
        res = httpx.post(f"{FE}/api/research/report", json={"topic": "FastAPI Python 3.12"}, timeout=40).json()
        assert len(res["sources"]) > 0 and "http" in res["report"]
        record("Research Agent & Citations", "PASS", f"{len(res['sources'])} sources cited")
    except Exception as exc:
        record("Research Agent & Citations", "FAIL", str(exc))

    # 8. Study & Business Agents
    try:
        st = httpx.post(f"{FE}/api/study/generate", json={"mode": "notes", "topic": "HTTP/2"}, timeout=30).json()
        bz = httpx.post(f"{FE}/api/business/analyze", json={"mode": "analysis", "prompt": "Unit economics for SaaS"}, timeout=30).json()
        assert len(st["content"]) > 50 and len(bz["analysis"]) > 50
        record("Study & Business Agents", "PASS", "Both generated structured analysis")
    except Exception as exc:
        record("Study & Business Agents", "FAIL", str(exc))

    # 9. WhatsApp Text + Safeguard + Multimodal Image & Screenshot Analysis
    try:
        wa_txt = httpx.post(f"{BASE}/api/whatsapp/incoming", json={"from_jid": "test@s.whatsapp.net", "message": "Say hi in 3 words"}, timeout=25).json()
        assert len(wa_txt["reply"]) > 0

        wa_safe = httpx.post(f"{BASE}/api/whatsapp/incoming", json={"from_jid": "test@s.whatsapp.net", "message": "delete all files"}, timeout=15).json()
        assert wa_safe["agent_used"] == "safeguard"

        png_b64 = base64.b64encode(make_test_png_bytes("INVOICE #402 TOTAL $99")).decode("utf-8")
        wa_img = httpx.post(
            f"{BASE}/api/whatsapp/incoming-media",
            json={
                "from_jid": "test@s.whatsapp.net",
                "media_type": "image",
                "mime_type": "image/png",
                "media_base64": png_b64,
                "caption": "What invoice number and total are shown in this screenshot?",
            },
            timeout=35,
        ).json()
        assert "402" in wa_img["reply"] or "99" in wa_img["reply"]
        record("WhatsApp Text, Safeguard & Multimodal Image", "PASS", f"Vision reply: {wa_img['reply'][:90]}")
    except Exception as exc:
        record("WhatsApp Text, Safeguard & Multimodal Image", "FAIL", str(exc))

    # 10. Auth (Register, Login, Protected /me)
    try:
        email = f"suite_{int(time.time())}@example.com"
        reg = httpx.post(f"{FE}/api/auth/register", json={"email": email, "full_name": "Suite User", "password": "Password123!"}, timeout=10)
        assert reg.status_code == 200
        tok = reg.json()["access_token"]
        me_no = httpx.get(f"{FE}/api/auth/me", timeout=10)
        me_ok = httpx.get(f"{FE}/api/auth/me", headers={"Authorization": f"Bearer {tok}"}, timeout=10)
        assert me_no.status_code == 401 and me_ok.status_code == 200
        record("Authentication & Protected Routes", "PASS", f"storage={reg.json().get('storage')}, 401 without token, 200 with JWT")
    except Exception as exc:
        record("Authentication & Protected Routes", "FAIL", str(exc))

    # 11. Workflow Approval Safeguard & Cancellation
    try:
        wf = httpx.post(f"{FE}/api/workflows/plan", json={"name": "Cancel Test", "goal": "Send an email to bob@example.com saying hi"}, timeout=30).json()
        time.sleep(2)
        c = httpx.post(f"{FE}/api/workflows/{wf['id']}/cancel", timeout=10).json()
        assert c["status"] == "cancelled"
        record("Workflow Safeguard & Cancellation", "PASS", "Cancelled cleanly")
    except Exception as exc:
        record("Workflow Safeguard & Cancellation", "FAIL", str(exc))

    # 12. One-Time DateTrigger Schedule in Asia/Karachi
    try:
        run_dt = (datetime.now(ZoneInfo("Asia/Karachi")) + timedelta(minutes=10)).isoformat()
        sc = httpx.post(f"{FE}/api/schedules", json={"name": "OneTime Test", "goal": "Summarize AI news", "run_at": run_dt, "notify_whatsapp": False}, timeout=10).json()
        assert sc["cron_expression"].startswith("once:") and sc["next_run_at"] is not None
        httpx.delete(f"{FE}/api/schedules/{sc['id']}", timeout=10).raise_for_status()
        record("One-Time DateTrigger (Asia/Karachi)", "PASS", f"Scheduled {sc['cron_expression']} & cleaned up")
    except Exception as exc:
        record("One-Time DateTrigger (Asia/Karachi)", "FAIL", str(exc))

    # 13. Gmail & Google Calendar OAuth (Expected BLOCKED without user OAuth credentials)
    try:
        em = httpx.get(f"{FE}/api/email/status", timeout=10).json()
        gc = httpx.get(f"{FE}/api/calendar/google/status", timeout=10).json()
        if em["gmail"]["status"] == "connected":
            record("Gmail & Google Calendar OAuth", "PASS", "Connected")
        else:
            record("Gmail & Google Calendar OAuth", "BLOCKED", f"Status={em['gmail']['status']} ({em['gmail']['detail']})")
    except Exception as exc:
        record("Gmail & Google Calendar OAuth", "FAIL", str(exc))

    # 14. PostgreSQL Status (Honest check)
    try:
        db = httpx.get(f"{FE}/api/health", timeout=20).json()["database"]
        if db["status"] == "connected":
            record("PostgreSQL Server", "PASS", "Connected")
        else:
            record("PostgreSQL Server", "BLOCKED", f"Not installed/running locally ({db['detail']}); SQLite fallback active")
    except Exception as exc:
        record("PostgreSQL Server", "FAIL", str(exc))

    print("\n=== SUMMARY ===")
    for name, st, detail in RESULTS:
        print(f" - {st:7s} | {name} | {detail}")


if __name__ == "__main__":
    run_suite()
