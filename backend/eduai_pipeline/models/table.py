"""Table element captured from a pedagogical page."""

from __future__ import annotations

from dataclasses import dataclass, field

from models.bounding_box import BoundingBox
from models.metadata import Metadata


@dataclass(frozen=True, slots=True)
class Table:
    """Tabular content associated with a document page.

    Attributes:
        id: Stable table identifier.
        page_number: 1-based page index containing the table.
        headers: Column header labels.
        rows: Table body as a sequence of row tuples.
        caption: Optional caption text.
        bounding_box: Optional layout box on the page.
        metadata: Extensible metadata payload.
    """

    id: str
    page_number: int
    headers: tuple[str, ...] = ()
    rows: tuple[tuple[str, ...], ...] = ()
    caption: str | None = None
    bounding_box: BoundingBox | None = None
    metadata: Metadata = field(default_factory=Metadata)

    def __post_init__(self) -> None:
        """Validate identifiers and page numbering.

        Raises:
            ValueError: If id is empty or page_number is invalid.
        """
        if not self.id:
            raise ValueError("id must be a non-empty string.")
        if self.page_number < 1:
            raise ValueError("page_number must be >= 1.")
