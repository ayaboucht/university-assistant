"""Image element captured from a pedagogical page."""

from __future__ import annotations

from dataclasses import dataclass, field

from models.bounding_box import BoundingBox
from models.metadata import Metadata


@dataclass(frozen=True, slots=True)
class Image:
    """Image artifact associated with a document page.

    Attributes:
        id: Stable image identifier.
        page_number: 1-based page index containing the image.
        caption: Optional caption text.
        alt_text: Optional alternative text.
        path: Logical path or URI reference (no I/O performed).
        mime_type: Image MIME type when known.
        width: Pixel width when known.
        height: Pixel height when known.
        bounding_box: Optional layout box on the page.
        metadata: Extensible metadata payload.
    """

    id: str
    page_number: int
    caption: str | None = None
    alt_text: str | None = None
    path: str | None = None
    mime_type: str | None = None
    width: int | None = None
    height: int | None = None
    bounding_box: BoundingBox | None = None
    metadata: Metadata = field(default_factory=Metadata)

    def __post_init__(self) -> None:
        """Validate identifiers and dimensions.

        Raises:
            ValueError: If page_number or dimensions are invalid.
        """
        if not self.id:
            raise ValueError("id must be a non-empty string.")
        if self.page_number < 1:
            raise ValueError("page_number must be >= 1.")
        if self.width is not None and self.width < 0:
            raise ValueError("width must be >= 0 when provided.")
        if self.height is not None and self.height < 0:
            raise ValueError("height must be >= 0 when provided.")
