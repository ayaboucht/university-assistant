"""Abstract structurer contract.

Transforms a ``ParsedDocument`` into a ``StructuredDocument`` by building
a Section parent/child hierarchy. No cleaning, chunking, or embedding.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Iterable, Sequence

from models.parsed_document import ParsedDocument
from models.pipeline_context import PipelineContext
from models.structured_document import StructuredDocument
from utils.exceptions import StructuringError


class AbstractStructurer(ABC):
    """Base class for hierarchical document structurers."""

    @property
    @abstractmethod
    def name(self) -> str:
        """Return the structurer identifier."""

    @abstractmethod
    def structure(
        self,
        document: ParsedDocument,
        *,
        context: PipelineContext | None = None,
    ) -> StructuredDocument:
        """Build a hierarchical ``StructuredDocument``.

        Args:
            document: Parsed document with flat logical blocks.
            context: Optional mutable pipeline context.

        Returns:
            Structured document with Section parent/child tree.

        Raises:
            StructuringError: If structuring fails.
        """

    def structure_many(
        self,
        documents: Sequence[ParsedDocument],
        *,
        context: PipelineContext | None = None,
    ) -> Iterable[StructuredDocument]:
        """Structure multiple parsed documents.

        Args:
            documents: Parsed documents.
            context: Optional mutable pipeline context.

        Yields:
            One ``StructuredDocument`` per input.
        """
        for document in documents:
            try:
                yield self.structure(document, context=context)
            except StructuringError:
                raise
            except Exception as exc:  # noqa: BLE001 - boundary conversion
                raise StructuringError(
                    f"{self.name} failed for '{document.document_id}': {exc}"
                ) from exc
