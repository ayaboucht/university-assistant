"""Extraction result domain model."""

from __future__ import annotations

from dataclasses import dataclass, field

from models.metadata import Metadata
from models.page import Page


@dataclass(slots=True)
class ExtractionResult:
    """Raw textual content extracted from a loaded document.

    Mutable so cleaning stages can enrich page-level fields in place.

    Attributes:
        document_id: Source document identifier.
        text: Aggregated extracted text when available.
        pages: Page-level extraction payloads.
        metadata: Extensible metadata payload.
    """

    document_id: str
    text: str = ""
    pages: list[Page] = field(default_factory=list)
    metadata: Metadata = field(default_factory=Metadata)

    def __post_init__(self) -> None:
        """Validate required identifiers.

        Raises:
            ValueError: If document_id is empty.
        """
        if not self.document_id:
            raise ValueError("document_id must be a non-empty string.")
