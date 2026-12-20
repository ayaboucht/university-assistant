"""Import et administration des documents."""

import logging
from datetime import date, datetime
from http import HTTPStatus
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Form, UploadFile
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from .config import BACKEND_ENV_FILE, Settings
from .db import get_db
from .dependencies import get_settings, require_admin
from .errors import ApiError, ErrorResponse
from .models import Document, DocumentStatus, User
from .rag_bridge import RagGateway, get_rag_gateway
from .uploads import stage_document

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


@router.get("")
def list_documents(
    session: Annotated[Session, Depends(get_db)],
) -> list[DocumentResponse]:
    """Liste les documents avec leurs métadonnées et leur statut actuel."""
    query = select(Document).order_by(Document.uploaded_at.desc(), Document.id.desc())
    return [DocumentResponse.model_validate(item) for item in session.scalars(query)]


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
