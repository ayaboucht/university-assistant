"""Hierarchical section domain model."""

from __future__ import annotations

from dataclasses import dataclass, field

from models.metadata import Metadata
from models.paragraph import Paragraph


@dataclass(slots=True)
class Section:
    """Logical section node in a hierarchical document outline.

    Parent/children links form a tree. The model is mutable so structure
    stages can enrich the hierarchy in place.

    Attributes:
        id: Stable section identifier.
        title: Section heading text.
        level: Outline depth (0 = title/chapter root).
        parent: Parent section reference, if any.
        children: Child sections ordered by document appearance.
        paragraphs: Prose paragraphs belonging directly to this section.
        lists: List blocks belonging directly to this section.
        metadata: Extensible metadata payload.
    """

    id: str
    title: str
    level: int = 0
    parent: Section | None = field(default=None, repr=False, compare=False)
    children: list[Section] = field(default_factory=list)
    paragraphs: list[Paragraph] = field(default_factory=list)
    lists: list[Paragraph] = field(default_factory=list)
    metadata: Metadata = field(default_factory=Metadata)

    def __post_init__(self) -> None:
        """Validate identifier and outline level.

        Raises:
            ValueError: If id is empty or level is negative.
        """
        if not self.id:
            raise ValueError("id must be a non-empty string.")
        if self.level < 0:
            raise ValueError("level must be >= 0.")
