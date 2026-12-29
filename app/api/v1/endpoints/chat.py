"""Conversational AI chat session and message endpoints."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.dependencies import get_optional_user
from app.config.settings import get_settings
from app.database.models import ChatMessage, ChatSession, User
from app.database.session import get_db
from app.schemas.api_schemas import ChatMessageRequest, ChatSessionCreateRequest
from chatbot.response_generator import answer_question

router = APIRouter(prefix="/chat", tags=["Conversational AI"])


@router.post("/sessions")
def create_chat_session(
    payload: ChatSessionCreateRequest,
    user: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    session = ChatSession(
        session_token=uuid.uuid4().hex,
        user_id=user.id if user else None,
        title=(payload.title or "New Employment Inquiry")[:200],
        provider_used=settings.llm_provider,
    )
    db.add(session)
    db.commit()
    db.refresh(session)
    return {
        "id": session.id,
        "session_token": session.session_token,
        "title": session.title,
        "provider_used": session.provider_used,
        "created_at": session.created_at.isoformat(),
    }


@router.post("/messages")
def post_chat_message(payload: ChatMessageRequest, db: Session = Depends(get_db)):
    session = db.get(ChatSession, payload.session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Chat session not found.")

    user_msg = ChatMessage(session_id=session.id, role="user", content=payload.content.strip())
    db.add(user_msg)
    db.flush()

    settings = get_settings()
    reply = answer_question(db, payload.content, settings)
    session.provider_used = reply["provider"]
    if session.title == "New Employment Inquiry":
        session.title = payload.content.strip()[:80]

    assistant_msg = ChatMessage(
        session_id=session.id,
        role="assistant",
        content=reply["content"],
        intent=reply["intent"],
        provider=reply["provider"],
        evidence=reply["evidence"],
        citations=reply["citations"],
        chart_payload=reply["chart_payload"],
        uncertainty_note=reply["uncertainty_note"],
    )
    db.add(assistant_msg)
    db.commit()
    db.refresh(assistant_msg)

    return {
        "id": assistant_msg.id,
        "session_id": session.id,
        "role": "assistant",
        "content": assistant_msg.content,
        "intent": assistant_msg.intent,
        "provider": assistant_msg.provider,
        "evidence": assistant_msg.evidence,
        "citations": assistant_msg.citations,
        "chart_payload": assistant_msg.chart_payload,
        "links": reply.get("links", []),
        "uncertainty_note": assistant_msg.uncertainty_note,
        "created_at": assistant_msg.created_at.isoformat(),
    }


@router.get("/sessions/{session_id}")
def get_chat_session(session_id: int, db: Session = Depends(get_db)):
    session = db.get(ChatSession, session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Chat session not found.")
    messages = db.scalars(
        select(ChatMessage).where(ChatMessage.session_id == session_id).order_by(ChatMessage.id)
    ).all()
    return {
        "id": session.id,
        "title": session.title,
        "provider_used": session.provider_used,
        "messages": [
            {
                "id": m.id,
                "role": m.role,
                "content": m.content,
                "intent": m.intent,
                "provider": m.provider,
                "citations": m.citations,
                "chart_payload": m.chart_payload,
                "uncertainty_note": m.uncertainty_note,
                "created_at": m.created_at.isoformat(),
            }
            for m in messages
        ],
    }
