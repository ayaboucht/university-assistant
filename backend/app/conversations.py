"""Routes de consultation et de gestion de ses propres conversations."""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from http import HTTPStatus
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, ConfigDict, StringConstraints, field_validator
from sqlalchemy import and_, delete, select, tuple_, update
from sqlalchemy.orm import Session
from sqlalchemy.sql.elements import ColumnElement

from .db import get_db
from .dependencies import get_current_user
from .errors import ApiError, ErrorResponse
from .models import Conversation, Document, Message, MessageRole, User
from .rag_bridge import RagGateway, get_rag_gateway

router = APIRouter(
    prefix="/conversations",
    tags=["conversations"],
    responses={
        HTTPStatus.UNAUTHORIZED: {"model": ErrorResponse},
        HTTPStatus.FORBIDDEN: {"model": ErrorResponse},
        HTTPStatus.SERVICE_UNAVAILABLE: {"model": ErrorResponse},
    },
)

CONVERSATION_ERRORS = {
    HTTPStatus.NOT_FOUND: {"model": ErrorResponse},
    HTTPStatus.UNPROCESSABLE_ENTITY: {"model": ErrorResponse},
}
RENAME_TITLE_MAX_LENGTH = 120
CONVERSATION_HISTORY_LIMIT = 10
MESSAGE_ORDER = (Message.created_at, Message.role == MessageRole.ASSISTANT, Message.id)


class ConversationCreate(BaseModel):
    """Titre choisi par l’utilisateur pour sa nouvelle conversation."""

    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class ConversationRename(BaseModel):
    """Nouveau titre de la conversation du propriétaire."""

    model_config = ConfigDict(extra="forbid")
    title: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True, min_length=1, max_length=RENAME_TITLE_MAX_LENGTH
        ),
    ]


class ConversationSummary(BaseModel):
    """Informations nécessaires à la liste et à la navigation."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    title: str
    created_at: datetime
    updated_at: datetime


class MessageSource(BaseModel):
    """Document et passage cités dans une réponse enregistrée."""

    document_id: str
    document_name: str
    page: int | None
    excerpt: str


class MessageResponse(BaseModel):
    """Message utilisateur ou assistant tel qu’il figure dans l’historique."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    role: MessageRole
    content: str
    sources: list[MessageSource]
    is_grounded: bool
    abstained: bool
    created_at: datetime

    @field_validator("created_at")
    @classmethod
    def normalize_created_at(cls, value: datetime) -> datetime:
        """Conserve une représentation UTC même si le stockage omet le fuseau."""
        return (
            value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)
        )


class ConversationDetail(ConversationSummary):
    """Conversation accompagnée de ses messages dans l’ordre chronologique."""

    messages: list[MessageResponse]


class MessageCreate(BaseModel):
    """Question envoyée par l’utilisateur dans une conversation."""

    model_config = ConfigDict(extra="forbid")
    content: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)
    ]


class MessageExchangeResponse(BaseModel):
    """Paire question/réponse enregistrée suite à l’appel RAG."""

    user_message: MessageResponse
    assistant_message: MessageResponse


@dataclass(frozen=True)
class GeneratedReply:
    """Contenu et sources de la réponse produite par le moteur RAG."""

    content: str
    sources: list[dict[str, object]]
    is_grounded: bool
    abstained: bool


def owned_conversation(conversation_id: UUID, user_id: UUID) -> ColumnElement[bool]:
    """Construit le filtre qui réserve une conversation à son propriétaire."""
    return and_(Conversation.id == conversation_id, Conversation.user_id == user_id)


def conversation_not_found() -> ApiError:
    """Retourne un refus identique pour une conversation absente ou privée."""
    return ApiError(
        HTTPStatus.NOT_FOUND, "Conversation introuvable.", "CONVERSATION_NOT_FOUND"
    )


def lock_conversation(
    session: Session, conversation_id: UUID, user_id: UUID
) -> Conversation:
    """Sérialise les modifications d’une conversation de son propriétaire."""
    conversation = session.scalar(
        select(Conversation)
        .where(owned_conversation(conversation_id, user_id))
        .with_for_update()
    )
    if conversation is None:
        raise conversation_not_found()
    return conversation


def conversation_history(
    session: Session, conversation_id: UUID, before: Message | None = None
) -> list[dict[str, str]]:
    """Charge les derniers échanges, éventuellement avant la question modifiée."""
    query = select(Message).where(Message.conversation_id == conversation_id)
    if before is not None:
        query = query.where(
            tuple_(*MESSAGE_ORDER)
            < tuple_(before.created_at, before.role == MessageRole.ASSISTANT, before.id)
        )
    rows = session.scalars(
        query.order_by(*(column.desc() for column in MESSAGE_ORDER)).limit(
            CONVERSATION_HISTORY_LIMIT
        )
    ).all()
    return [{"role": msg.role.value, "content": msg.content} for msg in reversed(rows)]


def rag_unavailable() -> ApiError:
    """Signale l’indisponibilité temporaire de la génération."""
    return ApiError(
        HTTPStatus.SERVICE_UNAVAILABLE,
        "Le moteur RAG est momentanément indisponible.",
        "RAG_UNAVAILABLE",
    )


def generate_reply(
    session: Session,
    rag: RagGateway | None,
    content: str,
    history: list[dict[str, str]],
) -> GeneratedReply:
    """Interroge le RAG et associe les sources aux identifiants documentaires."""
    if rag is None:
        raise rag_unavailable()
    try:
        rag_answer = rag.ask(content, history=history) if history else rag.ask(content)
    except Exception as error:
        raise rag_unavailable() from error

    source_names = [src.document_name for src in rag_answer.sources]
    doc_ids_by_name: dict[str, str] = {}
    if source_names:
        docs = session.execute(
            select(Document.filename, Document.id).where(
                Document.filename.in_(source_names)
            )
        ).all()
        doc_ids_by_name = {filename: str(doc_id) for filename, doc_id in docs}

    formatted_sources = [
        {
            "document_id": doc_ids_by_name.get(src.document_name, src.document_name),
            "document_name": src.document_name,
            "page": src.page,
            "excerpt": src.excerpt,
        }
        for src in rag_answer.sources
    ]
    return GeneratedReply(
        content=rag_answer.answer,
        sources=formatted_sources,
        is_grounded=rag_answer.is_grounded,
        abstained=rag_answer.abstained,
    )


def exchange_response(
    user_message: Message, assistant_message: Message
) -> MessageExchangeResponse:
    """Convertit la paire persistée au format attendu par le frontend."""
    return MessageExchangeResponse(
        user_message=MessageResponse.model_validate(user_message),
        assistant_message=MessageResponse.model_validate(assistant_message),
    )


def save_exchange(
    session: Session,
    conversation: Conversation,
    user_message: Message,
    assistant_message: Message,
) -> MessageExchangeResponse:
    """Valide ensemble la question, sa réponse et la date de la conversation."""
    conversation.updated_at = datetime.now(UTC)
    session.flush()
    result = exchange_response(user_message, assistant_message)
    session.commit()
    return result


@router.get("")
def list_conversations(
    user: Annotated[User, Depends(get_current_user)],
    session: Annotated[Session, Depends(get_db)],
) -> list[ConversationSummary]:
    """Liste les conversations de l’utilisateur, les plus récentes en premier."""
    query = (
        select(Conversation)
        .where(Conversation.user_id == user.id)
        .order_by(Conversation.updated_at.desc(), Conversation.id.desc())
    )
    return [ConversationSummary.model_validate(item) for item in session.scalars(query)]


@router.post(
    "",
    status_code=HTTPStatus.CREATED,
    responses={HTTPStatus.UNPROCESSABLE_ENTITY: {"model": ErrorResponse}},
)
def create_conversation(
    payload: ConversationCreate,
    user: Annotated[User, Depends(get_current_user)],
    session: Annotated[Session, Depends(get_db)],
) -> ConversationSummary:
    """Crée une conversation vide appartenant à l’utilisateur connecté."""
    conversation = Conversation(user_id=user.id, title=payload.title)
    session.add(conversation)
    session.flush()
    result = ConversationSummary.model_validate(conversation)
    session.commit()
    return result


@router.get("/{conversation_id}", responses=CONVERSATION_ERRORS)
def get_conversation(
    conversation_id: UUID,
    user: Annotated[User, Depends(get_current_user)],
    session: Annotated[Session, Depends(get_db)],
) -> ConversationDetail:
    """Charge dans une seule requête la conversation du propriétaire et ses messages."""
    query = (
        select(Conversation, Message)
        .outerjoin(Message, Message.conversation_id == Conversation.id)
        .where(owned_conversation(conversation_id, user.id))
        .order_by(*MESSAGE_ORDER)
    )
    rows = session.execute(query).all()
    if not rows:
        raise conversation_not_found()
    summary = ConversationSummary.model_validate(rows[0][0])
    return ConversationDetail(
        **summary.model_dump(),
        messages=[
            MessageResponse.model_validate(message)
            for _, message in rows
            if message is not None
        ],
    )


@router.patch("/{conversation_id}", responses=CONVERSATION_ERRORS)
def rename_conversation(
    conversation_id: UUID,
    payload: ConversationRename,
    user: Annotated[User, Depends(get_current_user)],
    session: Annotated[Session, Depends(get_db)],
) -> ConversationSummary:
    """Enregistre le titre modifié et retourne l’entrée d’historique actualisée."""
    query = (
        update(Conversation)
        .where(owned_conversation(conversation_id, user.id))
        .values(title=payload.title)
        .returning(Conversation)
    )
    conversation = session.scalar(query)
    if conversation is None:
        raise conversation_not_found()
    result = ConversationSummary.model_validate(conversation)
    session.commit()
    return result


@router.delete(
    "/{conversation_id}",
    status_code=HTTPStatus.NO_CONTENT,
    response_class=Response,
    responses=CONVERSATION_ERRORS,
)
def delete_conversation(
    conversation_id: UUID,
    user: Annotated[User, Depends(get_current_user)],
    session: Annotated[Session, Depends(get_db)],
) -> Response:
    """Supprime atomiquement la conversation du propriétaire et ses messages."""
    query = (
        delete(Conversation)
        .where(owned_conversation(conversation_id, user.id))
        .returning(Conversation.id)
    )
    if session.scalar(query) is None:
        raise conversation_not_found()
    session.commit()
    return Response(status_code=HTTPStatus.NO_CONTENT)


@router.post(
    "/{conversation_id}/messages",
    status_code=HTTPStatus.CREATED,
    responses=CONVERSATION_ERRORS,
)
def create_message(
    conversation_id: UUID,
    payload: MessageCreate,
    user: Annotated[User, Depends(get_current_user)],
    session: Annotated[Session, Depends(get_db)],
    rag: Annotated[RagGateway | None, Depends(get_rag_gateway)],
) -> MessageExchangeResponse:
    """Enregistre la question, interroge le moteur RAG et persiste la réponse."""
    conversation = lock_conversation(session, conversation_id, user.id)
    reply = generate_reply(
        session, rag, payload.content, conversation_history(session, conversation.id)
    )
    sent_at = datetime.now(UTC)

    user_message = Message(
        conversation_id=conversation.id,
        role=MessageRole.USER,
        content=payload.content,
        sources=[],
        is_grounded=False,
        abstained=False,
        created_at=sent_at,
    )
    assistant_message = Message(
        conversation_id=conversation.id,
        role=MessageRole.ASSISTANT,
        content=reply.content,
        sources=reply.sources,
        is_grounded=reply.is_grounded,
        abstained=reply.abstained,
        created_at=sent_at + timedelta(microseconds=1),
    )
    session.add_all([user_message, assistant_message])
    return save_exchange(session, conversation, user_message, assistant_message)


@router.patch(
    "/{conversation_id}/messages/{message_id}",
    responses={**CONVERSATION_ERRORS, HTTPStatus.CONFLICT: {"model": ErrorResponse}},
)
def edit_message(
    conversation_id: UUID,
    message_id: UUID,
    payload: MessageCreate,
    user: Annotated[User, Depends(get_current_user)],
    session: Annotated[Session, Depends(get_db)],
    rag: Annotated[RagGateway | None, Depends(get_rag_gateway)],
) -> MessageExchangeResponse:
    """Remplace une question et sa réponse à leur position dans l’historique."""
    conversation = lock_conversation(session, conversation_id, user.id)
    question = session.scalar(
        select(Message).where(
            Message.id == message_id,
            Message.conversation_id == conversation.id,
            Message.role == MessageRole.USER,
        )
    )
    if question is None:
        raise ApiError(
            HTTPStatus.NOT_FOUND, "Question introuvable.", "MESSAGE_NOT_FOUND"
        )

    assistant = session.scalar(
        select(Message)
        .where(
            Message.conversation_id == conversation.id,
            tuple_(*MESSAGE_ORDER) > tuple_(question.created_at, False, question.id),
        )
        .order_by(*MESSAGE_ORDER)
        .limit(1)
    )
    if assistant is None or assistant.role != MessageRole.ASSISTANT:
        raise ApiError(
            HTTPStatus.CONFLICT,
            "La réponse associée à cette question est introuvable.",
            "MESSAGE_REPLY_MISSING",
        )
    if question.content == payload.content:
        return exchange_response(question, assistant)

    reply = generate_reply(
        session,
        rag,
        payload.content,
        conversation_history(session, conversation.id, before=question),
    )
    question.content = payload.content
    assistant.content = reply.content
    assistant.sources = reply.sources
    assistant.is_grounded = reply.is_grounded
    assistant.abstained = reply.abstained
    return save_exchange(session, conversation, question, assistant)
