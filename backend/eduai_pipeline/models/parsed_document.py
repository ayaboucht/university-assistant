"""Parsed document domain model."""

from __future__ import annotations

from dataclasses import dataclass, field

from models.logical_block import LogicalBlock
from models.metadata import Metadata
from models.page import Page
from models.section import Section


@dataclass(slots=True)
class ParsedDocument:
    """Document after logical block identification.

    The parser fills ``blocks`` as a flat sequence. ``sections`` remains
    empty until the structuring stage builds hierarchy.

    Attributes:
        document_id: Source document identifier.
        pages: Source pages retaining layout-oriented payloads.
        blocks: Flat logical blocks in document order.
        sections: Reserved for later hierarchical structuring.
        metadata: Extensible metadata payload.
    """

    document_id: str
    pages: list[Page] = field(default_factory=list)
    blocks: list[LogicalBlock] = field(default_factory=list)
    sections: list[Section] = field(default_factory=list)
    metadata: Metadata = field(default_factory=Metadata)

    def __post_init__(self) -> None:
        """Validate required identifiers.

        Raises:
            ValueError: If document_id is empty.
        """
        if not self.document_id:
            raise ValueError("document_id must be a non-empty string.")
