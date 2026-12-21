"""Hierarchical document structurer.

Builds a Section parent/child tree from flat ``ParsedDocument`` blocks.
"""

from __future__ import annotations

from models.block_kind import BlockKind
from models.logical_block import LogicalBlock
from models.metadata import Metadata
from models.paragraph import Paragraph
from models.parsed_document import ParsedDocument
from models.pipeline_context import PipelineContext
from models.section import Section
from models.structured_document import StructuredDocument
from structuring.base import AbstractStructurer
from structuring.heuristics import HeadingHeuristics
from utils.exceptions import StructuringError

_CONTENT_KINDS = frozenset(
    {
        BlockKind.PARAGRAPH,
        BlockKind.LIST,
        BlockKind.TABLE,
        BlockKind.FIGURE,
        BlockKind.CAPTION,
    }
)
_SKIP_KINDS = frozenset({BlockKind.LINE, BlockKind.TEXT_BLOCK})


class HierarchicalStructurer(AbstractStructurer):
    """Structure parsed blocks into a logical outline hierarchy."""

    @property
    def name(self) -> str:
        """Return the structurer identifier."""
        return "hierarchical"

    def structure(
        self,
        document: ParsedDocument,
        *,
        context: PipelineContext | None = None,
    ) -> StructuredDocument:
        """Transform a parsed document into a hierarchical structure.

        Args:
            document: Parsed document with flat logical blocks.
            context: Optional mutable pipeline context.

        Returns:
            Structured document containing root sections.

        Raises:
            StructuringError: If the document identifier is missing.
        """
        if not document.document_id:
            raise StructuringError("ParsedDocument.document_id is required.")

        try:
            content_type = "article"
            if context is not None:
                content_type = context.options.get("content_type") or "article"
            elif document.metadata.extras.get("content_type"):
                content_type = document.metadata.extras.get("content_type")

            heuristics = HeadingHeuristics(document.pages, content_type=content_type)
            blocks = sorted(document.blocks, key=lambda item: item.order)
            content_blocks = [
                block for block in blocks if block.kind not in _SKIP_KINDS
            ]

            main_title = heuristics.detect_main_title(content_blocks)
            has_title = main_title is not None and main_title.is_heading
            roots: list[Section] = []
            stack: list[Section] = []
            section_counter = 0
            paragraph_counter = 0
            consumed_title_text: str | None = None

            if has_title:
                assert main_title is not None
                section_counter += 1
                title_section = self._new_section(
                    document_id=document.document_id,
                    counter=section_counter,
                    title=main_title.title,
                    level=0,
                    role="title",
                    page_number=self._first_page(content_blocks),
                )
                roots.append(title_section)
                stack = [title_section]
                consumed_title_text = main_title.title

            for block in content_blocks:
                if (
                    consumed_title_text is not None
                    and block.text.strip() == consumed_title_text
                ):
                    # Title already materialized as root section.
                    consumed_title_text = None
                    continue

                signal = heuristics.classify(block)
                if signal.is_heading and block.kind != BlockKind.LIST:
                    section_counter += 1
                    level = self._outline_level(signal.level, signal.role, has_title)
                    section = self._new_section(
                        document_id=document.document_id,
                        counter=section_counter,
                        title=signal.title,
                        level=level,
                        role=signal.role if signal.role != "title" else "chapter",
                        page_number=block.page_number,
                        extras={
                            "score": signal.score,
                            "block_id": block.id,
                            "order": block.order,
                        },
                    )
                    self._attach_section(roots, stack, section)
                    continue

                if block.kind not in _CONTENT_KINDS and not signal.is_heading:
                    continue

                if not stack:
                    section_counter += 1
                    fallback = self._new_section(
                        document_id=document.document_id,
                        counter=section_counter,
                        title="Document",
                        level=0,
                        role="chapter",
                        page_number=block.page_number,
                    )
                    roots.append(fallback)
                    stack = [fallback]

                current = stack[-1]
                paragraph_counter += 1
                paragraph = self._to_paragraph(
                    block,
                    document_id=document.document_id,
                    counter=paragraph_counter,
                )
                if block.kind == BlockKind.LIST:
                    current.lists.append(paragraph)
                else:
                    current.paragraphs.append(paragraph)

            structured = StructuredDocument(
                document_id=document.document_id,
                sections=roots,
                metadata=Metadata(
                    source=document.metadata.source,
                    title=(
                        main_title.title
                        if main_title is not None
                        else document.metadata.title
                    ),
                    language=document.metadata.language,
                    page_count=document.metadata.page_count or len(document.pages),
                    mime_type=document.metadata.mime_type,
                    extras={
                        **dict(document.metadata.extras),
                        "structurer": self.name,
                        "section_count": section_counter,
                    },
                ),
            )
        except StructuringError:
            raise
        except Exception as exc:  # noqa: BLE001 - boundary conversion
            raise StructuringError(
                f"Failed to structure document '{document.document_id}': {exc}"
            ) from exc

        if context is not None:
            context.structured_document = structured
            if context.parsed_document is None:
                context.parsed_document = document

        return structured

    @staticmethod
    def _outline_level(level: int, role: str, has_title: bool) -> int:
        """Resolve outline depth, nesting under a main title when present.

        Args:
            level: Raw heuristic level.
            role: Semantic role label.
            has_title: Whether a document title root already exists.

        Returns:
            Final zero-based outline level.
        """
        if role == "title":
            return 0
        if has_title:
            return level + 1
        return level

    def _attach_section(
        self,
        roots: list[Section],
        stack: list[Section],
        section: Section,
    ) -> None:
        """Insert a section into the outline stack by level.

        Args:
            roots: Root section list to mutate when needed.
            stack: Current ancestor stack (mutated).
            section: New section to attach.
        """
        while stack and stack[-1].level >= section.level:
            stack.pop()

        if not stack:
            roots.append(section)
            stack.append(section)
            return

        parent = stack[-1]
        section.parent = parent
        parent.children.append(section)
        stack.append(section)

    def _new_section(
        self,
        *,
        document_id: str,
        counter: int,
        title: str,
        level: int,
        role: str,
        page_number: int,
        extras: dict[str, object] | None = None,
    ) -> Section:
        """Create a section node.

        Args:
            document_id: Parent document identifier.
            counter: Ordinal section counter.
            title: Section title text.
            level: Outline level.
            role: Semantic role label.
            page_number: Page where the heading appeared.
            extras: Additional metadata values.

        Returns:
            New ``Section`` instance.
        """
        payload = {"role": role, "page_number": page_number}
        if extras:
            payload.update(extras)
        return Section(
            id=f"{document_id}-section-{counter}",
            title=title,
            level=level,
            metadata=Metadata(extras=payload),
        )

    def _to_paragraph(
        self,
        block: LogicalBlock,
        *,
        document_id: str,
        counter: int,
    ) -> Paragraph:
        """Convert a content block into a ``Paragraph`` value object.

        Args:
            block: Source logical block.
            document_id: Parent document identifier.
            counter: Ordinal paragraph counter.

        Returns:
            Paragraph preserving raw text and page provenance.
        """
        return Paragraph(
            id=f"{document_id}-para-{counter}",
            text=block.text,
            order=counter - 1,
            metadata=Metadata(
                extras={
                    "block_id": block.id,
                    "block_kind": block.kind.value,
                    "page_number": block.page_number,
                    "order": block.order,
                }
            ),
        )

    @staticmethod
    def _first_page(blocks: list[LogicalBlock]) -> int:
        """Return the first page number found in blocks.

        Args:
            blocks: Document blocks.

        Returns:
            Page number, defaulting to 1.
        """
        if not blocks:
            return 1
        return blocks[0].page_number
