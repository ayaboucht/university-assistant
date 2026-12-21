"""Extractor registry for MIME type / extension resolution."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from extractors.base import AbstractExtractor
from models.extraction_result import ExtractionResult
from utils.exceptions import ExtractionError


class ExtractorRegistry:
    """Resolve and invoke extractors from MIME type or file extension."""

    def __init__(self) -> None:
        """Initialize an empty registry."""
        self._extractors: list[AbstractExtractor] = []

    def register(self, extractor: AbstractExtractor) -> None:
        """Register an extractor implementation.

        Args:
            extractor: Extractor instance to register.

        Raises:
            ValueError: If an extractor with the same name exists.
        """
        if any(item.name == extractor.name for item in self._extractors):
            raise ValueError(
                f"Extractor '{extractor.name}' is already registered."
            )
        self._extractors.append(extractor)

    def available(self) -> tuple[AbstractExtractor, ...]:
        """Return all registered extractors.

        Returns:
            Registered extractors in registration order.
        """
        return tuple(self._extractors)

    def resolve(
        self,
        source: str | Path,
        *,
        mime_type: str | None = None,
    ) -> AbstractExtractor:
        """Resolve the first extractor that supports the source.

        Args:
            source: Filesystem path to the document.
            mime_type: Optional MIME type override.

        Returns:
            Matching extractor instance.

        Raises:
            ExtractionError: If no registered extractor supports the source.
        """
        for extractor in self._extractors:
            if extractor.supports(source, mime_type=mime_type):
                return extractor
        raise ExtractionError(
            f"No extractor registered for source '{source}'"
            + (f" (mime_type={mime_type})" if mime_type else "")
            + "."
        )

    def extract(
        self,
        source: str | Path,
        *,
        mime_type: str | None = None,
        document_id: str | None = None,
    ) -> ExtractionResult:
        """Resolve an extractor and extract the source file.

        Args:
            source: Filesystem path to the document.
            mime_type: Optional MIME type override.
            document_id: Optional stable document identifier.

        Returns:
            Extraction payload for the source file.
        """
        extractor = self.resolve(source, mime_type=mime_type)
        return extractor.extract(source, document_id=document_id)

    def describe(self) -> dict[str, Any]:
        """Describe registered extractors.

        Returns:
            Mapping of extractor name to supported extensions/MIME types.
        """
        return {
            extractor.name: {
                "extensions": sorted(extractor.supported_extensions),
                "mime_types": sorted(extractor.supported_mime_types),
            }
            for extractor in self._extractors
        }

    @classmethod
    def with_defaults(cls) -> ExtractorRegistry:
        """Build a registry preloaded with PDF, DOCX, and PPTX extractors.

        Returns:
            Registry containing the built-in extractors.
        """
        from extractors.docx_extractor import DocxExtractor
        from extractors.pdf_extractor import PdfExtractor
        from extractors.pptx_extractor import PptxExtractor

        registry = cls()
        registry.register(PdfExtractor())
        registry.register(DocxExtractor())
        registry.register(PptxExtractor())
        return registry
