"""PPTX extractor backed by python-pptx."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE
from pptx.shapes.base import BaseShape
from pptx.shapes.picture import Picture
from pptx.table import Table as PptxTable

from extractors.base import AbstractExtractor
from models.bounding_box import BoundingBox
from models.image import Image
from models.metadata import Metadata
from models.page import Page
from models.table import Table
from utils.exceptions import ExtractionError


class PptxExtractor(AbstractExtractor):
    """Extract raw slides as pages, images, and tables from PPTX files."""

    @property
    def name(self) -> str:
        """Return the extractor identifier."""
        return "pptx"

    @property
    def supported_extensions(self) -> frozenset[str]:
        """Return supported PPTX extensions."""
        return frozenset({".pptx"})

    @property
    def supported_mime_types(self) -> frozenset[str]:
        """Return supported PPTX MIME types."""
        return frozenset(
            {
                "application/vnd.openxmlformats-officedocument.presentationml.presentation",
            }
        )

    def iter_pages(
        self,
        source: str | Path,
        *,
        document_id: str | None = None,
    ) -> Iterator[Page]:
        """Yield one page per PPTX slide.

        Args:
            source: Path to a PPTX file.
            document_id: Optional stable document identifier.

        Yields:
            One ``Page`` per slide, in presentation order.

        Raises:
            ExtractionError: If the PPTX cannot be opened or parsed.
        """
        path = self._validate_source(source)
        doc_id = self._resolve_document_id(path, document_id)

        try:
            presentation = Presentation(str(path))
        except Exception as exc:  # noqa: BLE001 - library boundary
            raise ExtractionError(f"Unable to open PPTX '{path}': {exc}") from exc

        try:
            slide_width = (
                float(presentation.slide_width) if presentation.slide_width else None
            )
            slide_height = (
                float(presentation.slide_height) if presentation.slide_height else None
            )

            for slide_index, slide in enumerate(presentation.slides, start=1):
                text_parts: list[str] = []
                headers: list[str] = []
                footers: list[str] = []
                images: list[Image] = []
                tables: list[Table] = []
                image_counter = 0
                table_counter = 0

                for shape in slide.shapes:
                    if shape.has_text_frame:
                        shape_text = self._shape_text(shape)
                        if not shape_text:
                            continue
                        placeholder_idx = self._placeholder_idx(shape)
                        if placeholder_idx in {1}:  # title-like
                            headers.append(shape_text)
                        elif self._is_footer_shape(shape):
                            footers.append(shape_text)
                        else:
                            text_parts.append(shape_text)

                    if shape.shape_type == MSO_SHAPE_TYPE.PICTURE:
                        image_counter += 1
                        images.append(
                            self._convert_picture(
                                shape,
                                document_id=doc_id,
                                page_number=slide_index,
                                image_index=image_counter,
                            )
                        )
                        # OCR gratuit via l'API Gemini pour extraire le texte de l'image
                        try:
                            image = shape.image
                            ocr_text = ""
                            if image and image.blob:
                                from utils.ocr import run_gemini_ocr
                                ocr_text = run_gemini_ocr(image.blob, image.content_type or "image/jpeg")
                            if ocr_text:
                                text_parts.append(f"[Texte extrait de l'image] :\n{ocr_text}")
                        except Exception:
                            pass

                    if shape.has_table:
                        table_counter += 1
                        tables.append(
                            self._convert_table(
                                shape.table,
                                document_id=doc_id,
                                page_number=slide_index,
                                table_index=table_counter,
                                shape=shape,
                            )
                        )

                # Notes are raw extracted text, not cleaned.
                if slide.has_notes_slide:
                    notes_text = slide.notes_slide.notes_text_frame.text
                    if notes_text:
                        text_parts.append(notes_text)

                yield Page(
                    id=f"{doc_id}-page-{slide_index}",
                    document_id=doc_id,
                    number=slide_index,
                    text="\n".join(text_parts),
                    images=images,
                    tables=tables,
                    headers=headers,
                    footers=footers,
                    width=slide_width,
                    height=slide_height,
                    rotation=0,
                    metadata=Metadata(
                        source=str(path),
                        mime_type=next(iter(self.supported_mime_types)),
                        extras={
                            "extractor": self.name,
                            "slide_index": slide_index,
                        },
                    ),
                )
        except ExtractionError:
            raise
        except Exception as exc:  # noqa: BLE001 - library boundary
            raise ExtractionError(
                f"Failed while extracting PPTX '{path}': {exc}"
            ) from exc

    @staticmethod
    def _shape_text(shape: BaseShape) -> str:
        """Return concatenated raw text from a shape text frame.

        Args:
            shape: PPTX shape with a text frame.

        Returns:
            Raw shape text.
        """
        paragraphs = [
            paragraph.text
            for paragraph in shape.text_frame.paragraphs
            if paragraph.text
        ]
        return "\n".join(paragraphs)

    @staticmethod
    def _placeholder_idx(shape: BaseShape) -> int | None:
        """Return placeholder index when the shape is a placeholder.

        Args:
            shape: PPTX shape.

        Returns:
            Placeholder idx or ``None``.
        """
        try:
            if shape.is_placeholder:
                return int(shape.placeholder_format.idx)
        except Exception:  # noqa: BLE001 - optional attribute
            return None
        return None

    @staticmethod
    def _is_footer_shape(shape: BaseShape) -> bool:
        """Return whether a shape looks like a footer/date/slide-number placeholder.

        Args:
            shape: PPTX shape.

        Returns:
            ``True`` for common footer placeholder indexes.
        """
        idx = None
        try:
            if shape.is_placeholder:
                idx = int(shape.placeholder_format.idx)
        except Exception:  # noqa: BLE001 - optional attribute
            return False
        # 10=date, 11=footer, 12=slide number (common OOXML indexes)
        return idx in {10, 11, 12}

    def _convert_picture(
        self,
        shape: BaseShape,
        *,
        document_id: str,
        page_number: int,
        image_index: int,
    ) -> Image:
        """Convert a picture shape into an ``Image`` value object.

        Args:
            shape: Picture shape.
            document_id: Parent document identifier.
            page_number: 1-based slide number.
            image_index: Ordinal image index on the slide.

        Returns:
            Image metadata (no binary payload retained).
        """
        picture = shape if isinstance(shape, Picture) else shape
        content_type = None
        rel_path = None
        try:
            image = picture.image
            content_type = image.content_type
            rel_path = f"pptx-image:{image.filename or image_index}"
        except Exception:  # noqa: BLE001 - optional binary access
            rel_path = f"pptx-shape:{shape.shape_id}"

        return Image(
            id=f"{document_id}-page-{page_number}-img-{image_index}",
            page_number=page_number,
            path=rel_path,
            mime_type=content_type,
            width=int(shape.width) if shape.width is not None else None,
            height=int(shape.height) if shape.height is not None else None,
            bounding_box=self._shape_bbox(shape, page_number),
            metadata=Metadata(extras={"extractor": self.name}),
        )

    def _convert_table(
        self,
        table: PptxTable,
        *,
        document_id: str,
        page_number: int,
        table_index: int,
        shape: BaseShape,
    ) -> Table:
        """Convert a PPTX table into a domain ``Table``.

        Args:
            table: PPTX table.
            document_id: Parent document identifier.
            page_number: 1-based slide number.
            table_index: Ordinal table index.
            shape: Parent shape for geometry.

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
            bounding_box=self._shape_bbox(shape, page_number),
            metadata=Metadata(extras={"extractor": self.name}),
        )

    @staticmethod
    def _shape_bbox(shape: BaseShape, page_number: int) -> BoundingBox | None:
        """Build a bounding box from shape coordinates when available.

        Args:
            shape: PPTX shape.
            page_number: 1-based slide number.

        Returns:
            Bounding box or ``None`` when coordinates are missing.
        """
        if shape.left is None or shape.top is None:
            return None
        if shape.width is None or shape.height is None:
            return None
        x0 = float(shape.left)
        y0 = float(shape.top)
        return BoundingBox(
            x0=x0,
            y0=y0,
            x1=x0 + float(shape.width),
            y1=y0 + float(shape.height),
            page_number=page_number,
        )
