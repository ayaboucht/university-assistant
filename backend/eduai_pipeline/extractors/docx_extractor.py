"""DOCX extractor backed by python-docx."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

from docx import Document as DocxDocument
from docx.oxml.ns import qn
from docx.table import Table as DocxTable
from docx.text.paragraph import Paragraph as DocxParagraph

from extractors.base import AbstractExtractor
from models.image import Image
from models.metadata import Metadata
from models.page import Page
from models.table import Table
from utils.exceptions import ExtractionError


class DocxExtractor(AbstractExtractor):
    """Extract raw pages, images, and tables from DOCX files.

    DOCX has no fixed page model. Content is split on explicit page breaks
    when present; otherwise the whole body is emitted as a single page.
    """

    @property
    def name(self) -> str:
        """Return the extractor identifier."""
        return "docx"

    @property
    def supported_extensions(self) -> frozenset[str]:
        """Return supported DOCX extensions."""
        return frozenset({".docx"})

    @property
    def supported_mime_types(self) -> frozenset[str]:
        """Return supported DOCX MIME types."""
        return frozenset(
            {
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            }
        )

    def iter_pages(
        self,
        source: str | Path,
        *,
        document_id: str | None = None,
    ) -> Iterator[Page]:
        """Yield DOCX pages derived from explicit page breaks.

        Args:
            source: Path to a DOCX file.
            document_id: Optional stable document identifier.

        Yields:
            One ``Page`` per logical page.

        Raises:
            ExtractionError: If the DOCX cannot be opened or parsed.
        """
        path = self._validate_source(source)
        doc_id = self._resolve_document_id(path, document_id)

        try:
            document = DocxDocument(str(path))
        except Exception as exc:  # noqa: BLE001 - library boundary
            raise ExtractionError(f"Unable to open DOCX '{path}': {exc}") from exc

        try:
            headers = self._extract_headers(document)
            footers = self._extract_footers(document)
            page_width, page_height = self._page_dimensions(document)

            page_number = 1
            text_parts: list[str] = []
            tables: list[Table] = []
            images: list[Image] = []
            image_counter = 0
            table_counter = 0
            yielded_pages = 0

            for element in document.element.body.iterchildren():
                if element.tag == qn("w:p"):
                    paragraph = DocxParagraph(element, document)
                    paragraph_text = paragraph.text
                    if paragraph_text:
                        text_parts.append(paragraph_text)

                    for image in self._images_from_paragraph(
                        paragraph,
                        document_id=doc_id,
                        page_number=page_number,
                        start_index=image_counter + 1,
                    ):
                        image_counter += 1
                        images.append(image)

                    if self._paragraph_has_page_break(paragraph):
                        yield self._build_page(
                            document_id=doc_id,
                            path=path,
                            number=page_number,
                            text="\n".join(text_parts),
                            images=images,
                            tables=tables,
                            headers=headers,
                            footers=footers,
                            width=page_width,
                            height=page_height,
                        )
                        yielded_pages += 1
                        page_number += 1
                        text_parts = []
                        tables = []
                        images = []

                elif element.tag == qn("w:tbl"):
                    table_counter += 1
                    docx_table = DocxTable(element, document)
                    tables.append(
                        self._convert_table(
                            docx_table,
                            document_id=doc_id,
                            page_number=page_number,
                            table_index=table_counter,
                        )
                    )

            if text_parts or tables or images or yielded_pages == 0:
                yield self._build_page(
                    document_id=doc_id,
                    path=path,
                    number=page_number,
                    text="\n".join(text_parts),
                    images=images,
                    tables=tables,
                    headers=headers,
                    footers=footers,
                    width=page_width,
                    height=page_height,
                )
        except ExtractionError:
            raise
        except Exception as exc:  # noqa: BLE001 - library boundary
            raise ExtractionError(
                f"Failed while extracting DOCX '{path}': {exc}"
            ) from exc

    def _build_page(
        self,
        *,
        document_id: str,
        path: Path,
        number: int,
        text: str,
        images: list[Image],
        tables: list[Table],
        headers: list[str],
        footers: list[str],
        width: float | None,
        height: float | None,
    ) -> Page:
        """Create a domain page from accumulated DOCX content.

        Args:
            document_id: Parent document identifier.
            path: Source DOCX path.
            number: 1-based page number.
            text: Raw page text.
            images: Images collected for the page.
            tables: Tables collected for the page.
            headers: Document header lines.
            footers: Document footer lines.
            width: Page width in inches when known.
            height: Page height in inches when known.

        Returns:
            Domain ``Page`` instance.
        """
        return Page(
            id=f"{document_id}-page-{number}",
            document_id=document_id,
            number=number,
            text=text,
            images=list(images),
            tables=list(tables),
            headers=list(headers),
            footers=list(footers),
            width=width,
            height=height,
            rotation=0,
            metadata=Metadata(
                source=str(path),
                mime_type=next(iter(self.supported_mime_types)),
                extras={"extractor": self.name},
            ),
        )

    @staticmethod
    def _paragraph_has_page_break(paragraph: DocxParagraph) -> bool:
        """Return whether a paragraph contains an explicit page break.

        Args:
            paragraph: DOCX paragraph.

        Returns:
            ``True`` when a page break run is present.
        """
        for run in paragraph.runs:
            if "w:br" not in run._element.xml:
                continue
            for break_node in run._element.findall(qn("w:br")):
                if break_node.get(qn("w:type")) == "page":
                    return True
        return False

    @staticmethod
    def _extract_headers(document: DocxDocument) -> list[str]:
        """Collect raw header paragraphs from all sections.

        Args:
            document: Loaded DOCX document.

        Returns:
            Header text lines.
        """
        lines: list[str] = []
        for section in document.sections:
            header = section.header
            if header.is_linked_to_previous:
                continue
            for paragraph in header.paragraphs:
                if paragraph.text:
                    lines.append(paragraph.text)
        return lines

    @staticmethod
    def _extract_footers(document: DocxDocument) -> list[str]:
        """Collect raw footer paragraphs from all sections.

        Args:
            document: Loaded DOCX document.

        Returns:
            Footer text lines.
        """
        lines: list[str] = []
        for section in document.sections:
            footer = section.footer
            if footer.is_linked_to_previous:
                continue
            for paragraph in footer.paragraphs:
                if paragraph.text:
                    lines.append(paragraph.text)
        return lines

    @staticmethod
    def _page_dimensions(document: DocxDocument) -> tuple[float | None, float | None]:
        """Return page width/height in inches from the first section.

        Args:
            document: Loaded DOCX document.

        Returns:
            ``(width, height)`` tuple, values may be ``None``.
        """
        if not document.sections:
            return None, None
        section = document.sections[0]
        width = float(section.page_width.inches) if section.page_width else None
        height = float(section.page_height.inches) if section.page_height else None
        return width, height

    def _convert_table(
        self,
        table: DocxTable,
        *,
        document_id: str,
        page_number: int,
        table_index: int,
    ) -> Table:
        """Convert a python-docx table into a domain ``Table``.

        Args:
            table: DOCX table.
            document_id: Parent document identifier.
            page_number: 1-based page number.
            table_index: Ordinal table index.

        Returns:
            Domain table value object.
        """
        raw_rows = tuple(
            tuple(cell.text for cell in row.cells) for row in table.rows
        )
        headers: tuple[str, ...] = ()
        body = raw_rows
        if raw_rows:
            headers = raw_rows[0]
            body = raw_rows[1:]
        return Table(
            id=f"{document_id}-page-{page_number}-table-{table_index}",
            page_number=page_number,
            headers=headers,
            rows=body,
            metadata=Metadata(extras={"extractor": self.name}),
        )

    def _images_from_paragraph(
        self,
        paragraph: DocxParagraph,
        *,
        document_id: str,
        page_number: int,
        start_index: int,
    ) -> list[Image]:
        """Extract image references embedded in a paragraph.

        Args:
            paragraph: DOCX paragraph.
            document_id: Parent document identifier.
            page_number: 1-based page number.
            start_index: Next image ordinal.

        Returns:
            Image metadata list (no binary payload loaded).
        """
        images: list[Image] = []
        index = start_index
        for run in paragraph.runs:
            drawings = [
                node for node in run._element.iter() if node.tag.endswith("}blip")
            ]
            for blip in drawings:
                embed = blip.get(qn("r:embed"))
                if not embed:
                    continue
                images.append(
                    Image(
                        id=f"{document_id}-page-{page_number}-img-{index}",
                        page_number=page_number,
                        path=f"docx-rel:{embed}",
                        metadata=Metadata(
                            extras={
                                "relationship_id": embed,
                                "extractor": self.name,
                            }
                        ),
                    )
                )
                index += 1
        return images
