"""Format-agnostic logical block parser.

Identifies paragraphs, lines, text blocks, lists, tables, figures, and
captions from an ``ExtractionResult`` without cleaning or hierarchy.
"""

from __future__ import annotations

import re

from models.block_kind import BlockKind
from models.bounding_box import BoundingBox
from models.extraction_result import ExtractionResult
from models.image import Image
from models.logical_block import LogicalBlock
from models.metadata import Metadata
from models.page import Page
from models.parsed_document import ParsedDocument
from models.pipeline_context import PipelineContext
from models.table import Table
from parsers.base import AbstractParser
from utils.exceptions import ParserError

_LIST_ITEM_RE = re.compile(
    r"^(?:"
    r"[\-\*\u2022\u25CF\u25E6\u2212]"
    r"|\d+[.)]"
    r"|[A-Za-z][.)]"
    r"|[ivxlcdm]+[.)]"
    r")\s+\S",
    re.IGNORECASE,
)
_CAPTION_RE = re.compile(
    r"^(?:"
    r"Figure|Fig\.?|Tableau|Table|Image|Photo|Schema|Schéma"
    r")\s*[\dIVXLCDMivxlcdm]*\s*[:.\-–—)]?\s*\S",
    re.IGNORECASE,
)


class LogicalDocumentParser(AbstractParser):
    """Parse extraction pages into a flat sequence of logical blocks.

    The parser is independent from PDF/DOCX/PPTX specifics and only reads
    fields already present on ``Page`` / ``ExtractionResult``.
    """

    @property
    def name(self) -> str:
        """Return the parser identifier."""
        return "logical"

    def parse(
        self,
        result: ExtractionResult,
        *,
        context: PipelineContext | None = None,
    ) -> ParsedDocument:
        """Transform an extraction result into a flat ``ParsedDocument``.

        Args:
            result: Extraction payload containing ordered pages.
            context: Optional mutable pipeline context to enrich in place.

        Returns:
            Parsed document with flat logical blocks and empty sections.

        Raises:
            ParserError: If the extraction payload is invalid.
        """
        if not result.document_id:
            raise ParserError("ExtractionResult.document_id is required.")

        try:
            blocks: list[LogicalBlock] = []
            order = 0
            for page in result.pages:
                page_blocks, order = self._parse_page(
                    page,
                    document_id=result.document_id,
                    start_order=order,
                )
                blocks.extend(page_blocks)

            parsed = ParsedDocument(
                document_id=result.document_id,
                pages=list(result.pages),
                blocks=blocks,
                sections=[],
                metadata=Metadata(
                    source=result.metadata.source,
                    title=result.metadata.title,
                    language=result.metadata.language,
                    page_count=len(result.pages),
                    mime_type=result.metadata.mime_type,
                    extras={
                        **dict(result.metadata.extras),
                        "parser": self.name,
                        "block_count": len(blocks),
                    },
                ),
            )
        except ParserError:
            raise
        except Exception as exc:  # noqa: BLE001 - boundary conversion
            raise ParserError(
                f"Failed to parse document '{result.document_id}': {exc}"
            ) from exc

        if context is not None:
            context.parsed_document = parsed
            if context.extraction_result is None:
                context.extraction_result = result

        return parsed

    def _parse_page(
        self,
        page: Page,
        *,
        document_id: str,
        start_order: int,
    ) -> tuple[list[LogicalBlock], int]:
        """Identify logical blocks for a single page.

        Args:
            page: Source page (page number is always preserved).
            document_id: Parent document identifier.
            start_order: Next block order index.

        Returns:
            Tuple of ``(blocks, next_order)``.
        """
        blocks: list[LogicalBlock] = []
        order = start_order
        page_number = page.number

        for table_index, table in enumerate(page.tables, start=1):
            block, order = self._table_block(
                table,
                document_id=document_id,
                page_number=page_number,
                order=order,
                table_index=table_index,
            )
            blocks.append(block)

        for figure_index, image in enumerate(page.images, start=1):
            block, order = self._figure_block(
                image,
                document_id=document_id,
                page_number=page_number,
                order=order,
                figure_index=figure_index,
            )
            blocks.append(block)

        text_blocks, order = self._parse_text(
            page.text,
            document_id=document_id,
            page_number=page_number,
            start_order=order,
        )
        blocks.extend(text_blocks)
        return blocks, order

    def _parse_text(
        self,
        text: str,
        *,
        document_id: str,
        page_number: int,
        start_order: int,
    ) -> tuple[list[LogicalBlock], int]:
        """Parse raw page text into line/list/paragraph/caption blocks.

        Args:
            text: Raw page text (not cleaned).
            document_id: Parent document identifier.
            page_number: 1-based page number.
            start_order: Next block order index.

        Returns:
            Tuple of ``(blocks, next_order)``.
        """
        blocks: list[LogicalBlock] = []
        order = start_order
        lines = text.splitlines()
        index = 0
        local_counter = 0

        while index < len(lines):
            line = lines[index]
            if line == "":
                index += 1
                continue

            if self._is_caption(line):
                local_counter += 1
                line_block, order = self._line_block(
                    line,
                    document_id=document_id,
                    page_number=page_number,
                    order=order,
                    local_index=local_counter,
                )
                blocks.append(line_block)
                caption_block, order = self._simple_text_block(
                    kind=BlockKind.CAPTION,
                    text=line,
                    lines=[line],
                    document_id=document_id,
                    page_number=page_number,
                    order=order,
                    local_index=local_counter,
                )
                blocks.append(caption_block)
                index += 1
                continue

            if self._is_list_item(line):
                list_lines, index = self._consume_list(lines, index)
                local_counter += 1
                for list_line in list_lines:
                    line_block, order = self._line_block(
                        list_line,
                        document_id=document_id,
                        page_number=page_number,
                        order=order,
                        local_index=local_counter,
                    )
                    blocks.append(line_block)
                list_block, order = self._simple_text_block(
                    kind=BlockKind.LIST,
                    text="\n".join(list_lines),
                    lines=list_lines,
                    document_id=document_id,
                    page_number=page_number,
                    order=order,
                    local_index=local_counter,
                )
                blocks.append(list_block)
                continue

            run_lines, index = self._consume_text_run(lines, index)
            local_counter += 1
            for run_line in run_lines:
                line_block, order = self._line_block(
                    run_line,
                    document_id=document_id,
                    page_number=page_number,
                    order=order,
                    local_index=local_counter,
                )
                blocks.append(line_block)

            text_payload = "\n".join(run_lines)
            text_block, order = self._simple_text_block(
                kind=BlockKind.TEXT_BLOCK,
                text=text_payload,
                lines=run_lines,
                document_id=document_id,
                page_number=page_number,
                order=order,
                local_index=local_counter,
            )
            blocks.append(text_block)
            paragraph_block, order = self._simple_text_block(
                kind=BlockKind.PARAGRAPH,
                text=text_payload,
                lines=run_lines,
                document_id=document_id,
                page_number=page_number,
                order=order,
                local_index=local_counter,
            )
            blocks.append(paragraph_block)

        return blocks, order

    @staticmethod
    def _is_list_item(line: str) -> bool:
        """Return whether a raw line looks like a list item.

        Args:
            line: Raw line text.

        Returns:
            ``True`` when a list marker is detected at line start.
        """
        return bool(_LIST_ITEM_RE.match(line.lstrip(" \t")))

    @staticmethod
    def _is_caption(line: str) -> bool:
        """Return whether a raw line looks like a figure/table caption.

        Args:
            line: Raw line text.

        Returns:
            ``True`` when a caption marker is detected at line start.
        """
        return bool(_CAPTION_RE.match(line.lstrip(" \t")))

    @staticmethod
    def _consume_list(lines: list[str], start: int) -> tuple[list[str], int]:
        """Consume consecutive list-item lines.

        Args:
            lines: Full page line list.
            start: Current index.

        Returns:
            ``(list_lines, next_index)``.
        """
        collected: list[str] = []
        index = start
        while index < len(lines):
            current = lines[index]
            if current == "":
                break
            if not LogicalDocumentParser._is_list_item(current):
                break
            collected.append(current)
            index += 1
        return collected, index

    @staticmethod
    def _consume_text_run(lines: list[str], start: int) -> tuple[list[str], int]:
        """Consume a contiguous non-empty prose run.

        Stops on blank lines, list items, or captions.

        Args:
            lines: Full page line list.
            start: Current index.

        Returns:
            ``(run_lines, next_index)``.
        """
        collected: list[str] = []
        index = start
        while index < len(lines):
            current = lines[index]
            if current == "":
                break
            if LogicalDocumentParser._is_list_item(current):
                break
            if LogicalDocumentParser._is_caption(current):
                break
            collected.append(current)
            index += 1
        return collected, index

    def _line_block(
        self,
        line: str,
        *,
        document_id: str,
        page_number: int,
        order: int,
        local_index: int,
    ) -> tuple[LogicalBlock, int]:
        """Build a LINE logical block.

        Args:
            line: Raw line text.
            document_id: Parent document identifier.
            page_number: 1-based page number.
            order: Current order index.
            local_index: Page-local counter for stable ids.

        Returns:
            ``(block, next_order)``.
        """
        block = LogicalBlock(
            id=f"{document_id}-p{page_number}-line-{order}",
            kind=BlockKind.LINE,
            page_number=page_number,
            order=order,
            text=line,
            lines=[line],
            metadata=Metadata(
                extras={
                    "parser": self.name,
                    "local_index": local_index,
                }
            ),
        )
        return block, order + 1

    def _simple_text_block(
        self,
        *,
        kind: BlockKind,
        text: str,
        lines: list[str],
        document_id: str,
        page_number: int,
        order: int,
        local_index: int,
    ) -> tuple[LogicalBlock, int]:
        """Build a multi-line textual logical block.

        Args:
            kind: Block kind to assign.
            text: Raw joined text.
            lines: Raw line list.
            document_id: Parent document identifier.
            page_number: 1-based page number.
            order: Current order index.
            local_index: Page-local counter for stable ids.

        Returns:
            ``(block, next_order)``.
        """
        block = LogicalBlock(
            id=f"{document_id}-p{page_number}-{kind.value}-{order}",
            kind=kind,
            page_number=page_number,
            order=order,
            text=text,
            lines=list(lines),
            metadata=Metadata(
                extras={
                    "parser": self.name,
                    "local_index": local_index,
                    "line_count": len(lines),
                }
            ),
        )
        return block, order + 1

    def _table_block(
        self,
        table: Table,
        *,
        document_id: str,
        page_number: int,
        order: int,
        table_index: int,
    ) -> tuple[LogicalBlock, int]:
        """Build a TABLE block, preserving bbox and page number.

        Args:
            table: Extracted table.
            document_id: Parent document identifier.
            page_number: Fallback page number from the parent page.
            order: Current order index.
            table_index: Ordinal table index on the page.

        Returns:
            ``(block, next_order)``.
        """
        resolved_page = table.page_number or page_number
        bbox = self._ensure_page_on_bbox(table.bounding_box, resolved_page)
        text_lines = ["\t".join(table.headers)] if table.headers else []
        text_lines.extend("\t".join(row) for row in table.rows)
        block = LogicalBlock(
            id=f"{document_id}-p{resolved_page}-table-{table_index}",
            kind=BlockKind.TABLE,
            page_number=resolved_page,
            order=order,
            text="\n".join(text_lines),
            lines=text_lines,
            bounding_box=bbox,
            table=table,
            metadata=Metadata(
                extras={"parser": self.name, "table_id": table.id},
            ),
        )
        return block, order + 1

    def _figure_block(
        self,
        image: Image,
        *,
        document_id: str,
        page_number: int,
        order: int,
        figure_index: int,
    ) -> tuple[LogicalBlock, int]:
        """Build a FIGURE block, preserving bbox and page number.

        Args:
            image: Extracted image.
            document_id: Parent document identifier.
            page_number: Fallback page number from the parent page.
            order: Current order index.
            figure_index: Ordinal figure index on the page.

        Returns:
            ``(block, next_order)``.
        """
        resolved_page = image.page_number or page_number
        bbox = self._ensure_page_on_bbox(image.bounding_box, resolved_page)
        caption = image.caption or image.alt_text or ""
        block = LogicalBlock(
            id=f"{document_id}-p{resolved_page}-figure-{figure_index}",
            kind=BlockKind.FIGURE,
            page_number=resolved_page,
            order=order,
            text=caption,
            lines=[caption] if caption else [],
            bounding_box=bbox,
            image=image,
            metadata=Metadata(
                extras={
                    "parser": self.name,
                    "image_id": image.id,
                    "path": image.path,
                },
            ),
        )
        return block, order + 1

    @staticmethod
    def _ensure_page_on_bbox(
        bbox: BoundingBox | None,
        page_number: int,
    ) -> BoundingBox | None:
        """Copy a bbox while guaranteeing ``page_number`` is set.

        Args:
            bbox: Optional source bounding box.
            page_number: Page number to attach when missing.

        Returns:
            Bounding box with page number, or ``None``.
        """
        if bbox is None:
            return None
        if bbox.page_number == page_number:
            return bbox
        return BoundingBox(
            x0=bbox.x0,
            y0=bbox.y0,
            x1=bbox.x1,
            y1=bbox.y1,
            page_number=page_number,
        )
