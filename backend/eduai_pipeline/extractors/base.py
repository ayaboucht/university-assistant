"""Abstract extractor contract.

Transform a source file into an ``ExtractionResult`` without cleaning,
structuring, chunking, or embedding.
"""

from __future__ import annotations

import uuid
from abc import ABC, abstractmethod
from collections.abc import Iterator
from pathlib import Path

from models.extraction_result import ExtractionResult
from models.metadata import Metadata
from models.page import Page
from utils.exceptions import ExtractionError


class AbstractExtractor(ABC):
    """Base class for format-specific file extractors.

    Implementations must only map a file to pages, images, tables, and
    metadata. They must not clean, structure, chunk, or embed content.
    """

    @property
    @abstractmethod
    def name(self) -> str:
        """Return the extractor identifier."""

    @property
    @abstractmethod
    def supported_extensions(self) -> frozenset[str]:
        """Return supported file extensions including the leading dot."""

    @property
    @abstractmethod
    def supported_mime_types(self) -> frozenset[str]:
        """Return supported MIME types."""

    def supports(
        self,
        source: str | Path,
        *,
        mime_type: str | None = None,
    ) -> bool:
        """Return whether this extractor can handle the given source.

        Args:
            source: Filesystem path to the document.
            mime_type: Optional MIME type override.

        Returns:
            ``True`` when the MIME type or file extension is supported.
        """
        if mime_type is not None and mime_type.lower() in self.supported_mime_types:
            return True
        extension = Path(source).suffix.lower()
        return extension in self.supported_extensions

    @abstractmethod
    def iter_pages(
        self,
        source: str | Path,
        *,
        document_id: str | None = None,
    ) -> Iterator[Page]:
        """Yield pages one by one from the source file.

        Args:
            source: Filesystem path to the document.
            document_id: Optional UUID document identifier.

        Yields:
            Raw ``Page`` objects in document order.

        Raises:
            ExtractionError: If extraction fails.
        """

    def extract(
        self,
        source: str | Path,
        *,
        document_id: str | None = None,
    ) -> ExtractionResult:
        """Extract a full ``ExtractionResult`` from a source file.

        Aggregated ``text`` is left empty to avoid duplicating page
        payloads for very large documents. Page content lives on each
        ``Page.text``.

        Args:
            source: Filesystem path to the document.
            document_id: Optional UUID document identifier.

        Returns:
            Extraction payload containing ordered pages and metadata.

        Raises:
            ExtractionError: If the source cannot be read or parsed.
        """
        path = self._validate_source(source)
        try:
            doc_id = self._resolve_document_id(path, document_id)
        except ValueError as exc:
            raise ExtractionError(str(exc)) from exc
        try:
            pages = list(self.iter_pages(path, document_id=doc_id))
        except ExtractionError:
            raise
        except Exception as exc:  # noqa: BLE001 - library boundary
            raise ExtractionError(
                f"{self.name} failed to extract '{path}': {exc}"
            ) from exc

        return ExtractionResult(
            document_id=doc_id,
            text="\n\n".join(p.text for p in pages),
            pages=pages,
            metadata=Metadata(
                source=str(path),
                title=path.stem,
                page_count=len(pages),
                mime_type=next(iter(self.supported_mime_types), None),
                extras={"extractor": self.name},
            ),
        )

    def _validate_source(self, source: str | Path) -> Path:
        """Normalize and validate a source path.

        Args:
            source: Filesystem path to the document.

        Returns:
            Resolved ``Path`` instance.

        Raises:
            ExtractionError: If the path is missing or not a file.
        """
        path = Path(source)
        if not path.is_file():
            raise ExtractionError(f"Source file not found: '{path}'.")
        if not self.supports(path):
            raise ExtractionError(
                f"{self.name} does not support source '{path}'."
            )
        return path

    @staticmethod
    def _resolve_document_id(source: Path, document_id: str | None) -> str:
        """Return a UUID document identifier.

        The file name / stem is never used as ``document_id``. Callers may
        still pass an explicit UUID via ``document_id``.

        Args:
            source: Source file path (unused for id generation; kept for API).
            document_id: Optional caller-provided UUID string.

        Returns:
            A valid UUID string.

        Raises:
            ValueError: If ``document_id`` is provided but is not a valid UUID.
        """
        del source  # file stem must never become the document UUID
        if document_id is None or document_id.strip() == "":
            return str(uuid.uuid4())
        try:
            return str(uuid.UUID(document_id))
        except ValueError as exc:
            raise ValueError(
                "document_id must be a valid UUID, not a file name."
            ) from exc
