"""Import et administration des documents."""

import logging
from datetime import date, datetime
from http import HTTPStatus
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Form, Query, Response, UploadFile
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, or_, select, text, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from .config import BACKEND_ENV_FILE, Settings
from .db import get_db
from .dependencies import get_settings, require_admin
from .errors import ApiError, ErrorResponse
from .models import Document, DocumentStatus, User
from .rag_bridge import RagGateway, get_rag_gateway
from .uploads import stage_document, stage_document_removal

DEFAULT_PAGE_SIZE = 5
MAX_PAGE_SIZE = 50
MAX_FILTER_LENGTH = 256

router = APIRouter(
    prefix="/documents",
    tags=["documents"],
    dependencies=[Depends(require_admin)],
    responses={
        HTTPStatus.UNAUTHORIZED: {"model": ErrorResponse},
        HTTPStatus.FORBIDDEN: {"model": ErrorResponse},
        HTTPStatus.SERVICE_UNAVAILABLE: {"model": ErrorResponse},
    },
)


class DocumentMetadata(BaseModel):
    """Métadonnées documentaires facultatives."""

    category: str | None = None
    academic_year: str | None = None
    program: str | None = None
    semester: str | None = None
    valid_until: date | None = None
    version: str | None = None


class DocumentUpload(DocumentMetadata):
    """Formulaire d’import d’un fichier PDF ou TXT."""

    file: UploadFile


class DocumentResponse(DocumentMetadata):
    """Document importé et état visible par l’administrateur."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    filename: str
    sha256: str
    status: DocumentStatus
    is_active: bool
    error_message: str | None
    uploaded_by: UUID
    uploaded_at: datetime


class DocumentDeactivation(BaseModel):
    """Retire un document du corpus actif."""

    is_active: Literal[False]


class DocumentPageQuery(BaseModel):
    """Critères de recherche et pagination de la liste documentaire."""

    model_config = ConfigDict(extra="forbid")

    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=DEFAULT_PAGE_SIZE, ge=1, le=MAX_PAGE_SIZE)
    search: str = Field(default="", max_length=MAX_FILTER_LENGTH)
    category: str | None = Field(default=None, max_length=MAX_FILTER_LENGTH)
    status: DocumentStatus | None = None
    is_active: bool | None = None
    file_type: Literal["pdf", "txt"] | None = None


class DocumentPage(BaseModel):
    """Page de documents et informations nécessaires aux filtres."""

    items: list[DocumentResponse]
    total: int
    page: int
    page_size: int
    categories: list[str]


@router.get("")
def list_documents(
    session: Annotated[Session, Depends(get_db)],
) -> list[DocumentResponse]:
    """Liste les documents avec leurs métadonnées et leur statut actuel."""
    query = select(Document).order_by(Document.uploaded_at.desc(), Document.id.desc())
    return [DocumentResponse.model_validate(item) for item in session.scalars(query)]


@router.get(
    "/page",
    responses={HTTPStatus.UNPROCESSABLE_ENTITY: {"model": ErrorResponse}},
)
def list_document_page(
    filters: Annotated[DocumentPageQuery, Query()],
    session: Annotated[Session, Depends(get_db)],
) -> DocumentPage:
    """Recherche et filtre les documents avant de retourner une page stable."""
    query = select(Document)
    search = filters.search.strip()
    if search:
        query = query.where(
            or_(
                Document.filename.icontains(search, autoescape=True),
                Document.category.icontains(search, autoescape=True),
                Document.academic_year.icontains(search, autoescape=True),
                Document.program.icontains(search, autoescape=True),
                Document.semester.icontains(search, autoescape=True),
            )
        )
    if filters.category is not None:
        query = query.where(Document.category == filters.category)
    if filters.status is not None:
        query = query.where(Document.status == filters.status)
    if filters.is_active is not None:
        query = query.where(Document.is_active == filters.is_active)
    if filters.file_type is not None:
        query = query.where(Document.filename.ilike(f"%.{filters.file_type}"))
    total = session.scalar(select(func.count()).select_from(query.subquery())) or 0
    last_page = max(1, (total + filters.page_size - 1) // filters.page_size)
    page = min(filters.page, last_page)
    rows = session.scalars(
        query.order_by(Document.uploaded_at.desc(), Document.id.desc())
        .offset((page - 1) * filters.page_size)
        .limit(filters.page_size)
    )
    categories = session.scalars(
        select(Document.category)
        .where(Document.category.is_not(None), Document.category != "")
        .distinct()
        .order_by(Document.category)
    )
    return DocumentPage(
        items=[DocumentResponse.model_validate(row) for row in rows],
        total=total,
        page=page,
        page_size=filters.page_size,
        categories=[category for category in categories if category is not None],
    )


@router.post(
    "",
    status_code=HTTPStatus.CREATED,
    responses={
        HTTPStatus.CONFLICT: {"model": ErrorResponse},
        HTTPStatus.UNSUPPORTED_MEDIA_TYPE: {"model": ErrorResponse},
        HTTPStatus.UNPROCESSABLE_ENTITY: {"model": ErrorResponse},
    },
)
def upload_document(
    payload: Annotated[DocumentUpload, Form(media_type="multipart/form-data")],
    admin: Annotated[User, Depends(require_admin)],
    settings: Annotated[Settings, Depends(get_settings)],
    session: Annotated[Session, Depends(get_db)],
    rag: Annotated[RagGateway | None, Depends(get_rag_gateway)],
) -> DocumentResponse:
    """Stocke un fichier et l’indexe dans le RAG s’il est activé."""
    upload_dir = BACKEND_ENV_FILE.parent / settings.upload_dir
    with stage_document(payload.file, upload_dir) as staged:
        query = (
            insert(Document)
            .values(
                **payload.model_dump(exclude={"file"}),
                filename=staged.filename,
                sha256=staged.sha256,
                uploaded_by=admin.id,
            )
            .on_conflict_do_nothing(index_elements=[Document.sha256])
            .returning(Document)
        )
        document = session.scalar(query)
        if document is None:
            raise ApiError(
                HTTPStatus.CONFLICT,
                "Un document avec le même contenu existe déjà.",
                "DOCUMENT_DUPLICATE",
            )
        staged.store()
        if rag is not None:
            stored_path = upload_dir / f"{staged.sha256}{staged.extension}"
            try:
                indexed_count = rag.ingest_file(
                    stored_path,
                    document_name=document.filename,
                    category=document.category,
                )
                if indexed_count > 0:
                    document.status = DocumentStatus.INDEXED
                    document.error_message = None
                else:
                    document.status = DocumentStatus.FAILED
                    document.error_message = "Aucun texte extractible dans ce document."
            except Exception as error:  # noqa: BLE001
                document.status = DocumentStatus.FAILED
                document.error_message = str(error)[:300]
        session.flush()
        result = DocumentResponse.model_validate(document)
        session.commit()
    return result


@router.patch(
    "/{document_id}",
    responses={
        HTTPStatus.NOT_FOUND: {"model": ErrorResponse},
        HTTPStatus.UNPROCESSABLE_ENTITY: {"model": ErrorResponse},
    },
)
def deactivate_document(
    document_id: UUID,
    payload: DocumentDeactivation,
    session: Annotated[Session, Depends(get_db)],
    rag: Annotated[RagGateway | None, Depends(get_rag_gateway)],
) -> DocumentResponse:
    """Désactive le document et le retire de l’index RAG actif."""
    query = (
        update(Document)
        .where(Document.id == document_id)
        .values(is_active=payload.is_active)
        .returning(Document)
    )
    document = session.scalar(query)
    if document is None:
        raise ApiError(
            HTTPStatus.NOT_FOUND, "Document introuvable.", "DOCUMENT_NOT_FOUND"
        )
    if rag is not None:
        try:
            rag.delete_document(document.filename)
        except Exception:
            logging.getLogger(__name__).warning(
                "Impossible de retirer %s de l'index RAG",
                document.filename,
                exc_info=True,
            )
    result = DocumentResponse.model_validate(document)
    session.commit()
    return result


def remove_rag_chunks(
    session: Session, document: Document, rag: RagGateway | None
) -> None:
    """Retire les vecteurs PostgreSQL dans la transaction de suppression."""
    postgres = session.get_bind().dialect.name == "postgresql"
    if postgres:
        if session.scalar(text("SELECT to_regclass('rag_chunks')")) is None:
            return
        parameters = {"filename": document.filename}
        if not session.scalar(
            text(
                "SELECT EXISTS (SELECT 1 FROM rag_chunks WHERE document_name = :filename)"
            ),
            parameters,
        ):
            return
    elif rag is None:
        return

    other_document = session.scalar(
        select(Document.id)
        .where(Document.filename == document.filename, Document.id != document.id)
        .limit(1)
    )
    if other_document is not None:
        raise ApiError(
            HTTPStatus.CONFLICT,
            "Plusieurs documents portent ce nom dans le corpus. Leur index doit être vérifié avant la suppression.",
            "DOCUMENT_NAME_CONFLICT",
        )
    if postgres:
        session.execute(
            text("DELETE FROM rag_chunks WHERE document_name = :filename"),
            {"filename": document.filename},
        )
    elif rag is not None:
        try:
            rag.delete_document(document.filename)
        except Exception as error:
            raise ApiError(
                HTTPStatus.SERVICE_UNAVAILABLE,
                "La suppression des chunks du moteur RAG est indisponible.",
                "RAG_UNAVAILABLE",
            ) from error


@router.delete(
    "/{document_id}",
    status_code=HTTPStatus.NO_CONTENT,
    response_class=Response,
    responses={
        HTTPStatus.NOT_FOUND: {"model": ErrorResponse},
        HTTPStatus.CONFLICT: {"model": ErrorResponse},
    },
)
def delete_document(
    document_id: UUID,
    settings: Annotated[Settings, Depends(get_settings)],
    session: Annotated[Session, Depends(get_db)],
    rag: Annotated[RagGateway | None, Depends(get_rag_gateway)],
) -> Response:
    """Supprime le document, ses chunks en cascade et son fichier importé."""
    document = session.scalar(
        select(Document).where(Document.id == document_id).with_for_update()
    )
    if document is None:
        raise ApiError(
            HTTPStatus.NOT_FOUND, "Document introuvable.", "DOCUMENT_NOT_FOUND"
        )
    upload_dir = BACKEND_ENV_FILE.parent / settings.upload_dir
    with stage_document_removal(upload_dir, document.filename, document.sha256):
        remove_rag_chunks(session, document, rag)
        session.delete(document)
        session.commit()
    return Response(status_code=HTTPStatus.NO_CONTENT)
