"""Structurer registry."""

from __future__ import annotations

from typing import Any

from models.parsed_document import ParsedDocument
from models.pipeline_context import PipelineContext
from models.structured_document import StructuredDocument
from structuring.base import AbstractStructurer
from utils.exceptions import StructuringError


class StructurerRegistry:
    """Resolve and invoke document structurers."""

    def __init__(self) -> None:
        """Initialize an empty registry."""
        self._structurers: list[AbstractStructurer] = []

    def register(self, structurer: AbstractStructurer) -> None:
        """Register a structurer implementation.

        Args:
            structurer: Structurer instance.

        Raises:
            ValueError: If a structurer with the same name exists.
        """
        if any(item.name == structurer.name for item in self._structurers):
            raise ValueError(
                f"Structurer '{structurer.name}' is already registered."
            )
        self._structurers.append(structurer)

    def available(self) -> tuple[AbstractStructurer, ...]:
        """Return registered structurers.

        Returns:
            Structurers in registration order.
        """
        return tuple(self._structurers)

    def resolve(self) -> AbstractStructurer:
        """Resolve the default structurer.

        Returns:
            First registered structurer.

        Raises:
            StructuringError: If the registry is empty.
        """
        if not self._structurers:
            raise StructuringError("No structurer registered.")
        return self._structurers[0]

    def structure(
        self,
        document: ParsedDocument,
        *,
        context: PipelineContext | None = None,
    ) -> StructuredDocument:
        """Structure a parsed document with the default structurer.

        Args:
            document: Parsed document.
            context: Optional pipeline context.

        Returns:
            Hierarchical structured document.
        """
        return self.resolve().structure(document, context=context)

    def describe(self) -> dict[str, Any]:
        """Describe registered structurers.

        Returns:
            Mapping of structurer name to type name.
        """
        return {
            item.name: {"type": type(item).__name__}
            for item in self._structurers
        }

    @classmethod
    def with_defaults(cls) -> StructurerRegistry:
        """Build a registry with the hierarchical structurer.

        Returns:
            Preloaded registry.
        """
        from structuring.hierarchical_structurer import HierarchicalStructurer

        registry = cls()
        registry.register(HierarchicalStructurer())
        return registry
