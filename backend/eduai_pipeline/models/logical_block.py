"""Flat logical block produced by document parsing."""

from __future__ import annotations

from dataclasses import dataclass, field

from models.block_kind import BlockKind
from models.bounding_box import BoundingBox
from models.image import Image
from models.metadata import Metadata
from models.table import Table


@dataclass(slots=True)
class LogicalBlock:
    """Format-agnostic logical unit identified in a document.

    Blocks are flat: no parent/child hierarchy is expressed here.

    Attributes:
        id: Stable block identifier.
        kind: Logical block kind.
        page_number: 1-based page number (always set).
        order: Zero-based document order among all blocks.
        text: Raw textual payload when applicable.
        lines: Raw line payloads for multi-line blocks.
        bounding_box: Layout box when available.
        table: Table payload for ``BlockKind.TABLE``.
        image: Image payload for ``BlockKind.FIGURE``.
        metadata: Extensible metadata payload.
    """

    id: str
    kind: BlockKind
    page_number: int
    order: int
    text: str = ""
    lines: list[str] = field(default_factory=list)
    bounding_box: BoundingBox | None = None
    table: Table | None = None
    image: Image | None = None
    metadata: Metadata = field(default_factory=Metadata)

    def __post_init__(self) -> None:
        """Validate identifiers, page number, and ordering.

        Raises:
            ValueError: If required fields are invalid.
        """
        if not self.id:
            raise ValueError("id must be a non-empty string.")
        if self.page_number < 1:
            raise ValueError("page_number must be >= 1.")
        if self.order < 0:
            raise ValueError("order must be >= 0.")
