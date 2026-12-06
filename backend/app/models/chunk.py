"""Passages associés aux documents du corpus."""

from uuid import UUID

from sqlalchemy import ForeignKey, Index, Text
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base


class Chunk(Base):
    """Passage textuel et sa position dans le document."""

    __tablename__ = "chunks"
    __table_args__ = (Index("ix_chunks_document_index", "document_id", "chunk_index"),)

    document_id: Mapped[UUID] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE")
    )
    page: Mapped[int | None]
    chunk_index: Mapped[int]
    text: Mapped[str] = mapped_column(Text)
