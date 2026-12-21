"""Embedded chunk domain model."""

from __future__ import annotations

from dataclasses import dataclass, field

from models.chunk import Chunk
from models.metadata import Metadata


@dataclass(frozen=True, slots=True)
class EmbeddedChunk:
    """Chunk enriched with its vector representation.

    The source ``chunk`` (including its text and provenance metadata) is
    preserved unchanged.

    Attributes:
        chunk: Source chunk payload and provenance metadata.
        embedding: Dense vector representation.
        embedding_model: Embedding model identifier.
        embedding_dimension: Dimensionality of ``embedding``.
        metadata: Extensible metadata payload.
    """

    chunk: Chunk
    embedding: tuple[float, ...]
    embedding_model: str
    embedding_dimension: int
    metadata: Metadata = field(default_factory=Metadata)

    @property
    def model(self) -> str:
        """Backward-compatible alias for ``embedding_model``."""
        return self.embedding_model

    def __post_init__(self) -> None:
        """Validate embedding payload and model metadata.

        Raises:
            ValueError: If embedding fields are inconsistent.
        """
        if not self.embedding_model:
            raise ValueError("embedding_model must be a non-empty string.")
        if not self.embedding:
            raise ValueError("embedding must contain at least one value.")
        if self.embedding_dimension < 1:
            raise ValueError("embedding_dimension must be >= 1.")
        if self.embedding_dimension != len(self.embedding):
            raise ValueError(
                "embedding_dimension must equal len(embedding)."
            )
