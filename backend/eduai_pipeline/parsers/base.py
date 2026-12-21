"""Abstract parser contract.

Transforms an ``ExtractionResult`` into a ``ParsedDocument`` by
identifying flat logical blocks only.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Iterable, Sequence

from models.extraction_result import ExtractionResult
from models.parsed_document import ParsedDocument
from models.pipeline_context import PipelineContext
from utils.exceptions import ParserError


class AbstractParser(ABC):
    """Base class for format-agnostic logical parsers.

    Implementations must not clean text, build hierarchy, chunk, or embed.
    """

    @property
    @abstractmethod
    def name(self) -> str:
        """Return the parser identifier."""

    def supports(self, result: ExtractionResult) -> bool:
        """Return whether this parser can handle the extraction result.

        Args:
            result: Extraction payload to inspect.

        Returns:
            ``True`` when the result contains a usable document id.
        """
        return bool(result.document_id)

    @abstractmethod
    def parse(
        self,
        result: ExtractionResult,
        *,
        context: PipelineContext | None = None,
    ) -> ParsedDocument:
        """Parse extraction output into flat logical blocks.

        Args:
            result: Extraction payload.
            context: Optional mutable pipeline context.

        Returns:
            Parsed document with flat ``blocks`` and no section hierarchy.

        Raises:
            ParserError: If parsing fails.
        """

    def parse_many(
        self,
        results: Sequence[ExtractionResult],
        *,
        context: PipelineContext | None = None,
    ) -> Iterable[ParsedDocument]:
        """Parse multiple extraction results.

        Args:
            results: Extraction payloads.
            context: Optional mutable pipeline context.

        Yields:
            One ``ParsedDocument`` per input result.
        """
        for result in results:
            try:
                yield self.parse(result, context=context)
            except ParserError:
                raise
            except Exception as exc:  # noqa: BLE001 - boundary conversion
                raise ParserError(
                    f"{self.name} failed while parsing '{result.document_id}': {exc}"
                ) from exc
