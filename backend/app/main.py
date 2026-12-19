from contextlib import asynccontextmanager
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import assistant, auth, chat, documents, email, health, integrations, mobile, notifications, suites
from app.core.config import settings
from app.core.database import init_db
from app.services.workforce_scheduler import (
    start_workforce_scheduler,
    stop_workforce_scheduler,
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    ok, msg = await init_db()
    print(f"[JARVIS Backend] Database init: {ok} - {msg}")
    await start_workforce_scheduler()
    print("[JARVIS Backend] Persistent Workforce Scheduler started.")
    yield
    stop_workforce_scheduler()


app = FastAPI(
    title=settings.APP_NAME,
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.FRONTEND_URL, "http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router)
app.include_router(auth.router)
app.include_router(chat.router)
app.include_router(assistant.router)
app.include_router(documents.router)
app.include_router(email.router)
app.include_router(notifications.router)
app.include_router(suites.router)
app.include_router(integrations.router)
app.include_router(mobile.router)


@app.get("/")
async def root():
    return {"name": settings.APP_NAME, "status": "online", "docs": "/docs"}


@app.websocket("/ws/events")
async def websocket_events(websocket: WebSocket):
    await websocket.accept()
    try:
        await websocket.send_json({"type": "connected", "message": "JARVIS event stream active"})
        while True:
            data = await websocket.receive_text()
            await websocket.send_json({"type": "echo", "data": data})
    except WebSocketDisconnect:
        pass
