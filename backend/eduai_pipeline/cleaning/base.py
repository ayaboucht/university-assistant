"""Abstract cleaner contract for structured documents."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Iterable, Sequence

from models.pipeline_context import PipelineContext
from models.structured_document import StructuredDocument
from utils.exceptions import CleaningError


class AbstractCleaner(ABC):
    """Base class for StructuredDocument text cleaners.

    Implementations must clean textual payloads only and must not alter
    section titles or the parent/child hierarchy.
    """

    @property
    @abstractmethod
    def name(self) -> str:
        """Return the cleaner identifier."""

    @abstractmethod
    def clean(
        self,
        document: StructuredDocument,
        *,
        context: PipelineContext | None = None,
    ) -> StructuredDocument:
        """Clean paragraph/list text inside a structured document.

        Args:
            document: Structured document to clean.
            context: Optional mutable pipeline context.

        Returns:
            The same document instance with cleaned body text.

        Raises:
            CleaningError: If cleaning fails.
        """

    def clean_many(
        self,
        documents: Sequence[StructuredDocument],
        *,
        context: PipelineContext | None = None,
    ) -> Iterable[StructuredDocument]:
        """Clean multiple structured documents.

        Args:
            documents: Structured documents.
            context: Optional mutable pipeline context.

        Yields:
            Cleaned structured documents.
        """
        for document in documents:
            try:
                yield self.clean(document, context=context)
            except CleaningError:
                raise
            except Exception as exc:  # noqa: BLE001 - boundary conversion
                raise CleaningError(
                    f"{self.name} failed for '{document.document_id}': {exc}"
                ) from exc
