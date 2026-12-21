"""Paragraph domain model."""

from __future__ import annotations

from dataclasses import dataclass, field

from models.metadata import Metadata


@dataclass(frozen=True, slots=True)
class Paragraph:
    """Atomic textual unit within a section.

    Attributes:
        id: Stable paragraph identifier.
        text: Paragraph body.
        order: Zero-based order within the parent section.
        metadata: Extensible metadata payload.
    """

    id: str
    text: str
    order: int
    metadata: Metadata = field(default_factory=Metadata)

    def __post_init__(self) -> None:
        """Validate identifier and ordering.

        Raises:
            ValueError: If id is empty or order is negative.
        """
        if not self.id:
            raise ValueError("id must be a non-empty string.")
        if self.order < 0:
            raise ValueError("order must be >= 0.")
