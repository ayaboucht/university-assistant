"""Documents importés et état de leur traitement."""

from datetime import date, datetime
from enum import StrEnum
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey, String, Text, func, true
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, enum_column

SHA256_HEX_LENGTH = 64


class DocumentStatus(StrEnum):
    """Étapes du traitement d’un document."""

    UPLOADED = "uploaded"
    PROCESSING = "processing"
    INDEXED = "indexed"
    FAILED = "failed"


class Document(Base):
    """Fichier dédoublonné par son empreinte SHA-256."""

    __tablename__ = "documents"

    filename: Mapped[str] = mapped_column(Text)
    sha256: Mapped[str] = mapped_column(String(SHA256_HEX_LENGTH), unique=True)
    category: Mapped[str | None] = mapped_column(Text)
    academic_year: Mapped[str | None] = mapped_column(Text)
    program: Mapped[str | None] = mapped_column(Text)
    semester: Mapped[str | None] = mapped_column(Text)
    valid_until: Mapped[date | None]
    version: Mapped[str | None] = mapped_column(Text)
    status: Mapped[DocumentStatus] = mapped_column(
        enum_column(DocumentStatus, "document_status"),
        server_default=DocumentStatus.UPLOADED.value,
    )
    is_active: Mapped[bool] = mapped_column(server_default=true())
    error_message: Mapped[str | None] = mapped_column(Text)
    uploaded_by: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    uploaded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
