"""Abstract chunker contract."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Iterable, Sequence

from models.chunk import Chunk
from models.pipeline_context import PipelineContext
from models.structured_document import StructuredDocument
from utils.exceptions import ChunkingError


class AbstractChunker(ABC):
    """Base class for hierarchical document chunkers.

    Implementations must respect section hierarchy and must not generate
    embeddings.
    """

    @property
    @abstractmethod
    def name(self) -> str:
        """Return the chunker identifier."""

    @abstractmethod
    def chunk(
        self,
        document: StructuredDocument,
        *,
        context: PipelineContext | None = None,
    ) -> Sequence[Chunk]:
        """Chunk a structured document.

        Args:
            document: Hierarchical structured document.
            context: Optional mutable pipeline context.

        Returns:
            Ordered chunk list.

        Raises:
            ChunkingError: If chunking fails.
        """

    def chunk_many(
        self,
        documents: Sequence[StructuredDocument],
        *,
        context: PipelineContext | None = None,
    ) -> Iterable[Chunk]:
        """Chunk multiple structured documents.

        Args:
            documents: Structured documents.
            context: Optional mutable pipeline context.

        Yields:
            Chunks in document order.
        """
        for document in documents:
            try:
                yield from self.chunk(document, context=context)
            except ChunkingError:
                raise
            except Exception as exc:  # noqa: BLE001 - boundary conversion
                raise ChunkingError(
                    f"{self.name} failed for '{document.document_id}': {exc}"
                ) from exc
