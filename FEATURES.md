# JARVIS — Implemented Features

## 1. Core AI & Autonomous Workforce
- **LangGraph Supervisor & Specialized Agents** (`backend/app/agents/`): Routes natural-language requests to Personal Assistant, Research, Document, Study, Business, Email, Calendar, Automation, and WhatsApp agents.
- **Google Gemini Integration**: Uses `gemini-3.5-flash-lite` via `google-genai` and `langchain-google-genai`.
- **Autonomous Task Queue & Persistent Scheduler** (`backend/app/services/workforce_scheduler.py`, `jarvis_scheduler.db`, `jarvis_workforce.db`):
  - One-time and recurring scheduled tasks in `Asia/Karachi` timezone.
  - Multi-step workflow execution with step tracking, execution logs, retries, and cancellation.
  - Survives backend restarts using SQLite job store.

## 2. Personal Assistant & Daily Briefing
- **Tasks, Reminders & Calendar Events**: Stored persistently in `jarvis_local.db` (or PostgreSQL if configured).
- **Daily Executive Briefing**: Summarizes actual stored tasks, reminders, and calendar events for the current `Asia/Karachi` date without fabricating records.

## 3. Research, Study & Business Agents
- **Research Agent**: Live web search (`ddgs`) + page inspection (`beautifulsoup4`/`httpx`) with clickable source URLs and exportable reports.
- **Study Agent**: Concept explanations, lecture/PDF analysis, practice quizzes, study schedules, and verified step-by-step math explanations.
- **Business Agent**: Market/competitor research, business planning, and structured spreadsheet/report generation.

## 4. Document Intelligence
- **Upload & Q&A**: Upload PDF, DOCX, XLSX, and TXT files (`pypdf`, `python-docx`, `openpyxl`) and ask questions about their contents.
- **Document Generation**: Downloadable **PDF** (`reportlab`), **DOCX** (`python-docx`), **XLSX** (`openpyxl`), **PPTX** (`python-pptx`), **CSV**, and **TXT** files.

## 5. Personal WhatsApp Integration (Baileys)
- **QR Pairing**: Direct personal WhatsApp Web connection (`whatsapp-service/src/index.ts`) — no WhatsApp Business Cloud API required.
- **Incoming Text & Multimodal Image Understanding**: Analyzes incoming photos/screenshots with Gemini Vision and replies contextually.
- **Private Command Center & Safeguards**: Distinguishes authorized personal commands from ordinary contact messages, with confirmation (`SEND`/`CANCEL`) for sensitive actions.
- **Proactive Notifications & Document Delivery**: Sends autonomous workflow completion messages and generated documents when connected.

## 6. Email & Calendar Integrations (Configuration Required)
- **Gmail OAuth 2.0 & SMTP**: Endpoints and UI for Gmail reading, summarization, search, drafting, bulk preview, and explicit approval before sending. *(Requires `GOOGLE_OAUTH_CLIENT_ID` / `GOOGLE_OAUTH_CLIENT_SECRET` or `SMTP_*` credentials in `.env`.)*
- **Google Calendar**: OAuth2 event listing and creation. *(Requires Google OAuth credentials.)*

## 7. Voice Assistant & Web Dashboard
- **Web Voice Interface**: Browser Web Speech API speech recognition and text-to-speech playback.
- **Light-Themed React Dashboard** (`frontend/src/components/`): Overview, Chat, Personal Assistant, Research & Business, Documents & Study, Workflows, WhatsApp, Email, and Notifications with live health telemetry.

## 8. Authentication & Security
- **JWT + bcrypt Authentication** (`backend/app/api/routes/auth.py`, `backend/app/core/security.py`): Register, login, refresh token, and logout endpoints backed by SQLite/PostgreSQL.
- **Secret Isolation**: All API keys and OAuth secrets remain in `.env` on the backend and are never exposed in frontend code.
