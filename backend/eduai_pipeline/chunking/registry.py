"""Chunker registry."""

from __future__ import annotations

from typing import Any

from chunking.base import AbstractChunker
from models.chunk import Chunk
from models.pipeline_context import PipelineContext
from models.structured_document import StructuredDocument
from utils.exceptions import ChunkingError


class ChunkerRegistry:
    """Resolve and invoke document chunkers."""

    def __init__(self) -> None:
        """Initialize an empty registry."""
        self._chunkers: list[AbstractChunker] = []

    def register(self, chunker: AbstractChunker) -> None:
        """Register a chunker implementation.

        Args:
            chunker: Chunker instance.

        Raises:
            ValueError: If a chunker with the same name exists.
        """
        if any(item.name == chunker.name for item in self._chunkers):
            raise ValueError(f"Chunker '{chunker.name}' is already registered.")
        self._chunkers.append(chunker)

    def available(self) -> tuple[AbstractChunker, ...]:
        """Return registered chunkers.

        Returns:
            Chunkers in registration order.
        """
        return tuple(self._chunkers)

    def resolve(self) -> AbstractChunker:
        """Resolve the default chunker.

        Returns:
            First registered chunker.

        Raises:
            ChunkingError: If the registry is empty.
        """
        if not self._chunkers:
            raise ChunkingError("No chunker registered.")
        return self._chunkers[0]

    def chunk(
        self,
        document: StructuredDocument,
        *,
        context: PipelineContext | None = None,
    ) -> list[Chunk]:
        """Chunk a structured document with the default chunker.

        Args:
            document: Structured document.
            context: Optional pipeline context.

        Returns:
            Ordered chunk list.
        """
        return list(self.resolve().chunk(document, context=context))

    def describe(self) -> dict[str, Any]:
        """Describe registered chunkers.

        Returns:
            Mapping of chunker name to type name.
        """
        return {
            item.name: {"type": type(item).__name__} for item in self._chunkers
        }

    @classmethod
    def with_defaults(cls) -> ChunkerRegistry:
        """Build a registry with the hierarchical chunker.

        Returns:
            Preloaded registry.
        """
        from chunking.hierarchical_chunker import HierarchicalChunker

        registry = cls()
        registry.register(HierarchicalChunker())
        return registry
