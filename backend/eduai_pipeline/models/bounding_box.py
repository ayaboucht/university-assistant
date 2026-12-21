"""Bounding box value object for layout-aware page elements."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class BoundingBox:
    """Axis-aligned rectangle in page coordinates.

    Attributes:
        x0: Left coordinate.
        y0: Top coordinate.
        x1: Right coordinate.
        y1: Bottom coordinate.
        page_number: Optional 1-based page index when the box is
            detached from its parent page.
    """

    x0: float
    y0: float
    x1: float
    y1: float
    page_number: int | None = None

    def __post_init__(self) -> None:
        """Validate coordinate ordering and page number.

        Raises:
            ValueError: If coordinates are inverted or page_number < 1.
        """
        if self.x1 < self.x0 or self.y1 < self.y0:
            raise ValueError("BoundingBox requires x1 >= x0 and y1 >= y0.")
        if self.page_number is not None and self.page_number < 1:
            raise ValueError("page_number must be >= 1 when provided.")
