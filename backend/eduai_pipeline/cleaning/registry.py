"""Cleaner registry."""

from __future__ import annotations

from typing import Any

from cleaning.base import AbstractCleaner
from models.pipeline_context import PipelineContext
from models.structured_document import StructuredDocument
from utils.exceptions import CleaningError


class CleanerRegistry:
    """Resolve and invoke structured document cleaners."""

    def __init__(self) -> None:
        """Initialize an empty registry."""
        self._cleaners: list[AbstractCleaner] = []

    def register(self, cleaner: AbstractCleaner) -> None:
        """Register a cleaner implementation.

        Args:
            cleaner: Cleaner instance.

        Raises:
            ValueError: If a cleaner with the same name exists.
        """
        if any(item.name == cleaner.name for item in self._cleaners):
            raise ValueError(f"Cleaner '{cleaner.name}' is already registered.")
        self._cleaners.append(cleaner)

    def available(self) -> tuple[AbstractCleaner, ...]:
        """Return registered cleaners.

        Returns:
            Cleaners in registration order.
        """
        return tuple(self._cleaners)

    def resolve(self) -> AbstractCleaner:
        """Resolve the default cleaner.

        Returns:
            First registered cleaner.

        Raises:
            CleaningError: If the registry is empty.
        """
        if not self._cleaners:
            raise CleaningError("No cleaner registered.")
        return self._cleaners[0]

    def clean(
        self,
        document: StructuredDocument,
        *,
        context: PipelineContext | None = None,
    ) -> StructuredDocument:
        """Clean a structured document with the default cleaner.

        Args:
            document: Structured document.
            context: Optional pipeline context.

        Returns:
            Cleaned structured document.
        """
        return self.resolve().clean(document, context=context)

    def describe(self) -> dict[str, Any]:
        """Describe registered cleaners.

        Returns:
            Mapping of cleaner name to type name.
        """
        return {
            item.name: {"type": type(item).__name__} for item in self._cleaners
        }

    @classmethod
    def with_defaults(cls) -> CleanerRegistry:
        """Build a registry with the structured document cleaner.

        Returns:
            Preloaded registry.
        """
        from cleaning.structured_cleaner import StructuredDocumentCleaner

        registry = cls()
        registry.register(StructuredDocumentCleaner())
        return registry
