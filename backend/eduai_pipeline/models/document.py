"""Document domain model."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field

from models.metadata import Metadata
from models.page import Page


@dataclass(slots=True)
class Document:
    """Raw pedagogical document loaded from a source.

    Designed to scale to large corpora (hundreds to ~1000 pages).
    Mutable so pipeline stages can enrich pages and metadata in place.

    Attributes:
        source: Logical source path or URI reference (no I/O performed).
        name: Human-readable document name (e.g. file stem). Never used as UUID.
        id: Stable document identifier as a UUID string (``uuid.uuid4()``).
        content: Optional full-text aggregate when available.
        pages: Ordered page collection.
        metadata: Extensible metadata payload.
    """

    source: str
    name: str = ""
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    content: str = ""
    pages: list[Page] = field(default_factory=list)
    metadata: Metadata = field(default_factory=Metadata)

    def __post_init__(self) -> None:
        """Validate required identifiers and UUID format.

        Raises:
            ValueError: If ``id``, ``source``, or UUID format is invalid.
        """
        if not self.source:
            raise ValueError("source must be a non-empty string.")
        if not self.id:
            raise ValueError("id must be a non-empty string.")
        try:
            uuid.UUID(self.id)
        except ValueError as exc:
            raise ValueError("id must be a valid UUID.") from exc
