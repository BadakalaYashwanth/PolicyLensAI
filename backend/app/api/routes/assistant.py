"""Step 8 assistant endpoints (owner-scoped, analysis-bound)."""

import json

from fastapi import APIRouter, Depends, Query
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.exceptions import ApiError, not_found
from app.database.models.analysis import Analysis
from app.database.models.assistant_conversation import AssistantConversation, AssistantMessage
from app.database.models.insurance_finding import InsuranceFinding
from app.database.models.user import User
from app.database.session import get_db
from app.schemas.assistant import (
    ConversationCreate,
    ConversationDetailOut,
    ConversationOut,
    EvidenceRefOut,
    MessageOut,
    SendMessageRequest,
    SendMessageResponse,
)
from app.services import analysis_service, document_service
from app.services.assistant import _FOLLOWUP_TEMPLATES, answer_question

router = APIRouter(prefix="/assistant", tags=["assistant"])


def _suggestions_for(categories: set[str], language: str = "en") -> list[str]:
    from app.services.translation_service import localize_followup

    out = []
    for cat in ("waiting_period", "co_payment", "deductible", "room_rent_limit",
                "sub_limit", "exclusion", "claim_condition", "coverage"):
        if cat in categories:
            out.append(localize_followup(language, cat) or _FOLLOWUP_TEMPLATES[cat])
    return out[:4]


async def _doc_suggestions(db, analysis_id: str, language: str = "en") -> list[str]:
    cats = {
        row[0]
        for row in (
            await db.execute(
                select(InsuranceFinding.category)
                .where(InsuranceFinding.analysis_id == analysis_id)
                .distinct()
            )
        ).all()
    }
    return _suggestions_for(cats, language)


def _message_out(m: AssistantMessage) -> MessageOut:
    meta: dict = {}
    if m.metadata_json:
        try:
            meta = json.loads(m.metadata_json)
        except (TypeError, ValueError):
            meta = {}
    return MessageOut(
        id=m.id,
        conversation_id=m.conversation_id,
        role=m.role,
        content=m.content,
        intent=m.intent,
        evidence_status=m.evidence_status,
        explanation=meta.get("explanation"),
        evidence=[EvidenceRefOut(**e) for e in meta.get("evidence", [])],
        limitations=meta.get("limitations", []),
        follow_up_suggestions=meta.get("follow_up_suggestions", []),
        explanation_method=meta.get("explanation_method"),
        model_version=meta.get("model_version"),
        language=getattr(m, "language", None) or meta.get("language") or "en",
        translation_status=meta.get("translation_status"),
        created_at=m.created_at.isoformat() if m.created_at else None,
    )


def _conversation_out(c: AssistantConversation, suggestions: list[str] | None = None) -> ConversationOut:
    return ConversationOut(
        id=c.id,
        document_id=c.document_id,
        analysis_id=c.analysis_id,
        title=c.title,
        language=getattr(c, "language", None) or "en",
        created_at=c.created_at.isoformat() if c.created_at else None,
        updated_at=c.updated_at.isoformat() if c.updated_at else None,
        initial_suggestions=suggestions or [],
    )


async def _owned_conversation(db, conversation_id: str, user_id: str) -> AssistantConversation:
    c = await db.scalar(
        select(AssistantConversation).where(
            AssistantConversation.id == conversation_id,
            AssistantConversation.user_id == user_id,
        )
    )
    if c is None:
        raise not_found("Conversation")
    return c


@router.post("/conversations", response_model=ConversationOut, status_code=201)
async def create_conversation(
    payload: ConversationCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    document = await document_service.get_owned_document(
        db, document_id=payload.document_id, owner_id=current_user.id
    )
    if payload.analysis_id:
        analysis = await db.scalar(
            select(Analysis).where(
                Analysis.id == payload.analysis_id,
                Analysis.document_id == document.id,
                Analysis.owner_id == current_user.id,
            )
        )
        if analysis is None:
            raise not_found("Analysis")
    else:
        analysis = await analysis_service.get_latest_analysis(
            db, document_id=document.id, owner_id=current_user.id
        )
        if analysis is None:
            raise not_found("Analysis")
    if analysis.extraction_status not in ("completed", "review_required"):
        raise ApiError(
            409, "extraction_not_ready",
            "Text extraction must finish before the assistant can answer questions about this document.",
        )
    from app.services.translation_service import validate_language

    # Step 14: explicit choice wins; otherwise the saved preference.
    language = validate_language(
        payload.language or getattr(current_user, "preferred_language", None)
    )
    conv = AssistantConversation(
        user_id=current_user.id, document_id=document.id, analysis_id=analysis.id,
        language=language,
    )
    db.add(conv)
    await db.flush()
    return _conversation_out(conv, await _doc_suggestions(db, analysis.id, language))


@router.get("/conversations", response_model=list[ConversationOut])
async def list_conversations(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    document_id: str | None = Query(None),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    stmt = (
        select(AssistantConversation)
        .where(AssistantConversation.user_id == current_user.id)
        .order_by(AssistantConversation.updated_at.desc())
    )
    if document_id:
        stmt = stmt.where(AssistantConversation.document_id == document_id)
    rows = await db.scalars(stmt.offset((page - 1) * page_size).limit(page_size))
    return [_conversation_out(c) for c in rows]


@router.get("/conversations/{conversation_id}", response_model=ConversationDetailOut)
async def get_conversation(
    conversation_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    conv = await _owned_conversation(db, conversation_id, current_user.id)
    messages = await db.scalars(
        select(AssistantMessage)
        .where(AssistantMessage.conversation_id == conv.id)
        .order_by(AssistantMessage.created_at.asc())
    )
    return ConversationDetailOut(
        conversation=_conversation_out(
            conv,
            await _doc_suggestions(db, conv.analysis_id, getattr(conv, "language", None) or "en"),
        ),
        messages=[_message_out(m) for m in messages],
    )


@router.post("/conversations/{conversation_id}/messages", response_model=SendMessageResponse)
async def send_message(
    conversation_id: str,
    payload: SendMessageRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    conv = await _owned_conversation(db, conversation_id, current_user.id)
    user_msg, assistant_msg = await answer_question(
        db, conversation=conv, question_raw=payload.content, language=payload.language
    )
    return SendMessageResponse(
        user_message=_message_out(user_msg),
        assistant_message=_message_out(assistant_msg),
    )


@router.delete("/conversations/{conversation_id}", status_code=204)
async def delete_conversation(
    conversation_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    conv = await _owned_conversation(db, conversation_id, current_user.id)
    await db.execute(
        delete(AssistantMessage).where(AssistantMessage.conversation_id == conv.id)
    )
    await db.execute(
        delete(AssistantConversation).where(AssistantConversation.id == conv.id)
    )
    return None
