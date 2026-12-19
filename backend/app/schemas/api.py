from datetime import datetime
from typing import Any, Optional
from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1)
    conversation_id: Optional[int] = None
    preferred_agent: Optional[str] = None  # auto | research | document | email | calendar | study | business | automation | whatsapp


class ChatResponse(BaseModel):
    conversation_id: Optional[int] = None
    reply: str
    agent_used: str
    artifacts: list[dict[str, Any]] = []
    trace: list[str] = []


class DocumentGenerateRequest(BaseModel):
    doc_type: str = Field(..., pattern="^(pdf|docx|xlsx|pptx|csv|txt)$")
    title: str = Field(..., min_length=1, max_length=200)
    content: Optional[str] = None
    prompt: Optional[str] = None
    structured_data: Optional[dict[str, Any]] = None


class EmailSendRequest(BaseModel):
    to_email: str
    subject: str
    body: str


class CalendarEventCreate(BaseModel):
    title: str
    description: Optional[str] = None
    start_time: datetime
    end_time: Optional[datetime] = None
    location: Optional[str] = None


class AutomationCreate(BaseModel):
    name: str
    prompt_instruction: str
    cron_expression: str = "0 9 * * *"
    target_channel: str = "dashboard"
    target_recipient: Optional[str] = None


class WhatsAppSendRequest(BaseModel):
    to: str  # phone number with country code or JID
    message: str


class WhatsAppIncomingRequest(BaseModel):
    from_jid: str
    sender_name: Optional[str] = None
    message: str
    message_id: Optional[str] = None
    is_owner: bool = False
