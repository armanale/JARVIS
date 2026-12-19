import base64
import mimetypes
from email.message import EmailMessage
from pathlib import Path
from typing import Optional
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import Flow
from googleapiclient.discovery import build

from app.core.config import settings

GMAIL_SCOPES = [
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/gmail.send",
    "https://www.googleapis.com/auth/gmail.compose",
    "https://www.googleapis.com/auth/calendar.readonly",
    "https://www.googleapis.com/auth/calendar.events",
]


def is_gmail_oauth_configured() -> bool:
    return bool(settings.GOOGLE_OAUTH_CLIENT_ID and settings.GOOGLE_OAUTH_CLIENT_SECRET)


def _client_config() -> dict:
    return {
        "web": {
            "client_id": settings.GOOGLE_OAUTH_CLIENT_ID,
            "client_secret": settings.GOOGLE_OAUTH_CLIENT_SECRET,
            "auth_uri": "https://accounts.google.com/o/oauth2/auth",
            "token_uri": "https://oauth2.googleapis.com/token",
            "redirect_uris": [settings.GOOGLE_OAUTH_REDIRECT_URI],
        }
    }


def load_gmail_credentials() -> Optional[Credentials]:
    token_path = Path(settings.GMAIL_TOKEN_PATH)
    if not token_path.exists():
        return None
    creds = Credentials.from_authorized_user_file(str(token_path), GMAIL_SCOPES)
    if creds and creds.expired and creds.refresh_token:
        creds.refresh(Request())
        token_path.write_text(creds.to_json(), encoding="utf-8")
    return creds if creds and creds.valid else None


def get_gmail_profile_email() -> Optional[str]:
    creds = load_gmail_credentials()
    if not creds:
        return None
    try:
        service = build("gmail", "v1", credentials=creds)
        profile = service.users().getProfile(userId="me").execute()
        return profile.get("emailAddress")
    except Exception:
        return None


def get_gmail_status() -> dict:
    creds = load_gmail_credentials()
    if creds:
        email_addr = get_gmail_profile_email()
        return {
            "status": "connected",
            "provider": "gmail_oauth",
            "email": email_addr,
            "detail": f"Gmail OAuth2 authenticated ({email_addr or 'active'})",
        }
    if is_gmail_oauth_configured():
        return {
            "status": "oauth_ready",
            "provider": "gmail_oauth",
            "email": None,
            "detail": "OAuth credentials configured. Click 'Connect Gmail' to authorize.",
        }
    return {
        "status": "unconfigured",
        "provider": "gmail_oauth",
        "email": None,
        "detail": "GOOGLE_OAUTH_CLIENT_ID and GOOGLE_OAUTH_CLIENT_SECRET not set in .env",
    }


def get_gmail_auth_url() -> str:
    if not is_gmail_oauth_configured():
        raise RuntimeError(
            "Set GOOGLE_OAUTH_CLIENT_ID and GOOGLE_OAUTH_CLIENT_SECRET in .env first."
        )
    flow = Flow.from_client_config(
        _client_config(),
        scopes=GMAIL_SCOPES,
        redirect_uri=settings.GOOGLE_OAUTH_REDIRECT_URI,
    )
    auth_url, _ = flow.authorization_url(
        access_type="offline",
        include_granted_scopes="true",
        prompt="consent",
    )
    return auth_url


def exchange_gmail_code(code: str) -> dict:
    flow = Flow.from_client_config(
        _client_config(),
        scopes=GMAIL_SCOPES,
        redirect_uri=settings.GOOGLE_OAUTH_REDIRECT_URI,
    )
    flow.fetch_token(code=code)
    creds = flow.credentials
    Path(settings.GMAIL_TOKEN_PATH).write_text(creds.to_json(), encoding="utf-8")
    return {"connected": True}


def _extract_plain_body(payload: dict) -> str:
    if not payload:
        return ""
    if payload.get("mimeType") == "text/plain" and payload.get("body", {}).get("data"):
        raw = payload["body"]["data"]
        return base64.urlsafe_b64decode(raw).decode("utf-8", errors="replace")
    for part in payload.get("parts", []):
        txt = _extract_plain_body(part)
        if txt:
            return txt
    return ""


def list_gmail_messages(query: str = "", max_results: int = 10, include_body: bool = False) -> list[dict]:
    creds = load_gmail_credentials()
    if not creds:
        raise RuntimeError("Gmail is not connected. Authorize via Google OAuth first.")

    service = build("gmail", "v1", credentials=creds)
    res = (
        service.users()
        .messages()
        .list(userId="me", q=query or None, maxResults=max_results)
        .execute()
    )
    items = []
    for m in res.get("messages", []):
        fmt = "full" if include_body else "metadata"
        detail = (
            service.users()
            .messages()
            .get(
                userId="me",
                id=m["id"],
                format=fmt,
                metadataHeaders=["From", "Subject", "Date"] if not include_body else None,
            )
            .execute()
        )
        headers = {
            h["name"]: h["value"]
            for h in detail.get("payload", {}).get("headers", [])
        }
        entry = {
            "id": m["id"],
            "thread_id": detail.get("threadId"),
            "from": headers.get("From", ""),
            "subject": headers.get("Subject", "(No Subject)"),
            "date": headers.get("Date", ""),
            "snippet": detail.get("snippet", ""),
        }
        if include_body:
            entry["body"] = _extract_plain_body(detail.get("payload", {}))[:4000]
        items.append(entry)
    return items


def create_gmail_draft(to_email: str, subject: str, body: str) -> dict:
    creds = load_gmail_credentials()
    if not creds:
        raise RuntimeError("Gmail is not connected. Authorize via Google OAuth first.")
    service = build("gmail", "v1", credentials=creds)
    msg = EmailMessage()
    msg["To"] = to_email
    msg["Subject"] = subject
    msg.set_content(body)
    raw = base64.urlsafe_b64encode(msg.as_bytes()).decode("utf-8")
    draft = service.users().drafts().create(userId="me", body={"message": {"raw": raw}}).execute()
    return {"draft_id": draft.get("id"), "to": to_email, "subject": subject}


def send_gmail_message(
    to_email: str | list[str],
    subject: str,
    body: str,
    cc_emails: Optional[list[str]] = None,
    bcc_emails: Optional[list[str]] = None,
    attachment_paths: Optional[list[Path]] = None,
) -> dict:
    creds = load_gmail_credentials()
    if not creds:
        raise RuntimeError("Gmail is not connected. Authorize via Google OAuth first.")

    service = build("gmail", "v1", credentials=creds)
    msg = EmailMessage()
    to_list = [to_email] if isinstance(to_email, str) else list(to_email)
    if to_list:
        msg["To"] = ", ".join(to_list)
    if cc_emails:
        msg["Cc"] = ", ".join(cc_emails)
    if bcc_emails:
        msg["Bcc"] = ", ".join(bcc_emails)
    msg["Subject"] = subject
    msg.set_content(body)

    for path in attachment_paths or []:
        if path.exists() and path.is_file():
            ctype, _ = mimetypes.guess_type(str(path))
            maintype, subtype = (ctype or "application/octet-stream").split("/", 1)
            msg.add_attachment(
                path.read_bytes(),
                maintype=maintype,
                subtype=subtype,
                filename=path.name,
            )

    raw = base64.urlsafe_b64encode(msg.as_bytes()).decode("utf-8")
    sent = service.users().messages().send(userId="me", body={"raw": raw}).execute()
    msg_id = sent.get("id") if isinstance(sent, dict) else None
    if not msg_id:
        raise RuntimeError("Gmail API did not confirm submission with a message ID.")
    return {
        "sent": True,
        "message_id": msg_id,
        "thread_id": sent.get("threadId"),
        "to": to_list,
        "cc": cc_emails or [],
        "bcc": bcc_emails or [],
        "subject": subject,
    }


def list_google_calendar_events(max_results: int = 10) -> list[dict]:
    creds = load_gmail_credentials()
    if not creds:
        raise RuntimeError("Google OAuth is not connected. Authorize via Google OAuth first.")
    service = build("calendar", "v3", credentials=creds)
    res = (
        service.events()
        .list(calendarId="primary", maxResults=max_results, singleEvents=True, orderBy="startTime")
        .execute()
    )
    return [
        {
            "id": ev.get("id"),
            "title": ev.get("summary", "(No Title)"),
            "start_time": ev.get("start", {}).get("dateTime") or ev.get("start", {}).get("date"),
            "end_time": ev.get("end", {}).get("dateTime") or ev.get("end", {}).get("date"),
            "location": ev.get("location"),
        }
        for ev in res.get("items", [])
    ]


def create_google_calendar_event(
    title: str, start_time: str, end_time: Optional[str] = None, description: Optional[str] = None
) -> dict:
    creds = load_gmail_credentials()
    if not creds:
        raise RuntimeError("Google OAuth is not connected. Authorize via Google OAuth first.")
    service = build("calendar", "v3", credentials=creds)
    body = {
        "summary": title,
        "description": description or "",
        "start": {"dateTime": start_time},
        "end": {"dateTime": end_time or start_time},
    }
    created = service.events().insert(calendarId="primary", body=body).execute()
    return {"created": True, "id": created.get("id"), "title": created.get("summary")}
