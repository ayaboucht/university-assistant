"""Parser registry for logical document parsers."""

from __future__ import annotations

from typing import Any

from models.extraction_result import ExtractionResult
from models.parsed_document import ParsedDocument
from models.pipeline_context import PipelineContext
from parsers.base import AbstractParser
from utils.exceptions import ParserError


class ParserRegistry:
    """Resolve and invoke logical parsers."""

    def __init__(self) -> None:
        """Initialize an empty registry."""
        self._parsers: list[AbstractParser] = []

    def register(self, parser: AbstractParser) -> None:
        """Register a parser implementation.

        Args:
            parser: Parser instance to register.

        Raises:
            ValueError: If a parser with the same name already exists.
        """
        if any(item.name == parser.name for item in self._parsers):
            raise ValueError(f"Parser '{parser.name}' is already registered.")
        self._parsers.append(parser)

    def available(self) -> tuple[AbstractParser, ...]:
        """Return registered parsers.

        Returns:
            Parsers in registration order.
        """
        return tuple(self._parsers)

    def resolve(self, result: ExtractionResult) -> AbstractParser:
        """Resolve the first parser that supports the extraction result.

        Args:
            result: Extraction payload.

        Returns:
            Matching parser.

        Raises:
            ParserError: If no parser supports the result.
        """
        for parser in self._parsers:
            if parser.supports(result):
                return parser
        raise ParserError(
            f"No parser registered for document '{result.document_id}'."
        )

    def parse(
        self,
        result: ExtractionResult,
        *,
        context: PipelineContext | None = None,
    ) -> ParsedDocument:
        """Resolve a parser and parse the extraction result.

        Args:
            result: Extraction payload.
            context: Optional mutable pipeline context.

        Returns:
            Parsed document with flat logical blocks.
        """
        parser = self.resolve(result)
        return parser.parse(result, context=context)

    def describe(self) -> dict[str, Any]:
        """Describe registered parsers.

        Returns:
            Mapping of parser name to basic metadata.
        """
        return {
            parser.name: {"type": type(parser).__name__}
            for parser in self._parsers
        }

    @classmethod
    def with_defaults(cls) -> ParserRegistry:
        """Build a registry with the format-agnostic logical parser.

        Returns:
            Registry containing ``LogicalDocumentParser``.
        """
        from parsers.logical_parser import LogicalDocumentParser

        registry = cls()
        registry.register(LogicalDocumentParser())
        return registry
