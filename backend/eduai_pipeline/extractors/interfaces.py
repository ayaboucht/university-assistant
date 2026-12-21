"""Legacy extractor interfaces retained for architectural compatibility."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Iterable, Sequence

from models.document import Document
from models.extraction_result import ExtractionResult
from models.pipeline_context import PipelineContext


class ContentExtractor(ABC):
    """Contract for extracting text from a loaded ``Document`` model."""

    @abstractmethod
    def supports(self, document: Document) -> bool:
        """Return whether this extractor can process the document."""

    @abstractmethod
    def extract(
        self,
        document: Document,
        *,
        context: PipelineContext | None = None,
    ) -> ExtractionResult:
        """Extract content from a single document model."""


class ExtractorChain(ABC):
    """Composable chain of document-model extractors."""

    @abstractmethod
    def add(self, extractor: ContentExtractor) -> None:
        """Append an extractor to the chain."""

    @abstractmethod
    def extract(
        self,
        document: Document,
        *,
        context: PipelineContext | None = None,
    ) -> ExtractionResult:
        """Extract content using the first matching extractor."""

    @abstractmethod
    def extract_many(
        self,
        documents: Sequence[Document],
        *,
        context: PipelineContext | None = None,
    ) -> Iterable[ExtractionResult]:
        """Extract content from multiple document models."""
