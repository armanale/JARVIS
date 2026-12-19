from pathlib import Path
from dotenv import load_dotenv
from pydantic_settings import BaseSettings, SettingsConfigDict


ROOT_DIR = Path(__file__).resolve().parents[3]
BACKEND_DIR = Path(__file__).resolve().parents[2]

# Ensure project-root .env is loaded into environment reliably when starting from backend/
load_dotenv(ROOT_DIR / ".env", override=False, encoding="utf-8-sig")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=[str(ROOT_DIR / ".env"), str(BACKEND_DIR / ".env")],
        env_file_encoding="utf-8-sig",
        extra="ignore",
    )

    APP_NAME: str = "JARVIS Autonomous AI"
    APP_ENV: str = "development"
    BACKEND_HOST: str = "0.0.0.0"
    BACKEND_PORT: int = 8000
    FRONTEND_URL: str = "http://localhost:5173"
    GENERATED_DOCS_DIR: str = str(BACKEND_DIR / "generated_docs")
    UPLOADS_DIR: str = str(BACKEND_DIR / "uploads")
    GMAIL_TOKEN_PATH: str = str(BACKEND_DIR / "gmail_token.json")

    # Security & JWT Auth
    JWT_SECRET_KEY: str = "jarvis-dev-secret-change-in-production"
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_HOURS: int = 72

    # PostgreSQL
    DATABASE_URL: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/jarvis"

    # Google Gemini API (Google AI Studio)
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-3.5-flash-lite"

    # Google Gmail OAuth2
    GOOGLE_OAUTH_CLIENT_ID: str = ""
    GOOGLE_OAUTH_CLIENT_SECRET: str = ""
    GOOGLE_OAUTH_REDIRECT_URI: str = "http://localhost:8000/api/email/oauth/callback"

    # Baileys Personal WhatsApp Service
    WHATSAPP_SERVICE_URL: str = "http://localhost:3001"
    WHATSAPP_WS_URL: str = "ws://localhost:3001"
    WHATSAPP_WEBHOOK_SECRET: str = "change-me-local-secret"

    # Email (SMTP/IMAP)
    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM_EMAIL: str = ""
    IMAP_HOST: str = ""
    IMAP_PORT: int = 993

    # Search
    TAVILY_API_KEY: str = ""


settings = Settings()
Path(settings.GENERATED_DOCS_DIR).mkdir(parents=True, exist_ok=True)
Path(settings.UPLOADS_DIR).mkdir(parents=True, exist_ok=True)
