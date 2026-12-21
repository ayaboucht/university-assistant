"""Chunk domain model for RAG retrieval."""

from __future__ import annotations

from dataclasses import dataclass, field

from models.metadata import Metadata


@dataclass(frozen=True, slots=True)
class Chunk:
    """Retrievable text unit produced by the chunking stage.

    Retains the provenance metadata required by downstream RAG modules.

    Attributes:
        id: Stable chunk identifier (``chunk_id``).
        document_id: Parent document identifier.
        document_name: Human-readable document name when known.
        text: Chunk text payload.
        chunk_order: Zero-based order in the document chunk sequence.
        page_start: First 1-based page covered by the chunk.
        page_end: Last 1-based page covered by the chunk.
        chapter: Chapter label when known.
        section: Section label when known.
        subsection: Subsection label when known.
        token_count: Tokenizer-based token count for ``text``.
        keywords: Optional keyword list for hybrid retrieval.
        source_path: Logical source path or URI reference.
        metadata: Extensible metadata payload.
    """

    id: str
    document_id: str
    text: str
    chunk_order: int
    page_start: int
    page_end: int
    document_name: str | None = None
    chapter: str | None = None
    section: str | None = None
    subsection: str | None = None
    token_count: int = 0
    keywords: tuple[str, ...] = ()
    source_path: str | None = None
    content_type: str | None = None
    metadata: Metadata = field(default_factory=Metadata)

    @property
    def chunk_id(self) -> str:
        """Return the chunk identifier alias."""
        return self.id

    @property
    def content(self) -> str:
        """Backward-compatible alias for ``text``."""
        return self.text

    def __post_init__(self) -> None:
        """Validate identifiers, ordering, and page ranges.

        Raises:
            ValueError: If required fields are invalid.
        """
        if not self.id:
            raise ValueError("id must be a non-empty string.")
        if not self.document_id:
            raise ValueError("document_id must be a non-empty string.")
        if self.chunk_order < 0:
            raise ValueError("chunk_order must be >= 0.")
        if self.page_start < 1:
            raise ValueError("page_start must be >= 1.")
        if self.page_end < self.page_start:
            raise ValueError("page_end must be >= page_start.")
        if self.token_count < 0:
            raise ValueError("token_count must be >= 0.")
