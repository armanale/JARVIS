from fastapi import APIRouter
from sqlalchemy import select

from app.agents.graph import jarvis_graph
from app.core.database import AsyncSessionLocal
from app.models.entities import Conversation, Message
from app.schemas.api import ChatRequest, ChatResponse
from app.services.local_store import local_append_turn, local_get_history

router = APIRouter(prefix="/api/chat", tags=["Chat"])


@router.post("", response_model=ChatResponse)
async def chat_with_jarvis(payload: ChatRequest):
    history: list[dict[str, str]] = []
    conv_id = payload.conversation_id
    pg_ok = True

    try:
        async with AsyncSessionLocal() as db:
            if conv_id is None:
                conv = Conversation(title=payload.message[:60])
                db.add(conv)
                await db.commit()
                await db.refresh(conv)
                conv_id = conv.id
            else:
                stmt = (
                    select(Message)
                    .where(Message.conversation_id == conv_id)
                    .order_by(Message.created_at.asc())
                    .limit(12)
                )
                rows = (await db.execute(stmt)).scalars().all()
                history = [{"role": m.role, "content": m.content} for m in rows]

            db.add(Message(conversation_id=conv_id, role="user", content=payload.message))
            await db.commit()
    except Exception:
        pg_ok = False
        if conv_id is not None:
            history = local_get_history(conv_id)

    initial_state = {
        "user_input": payload.message,
        "preferred_agent": payload.preferred_agent,
        "selected_agent": "general",
        "history": history,
        "response": "",
        "artifacts": [],
        "trace": [],
    }
    result = await jarvis_graph.ainvoke(initial_state)

    if pg_ok and conv_id is not None:
        try:
            async with AsyncSessionLocal() as db:
                db.add(
                    Message(
                        conversation_id=conv_id,
                        role="assistant",
                        content=result["response"],
                        agent_used=result["selected_agent"],
                        metadata_json={"artifacts": result.get("artifacts", [])},
                    )
                )
                await db.commit()
        except Exception:
            pass
    else:
        conv_id = local_append_turn(
            conv_id, payload.message, result["response"], result["selected_agent"]
        )

    return ChatResponse(
        conversation_id=conv_id,
        reply=result["response"],
        agent_used=result["selected_agent"],
        artifacts=result.get("artifacts", []),
        trace=result.get("trace", []),
    )


@router.get("/conversations")
async def list_conversations():
    try:
        async with AsyncSessionLocal() as db:
            stmt = select(Conversation).order_by(Conversation.updated_at.desc()).limit(30)
            convs = (await db.execute(stmt)).scalars().all()
            return {
                "database_connected": True,
                "conversations": [
                    {"id": c.id, "title": c.title, "updated_at": c.updated_at.isoformat()}
                    for c in convs
                ],
            }
    except Exception as exc:
        return {"database_connected": False, "detail": str(exc), "conversations": []}
