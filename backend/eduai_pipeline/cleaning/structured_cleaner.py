"""Structured document cleaner.

Cleans paragraph and list text without modifying section titles or
hierarchy links.
"""

from __future__ import annotations

from models.metadata import Metadata
from models.paragraph import Paragraph
from models.pipeline_context import PipelineContext
from models.section import Section
from models.structured_document import StructuredDocument
from cleaning.base import AbstractCleaner
from cleaning.text_normalizer import normalize_text
from utils.exceptions import CleaningError


class StructuredDocumentCleaner(AbstractCleaner):
    """Clean body text of a ``StructuredDocument`` in place.

    Section titles, levels, parent/child links, and section ordering are
    left untouched. Only ``paragraphs`` and ``lists`` text payloads are
    normalized.
    """

    @property
    def name(self) -> str:
        """Return the cleaner identifier."""
        return "structured"

    def clean(
        self,
        document: StructuredDocument,
        *,
        context: PipelineContext | None = None,
    ) -> StructuredDocument:
        """Clean all body text under the document sections.

        Args:
            document: Structured document whose hierarchy must be preserved.
            context: Optional mutable pipeline context.

        Returns:
            The input document instance after in-place body cleaning.

        Raises:
            CleaningError: If the document identifier is missing.
        """
        if not document.document_id:
            raise CleaningError("StructuredDocument.document_id is required.")

        try:
            for root in document.sections:
                self._clean_section(root)

            extras = dict(document.metadata.extras)
            extras["cleaner"] = self.name
            document.metadata = Metadata(
                source=document.metadata.source,
                title=document.metadata.title,
                author=document.metadata.author,
                language=document.metadata.language,
                page_count=document.metadata.page_count,
                mime_type=document.metadata.mime_type,
                tags=document.metadata.tags,
                extras=extras,
            )
        except CleaningError:
            raise
        except Exception as exc:  # noqa: BLE001 - boundary conversion
            raise CleaningError(
                f"Failed to clean document '{document.document_id}': {exc}"
            ) from exc

        if context is not None:
            context.structured_document = document

        return document

    def _clean_section(self, section: Section) -> None:
        """Clean body text for one section and recurse into children.

        Args:
            section: Section node whose title/hierarchy must stay intact.
        """
        # Intentionally do not modify section.title / level / parent / children.
        section.paragraphs[:] = [
            self._clean_paragraph(paragraph) for paragraph in section.paragraphs
        ]
        section.lists[:] = [
            self._clean_paragraph(item) for item in section.lists
        ]
        for child in section.children:
            self._clean_section(child)

    @staticmethod
    def _clean_paragraph(paragraph: Paragraph) -> Paragraph:
        """Return a paragraph copy with normalized text.

        Args:
            paragraph: Source frozen paragraph.

        Returns:
            Paragraph with cleaned ``text`` and identical identity fields.
        """
        return Paragraph(
            id=paragraph.id,
            text=normalize_text(paragraph.text),
            order=paragraph.order,
            metadata=paragraph.metadata,
        )
