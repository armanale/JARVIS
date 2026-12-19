# JARVIS — Just A Rather Very Intelligent System

> **Your Personal AI. Your Digital Workforce.**

JARVIS is a full-stack autonomous AI personal assistant built with **React + TypeScript + Tailwind CSS**, **Python FastAPI**, **LangGraph**, **Google Gemini API (`gemini-3.5-flash-lite`)**, **SQLite** (with optional **PostgreSQL**), **APScheduler**, and **Baileys** for personal WhatsApp integration.

---

## Architecture & Technology Stack

| Layer | Technology | Purpose |
|---|---|---|
| **Frontend Web UI** | React 18, TypeScript, Vite, Tailwind CSS, Lucide Icons | Light-themed dashboard, chat, workforce panels, voice UI, document downloads |
| **Backend API** | Python FastAPI, Uvicorn, Pydantic v2 | REST APIs, WebSocket events, authentication, file upload/generation |
| **AI & Agent Orchestration** | LangGraph, LangChain Core, Google Gemini (`gemini-3.5-flash-lite`) | Supervisor routing to specialized agents and multimodal WhatsApp image vision |
| **Autonomous Workforce** | APScheduler (`SQLAlchemyJobStore`), SQLite (`jarvis_workforce.db`, `jarvis_scheduler.db`) | Persistent scheduled jobs, multi-step background workflows, retries & logs |
| **Primary Persistence** | Local SQLite (`jarvis_local.db`) + optional PostgreSQL (`SQLAlchemy` async) | Users, tasks, reminders, calendar events, conversations, notifications, summaries |
| **WhatsApp Bridge** | Node.js, TypeScript, Express, `@whiskeysockets/baileys` | Personal WhatsApp Web pairing via QR, incoming text/image handling, proactive alerts |
| **Document Engine** | `reportlab`, `python-docx`, `openpyxl`, `python-pptx`, `pypdf` | Generation & analysis of PDF, DOCX, XLSX, PPTX, CSV, TXT |
| **Web Research** | `ddgs` (DuckDuckGo Search) + `beautifulsoup4` + `httpx` | Live web search, source inspection, cited reports |

---

## Project Structure

```text
jarvis/
├── backend/                  # FastAPI + LangGraph + SQLite/PostgreSQL + Scheduler + Docs
│   ├── app/
│   │   ├── agents/           # Supervisor & specialized LangGraph agents
│   │   ├── api/routes/       # REST endpoints (auth, chat, assistant, documents, email, etc.)
│   │   ├── core/             # Config, security (JWT/bcrypt), database
│   │   └── services/         # Local SQLite store, workforce queue, scheduler, doc generator
│   ├── requirements.txt
│   └── Dockerfile
├── frontend/                 # React + TypeScript + Vite + Tailwind CSS
│   ├── src/components/       # Dashboard & module panels
│   ├── package.json
│   └── vercel.json
├── whatsapp-service/         # Node.js + Baileys personal WhatsApp bridge
│   ├── src/index.ts
│   ├── package.json
│   └── Dockerfile
├── mobile/                   # React Native + Expo companion app (optional)
├── scripts/                  # Process launcher helpers
├── START_JARVIS.bat          # Start Backend, Frontend, and WhatsApp Bridge independently
├── STOP_JARVIS.bat           # Stop all running JARVIS services by port
├── CHECK_JARVIS.bat          # Live status & health check
├── render.yaml               # Render cloud deployment blueprint
├── docker-compose.yml        # Docker Compose setup for 24/7 VPS hosting
└── .env.example              # Safe environment variable template
```

---

## Installation & Local Setup

### Prerequisites
- **Python 3.11+**
- **Node.js 20+** and **npm**
- **Google Gemini API Key** (from Google AI Studio)

### 1. Configure Environment Variables
```powershell
copy .env.example .env
```
Edit `.env` and set your `GEMINI_API_KEY` and `JWT_SECRET_KEY`. Never commit `.env` to Git.

### 2. Backend Setup
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
```

### 3. Frontend & WhatsApp Bridge Setup
```powershell
cd frontend
npm install

cd ..\whatsapp-service
npm install
```

### 4. Start JARVIS (Independent Windows Processes)
From the project root (`C:\Users\Mg\Desktop\jarvis`):
```powershell
.\START_JARVIS.bat
```
- Web Dashboard: `http://localhost:5173`
- Backend API & Docs: `http://127.0.0.1:8000/docs`
- WhatsApp Bridge: `http://127.0.0.1:3001`
- Logs: `logs\backend.log`, `logs\frontend.log`, `logs\whatsapp.log`

To check status or stop all services:
```powershell
.\CHECK_JARVIS.bat
.\STOP_JARVIS.bat
```

---

## Features Overview
See [FEATURES.md](FEATURES.md) for the complete module-by-module breakdown, and [PROJECT_REPORT.md](PROJECT_REPORT.md) for the engineering audit and verification status.

---

## Known Limitations
1. **Local Execution vs. 24/7 Availability**: When running locally via `START_JARVIS.bat`, services run on your PC and stop if the laptop is shut down or put to sleep. For 24/7 uptime, deploy using [DEPLOYMENT_GUIDE.md](DEPLOYMENT_GUIDE.md).
2. **Gmail / Google Calendar OAuth**: Requires user-supplied `GOOGLE_OAUTH_CLIENT_ID` and `GOOGLE_OAUTH_CLIENT_SECRET` (or SMTP credentials) in `.env` before email/calendar actions can execute.
3. **WhatsApp Pairing**: Requires scanning the QR code from your personal WhatsApp app (`Linked Devices`) when the Baileys bridge starts for the first time or after disconnecting.
4. **PostgreSQL Optional**: Local SQLite (`jarvis_local.db`) is the active primary persistence engine when PostgreSQL is not running locally.
