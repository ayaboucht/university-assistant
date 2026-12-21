"""PDF extractor backed by PyMuPDF (fitz).

Reads documents page by page so files with 1000+ pages do not need to be
materialized as a single in-memory text blob during iteration.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import fitz

from extractors.base import AbstractExtractor
from models.bounding_box import BoundingBox
from models.image import Image
from models.metadata import Metadata
from models.page import Page
from models.table import Table
from utils.exceptions import ExtractionError


class PdfExtractor(AbstractExtractor):
    """Extract raw pages, images, and tables from PDF files."""

    _HEADER_RATIO = 0.10
    _FOOTER_RATIO = 0.10

    @property
    def name(self) -> str:
        """Return the extractor identifier."""
        return "pdf"

    @property
    def supported_extensions(self) -> frozenset[str]:
        """Return supported PDF extensions."""
        return frozenset({".pdf"})

    @property
    def supported_mime_types(self) -> frozenset[str]:
        """Return supported PDF MIME types."""
        return frozenset({"application/pdf"})

    def iter_pages(
        self,
        source: str | Path,
        *,
        document_id: str | None = None,
    ) -> Iterator[Page]:
        """Yield PDF pages one at a time without aggregating full-document text.

        Args:
            source: Path to a PDF file.
            document_id: Optional stable document identifier.

        Yields:
            One ``Page`` per PDF page, in order.

        Raises:
            ExtractionError: If the PDF cannot be opened or parsed.
        """
        path = self._validate_source(source)
        doc_id = self._resolve_document_id(path, document_id)

        try:
            document = fitz.open(path)
        except Exception as exc:  # noqa: BLE001 - library boundary
            raise ExtractionError(f"Unable to open PDF '{path}': {exc}") from exc

        try:
            for page_index in range(document.page_count):
                page = document.load_page(page_index)
                try:
                    yield self._extract_page(page, document_id=doc_id, path=path)
                finally:
                    # Drop the page handle promptly for large documents.
                    del page
        except ExtractionError:
            raise
        except Exception as exc:  # noqa: BLE001 - library boundary
            raise ExtractionError(
                f"Failed while extracting PDF '{path}': {exc}"
            ) from exc
        finally:
            document.close()

    def _extract_page(
        self,
        page: fitz.Page,
        *,
        document_id: str,
        path: Path,
    ) -> Page:
        """Convert a single PyMuPDF page into a domain ``Page``.

        Args:
            page: PyMuPDF page handle.
            document_id: Parent document identifier.
            path: Source PDF path.

        Returns:
            Populated domain page.
        """
        number = page.number + 1
        rect = page.rect
        header_limit = rect.y0 + (rect.height * self._HEADER_RATIO)
        footer_limit = rect.y1 - (rect.height * self._FOOTER_RATIO)

        raw_text = page.get_text("text") or ""
        
        # Support d'OCR gratuit via l'API Gemini pour les pages numérisées
        if len(raw_text.strip()) < 150:
            try:
                pix = page.get_pixmap(dpi=150)
                image_bytes = pix.tobytes("jpeg")
                from utils.ocr import run_gemini_ocr
                ocr_text = run_gemini_ocr(image_bytes, "image/jpeg")
                if ocr_text:
                    raw_text = ocr_text
            except Exception:
                pass

        headers: list[str] = []
        footers: list[str] = []

        text_dict = page.get_text("dict")
        for block in text_dict.get("blocks", []):
            if block.get("type") != 0:
                continue
            block_text = self._block_text(block)
            if not block_text:
                continue
            y0 = float(block.get("bbox", [0, 0, 0, 0])[1])
            if y0 <= header_limit:
                headers.append(block_text)
            elif y0 >= footer_limit:
                footers.append(block_text)

        images = self._extract_images(page, document_id=document_id, number=number)
        
        # OCR gratuit via l'API Gemini sur les images significatives de la page
        if images:
            for img in images:
                # Éviter les petites images de décoration/logos
                if (img.width and img.width < 100) or (img.height and img.height < 100):
                    continue
                xref = img.metadata.extras.get("xref")
                if xref is not None:
                    try:
                        base_image = page.parent.extract_image(xref)
                        image_bytes = base_image.get("image")
                        image_ext = base_image.get("ext") or "jpeg"
                        if image_bytes:
                            from utils.ocr import run_gemini_ocr
                            ocr_text = run_gemini_ocr(image_bytes, f"image/{image_ext}")
                            if ocr_text:
                                raw_text += f"\n\n[Texte extrait de l'image/schéma] :\n{ocr_text}"
                    except Exception:
                        pass

        tables = self._extract_tables(page, document_id=document_id, number=number)

        return Page(
            id=f"{document_id}-page-{number}",
            document_id=document_id,
            number=number,
            text=raw_text,
            images=images,
            tables=tables,
            headers=headers,
            footers=footers,
            width=float(rect.width),
            height=float(rect.height),
            rotation=int(page.rotation),
            metadata=Metadata(
                source=str(path),
                page_count=None,
                mime_type="application/pdf",
                extras={"pdf_page_index": page.number},
            ),
        )

    @staticmethod
    def _block_text(block: dict[str, Any]) -> str:
        """Flatten a PyMuPDF text block into raw text.

        Args:
            block: Text block dictionary from ``get_text('dict')``.

        Returns:
            Raw block text with newlines between lines.
        """
        lines: list[str] = []
        for line in block.get("lines", []):
            spans = line.get("spans", [])
            line_text = "".join(str(span.get("text", "")) for span in spans)
            if line_text:
                lines.append(line_text)
        return "\n".join(lines)

    def _extract_images(
        self,
        page: fitz.Page,
        *,
        document_id: str,
        number: int,
    ) -> list[Image]:
        """Collect image references for a page without decoding pixels.

        Args:
            page: PyMuPDF page handle.
            document_id: Parent document identifier.
            number: 1-based page number.

        Returns:
            Image metadata list.
        """
        images: list[Image] = []
        for image_index, image_info in enumerate(page.get_images(full=True), start=1):
            xref = int(image_info[0])
            width = int(image_info[2]) if len(image_info) > 2 else None
            height = int(image_info[3]) if len(image_info) > 3 else None
            bbox = self._image_bbox(page, xref)
            images.append(
                Image(
                    id=f"{document_id}-page-{number}-img-{image_index}",
                    page_number=number,
                    path=f"pdf-xref:{xref}",
                    width=width,
                    height=height,
                    bounding_box=bbox,
                    metadata=Metadata(
                        extras={"xref": xref, "extractor": self.name},
                    ),
                )
            )
        return images

    @staticmethod
    def _image_bbox(page: fitz.Page, xref: int) -> BoundingBox | None:
        """Resolve the first bounding box for an image xref when available.

        Args:
            page: PyMuPDF page handle.
            xref: Image object xref.

        Returns:
            Bounding box or ``None`` when unavailable.
        """
        try:
            rects = page.get_image_rects(xref)
        except Exception:  # noqa: BLE001 - optional geometry
            return None
        if not rects:
            return None
        rect = rects[0]
        return BoundingBox(
            x0=float(rect.x0),
            y0=float(rect.y0),
            x1=float(rect.x1),
            y1=float(rect.y1),
            page_number=page.number + 1,
        )

    def _extract_tables(
        self,
        page: fitz.Page,
        *,
        document_id: str,
        number: int,
    ) -> list[Table]:
        """Extract tables detected on a PDF page.

        Args:
            page: PyMuPDF page handle.
            document_id: Parent document identifier.
            number: 1-based page number.

        Returns:
            Table list for the page.
        """
        tables: list[Table] = []
        try:
            finder = page.find_tables()
        except Exception:  # noqa: BLE001 - optional feature
            return tables

        for table_index, table in enumerate(finder.tables, start=1):
            raw_rows = table.extract() or []
            normalized_rows = tuple(
                tuple("" if cell is None else str(cell) for cell in row)
                for row in raw_rows
            )
            headers: tuple[str, ...] = ()
            body = normalized_rows
            if normalized_rows:
                headers = normalized_rows[0]
                body = normalized_rows[1:]

            bbox = None
            if getattr(table, "bbox", None):
                x0, y0, x1, y1 = table.bbox
                bbox = BoundingBox(
                    x0=float(x0),
                    y0=float(y0),
                    x1=float(x1),
                    y1=float(y1),
                    page_number=number,
                )

            tables.append(
                Table(
                    id=f"{document_id}-page-{number}-table-{table_index}",
                    page_number=number,
                    headers=headers,
                    rows=body,
                    bounding_box=bbox,
                    metadata=Metadata(extras={"extractor": self.name}),
                )
            )
        return tables
