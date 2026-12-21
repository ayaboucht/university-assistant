"""Page domain model for large pedagogical documents."""

from __future__ import annotations

from dataclasses import dataclass, field

from models.bounding_box import BoundingBox
from models.image import Image
from models.metadata import Metadata
from models.section import Section
from models.table import Table


@dataclass(slots=True)
class Page:
    """Single page within a pedagogical document.

    Mutable so cleaning and enrichment stages can update fields such as
    ``cleaned_text`` without copying the whole page graph.

    Attributes:
        id: Stable page identifier.
        document_id: Parent document identifier.
        number: 1-based page number.
        text: Raw extracted text.
        cleaned_text: Optional cleaned/normalized text.
        images: Images detected on the page.
        tables: Tables detected on the page.
        headers: Header lines associated with the page.
        footers: Footer lines associated with the page.
        width: Page width in source units when known.
        height: Page height in source units when known.
        rotation: Clockwise page rotation in degrees.
        language: BCP 47 language tag when known.
        bounding_boxes: Optional layout boxes for page regions.
        sections: Optional page-local sections.
        metadata: Extensible metadata payload.
    """

    id: str
    document_id: str
    number: int
    text: str = ""
    cleaned_text: str | None = None
    images: list[Image] = field(default_factory=list)
    tables: list[Table] = field(default_factory=list)
    headers: list[str] = field(default_factory=list)
    footers: list[str] = field(default_factory=list)
    width: float | None = None
    height: float | None = None
    rotation: int = 0
    language: str | None = None
    bounding_boxes: list[BoundingBox] = field(default_factory=list)
    sections: list[Section] = field(default_factory=list)
    metadata: Metadata = field(default_factory=Metadata)

    def __post_init__(self) -> None:
        """Validate identifiers, numbering, and geometry.

        Raises:
            ValueError: If identifiers are empty or numeric fields are invalid.
        """
        if not self.id:
            raise ValueError("id must be a non-empty string.")
        if not self.document_id:
            raise ValueError("document_id must be a non-empty string.")
        if self.number < 1:
            raise ValueError("number must be >= 1.")
        if self.width is not None and self.width < 0:
            raise ValueError("width must be >= 0 when provided.")
        if self.height is not None and self.height < 0:
            raise ValueError("height must be >= 0 when provided.")
        if self.rotation % 90 != 0:
            raise ValueError("rotation must be a multiple of 90 degrees.")
