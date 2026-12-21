"""Structured document domain model."""

from __future__ import annotations

from dataclasses import dataclass, field

from models.metadata import Metadata
from models.section import Section


@dataclass(slots=True)
class StructuredDocument:
    """Document after structural normalization for chunking.

    Mutable so chunking preparation can adjust section trees in place.

    Attributes:
        document_id: Source document identifier.
        sections: Normalized hierarchical sections ready for chunking.
        metadata: Extensible metadata payload.
    """

    document_id: str
    sections: list[Section] = field(default_factory=list)
    metadata: Metadata = field(default_factory=Metadata)

    def __post_init__(self) -> None:
        """Validate required identifiers.

        Raises:
            ValueError: If document_id is empty.
        """
        if not self.document_id:
            raise ValueError("document_id must be a non-empty string.")
