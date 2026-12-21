"""Shared metadata value object."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True, slots=True)
class Metadata:
    """Extensible metadata attached to domain objects.

    Attributes:
        source: Origin identifier or URI reference.
        title: Human-readable title.
        author: Document or fragment author.
        language: BCP 47 language tag when known.
        page_count: Total number of pages when known.
        mime_type: MIME type of the source artifact.
        tags: Free-form classification tags.
        extras: Additional key/value pairs reserved for adapters.
    """

    source: str | None = None
    title: str | None = None
    author: str | None = None
    language: str | None = None
    page_count: int | None = None
    mime_type: str | None = None
    tags: tuple[str, ...] = ()
    extras: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        """Validate numeric metadata fields.

        Raises:
            ValueError: If page_count is negative.
        """
        if self.page_count is not None and self.page_count < 0:
            raise ValueError("page_count must be >= 0 when provided.")
