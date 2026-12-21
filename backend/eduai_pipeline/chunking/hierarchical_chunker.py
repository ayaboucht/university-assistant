"""Hierarchical chunker for structured pedagogical documents."""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass, field
from typing import Sequence

from chunking.base import AbstractChunker
from chunking.tokenizer import TiktokenCounter, TokenCounter
from models.chunk import Chunk
from models.metadata import Metadata
from models.paragraph import Paragraph
from models.pipeline_context import PipelineContext
from models.section import Section
from models.structured_document import StructuredDocument
from utils.exceptions import ChunkingError

_WORD_RE = re.compile(r"[A-Za-zÀ-ÖØ-öø-ÿ0-9]{3,}")
_EXERCISE_PATTERN = re.compile(
    r"^\s*(?:exercice|travaux\s+pratiques|tp|td|ex[o\.]?|partie|part|probl[èe]me|t[aâä]che|task|sujet)\s+(?:[0-9]+|[IVXLCDM]+|[A-Z])\b",
    re.IGNORECASE
)
_QUESTION_EXERCISE_PATTERN = re.compile(
    r"^\s*(?:exercice|travaux\s+pratiques|tp|td|ex[o\.]?|partie|part|probl[èe]me|t[aâä]che|task|sujet|question|q)\s+(?:[0-9]+|[IVXLCDM]+|[A-Z])\b",
    re.IGNORECASE
)
_QUESTION_PATTERN = re.compile(
    r"^\s*(?:[0-9]+|[a-z])\s*[\.\)]\s*",
    re.IGNORECASE
)
_QCM_QUESTION_PATTERN = re.compile(
    r"^\s*(?:question|q)\s*[0-9]+|^\s*[0-9]+\s*[\.\)]",
    re.IGNORECASE
)


@dataclass(slots=True)
class _ExerciseDraft:
    """Mutable accumulator used for exercise grouping."""

    parts: list[str] = field(default_factory=list)
    chapter: str | None = None
    section: str | None = None
    subsection: str | None = None
    page_start: int | None = None
    page_end: int | None = None
    section_ids: list[str] = field(default_factory=list)


@dataclass(slots=True)
class _ContentUnit:
    """Atomic hierarchical unit: heading + its direct body content."""

    title: str
    bodies: list[str]
    chapter: str | None
    section: str | None
    subsection: str | None
    page_start: int
    page_end: int
    section_id: str


@dataclass(slots=True)
class _ChunkDraft:
    """Mutable accumulator used while packing a chapter."""

    parts: list[str] = field(default_factory=list)
    chapter: str | None = None
    section: str | None = None
    subsection: str | None = None
    page_start: int | None = None
    page_end: int | None = None
    section_ids: list[str] = field(default_factory=list)

    def append(
        self,
        text: str,
        *,
        chapter: str | None,
        section: str | None,
        subsection: str | None,
        page_start: int,
        page_end: int,
        section_id: str,
    ) -> None:
        """Append a text fragment and update provenance bounds."""
        if text:
            self.parts.append(text)
        if self.chapter is None:
            self.chapter = chapter
        if self.section is None:
            self.section = section
        if self.subsection is None:
            self.subsection = subsection
        self.page_start = (
            page_start
            if self.page_start is None
            else min(self.page_start, page_start)
        )
        self.page_end = (
            page_end if self.page_end is None else max(self.page_end, page_end)
        )
        if section_id not in self.section_ids:
            self.section_ids.append(section_id)

    @property
    def text(self) -> str:
        """Return joined draft text."""
        return "\n\n".join(part for part in self.parts if part)


class HierarchicalChunker(AbstractChunker):
    """Chunk a ``StructuredDocument`` while respecting outline hierarchy.

    Chapters are processed in isolation. Section titles stay attached to
    their content. Token counts come from a configurable tokenizer
    (``tiktoken`` by default).
    """

    def __init__(
        self,
        *,
        min_tokens: int = 300,
        max_tokens: int = 500,
        overlap_tokens: int = 50,
        token_counter: TokenCounter | None = None,
    ) -> None:
        """Configure hierarchical chunking bounds.

        Args:
            min_tokens: Preferred minimum chunk size.
            max_tokens: Hard maximum chunk size.
            overlap_tokens: Token overlap between consecutive splits.
            token_counter: Optional tokenizer implementation.

        Raises:
            ValueError: If bounds are inconsistent.
        """
        if min_tokens < 1:
            raise ValueError("min_tokens must be >= 1.")
        if max_tokens < min_tokens:
            raise ValueError("max_tokens must be >= min_tokens.")
        if overlap_tokens < 0:
            raise ValueError("overlap_tokens must be >= 0.")
        if overlap_tokens >= max_tokens:
            raise ValueError("overlap_tokens must be < max_tokens.")

        self._min_tokens = min_tokens
        self._max_tokens = max_tokens
        self._overlap_tokens = overlap_tokens
        self._token_counter = token_counter or TiktokenCounter()

    @property
    def name(self) -> str:
        """Return the chunker identifier."""
        return "hierarchical"

    def chunk(
        self,
        document: StructuredDocument,
        *,
        context: PipelineContext | None = None,
    ) -> Sequence[Chunk]:
        """Transform a structured document into provenance-aware chunks.

        Args:
            document: Hierarchical structured document.
            context: Optional mutable pipeline context.

        Returns:
            Ordered list of chunks.

        Raises:
            ChunkingError: If the document identifier is missing.
        """
        if not document.document_id:
            raise ChunkingError("StructuredDocument.document_id is required.")

        try:
            document_name = document.metadata.title or document.document_id
            source_path = document.metadata.source

            content_type = None
            if context is not None:
                content_type = context.options.get("content_type")
            if not content_type:
                content_type = document.metadata.extras.get("content_type")

            if content_type == "qcm":
                chunks = self._chunk_qcm(
                    document,
                    document_name=document_name,
                    source_path=source_path,
                    content_type=content_type,
                )
            elif content_type in ["td", "tp", "exercise", "exam", "examen"]:
                # Pass the flat parsed blocks when available for exact ordering
                parsed_doc = context.parsed_document if context is not None else None
                chunks = self._chunk_exercises(
                    document,
                    document_name=document_name,
                    source_path=source_path,
                    content_type=content_type,
                    parsed_document=parsed_doc,
                )
            else:
                # Comportement d'origine préservé pour les cours et articles
                chunks = []
                order = 0
                for chapter_root in document.sections:
                    chapter_chunks, order = self._chunk_chapter(
                        chapter_root,
                        document_id=document.document_id,
                        document_name=document_name,
                        source_path=source_path,
                        start_order=order,
                        content_type=content_type,
                    )
                    chunks.extend(chapter_chunks)
        except ChunkingError:
            raise
        except Exception as exc:  # noqa: BLE001 - boundary conversion
            raise ChunkingError(
                f"Failed to chunk document '{document.document_id}': {exc}"
            ) from exc

        if context is not None:
            context.chunks = list(chunks)
            if context.structured_document is None:
                context.structured_document = document

        return chunks

    def _chunk_qcm(
        self,
        document: StructuredDocument,
        *,
        document_name: str | None,
        source_path: str | None,
        content_type: str | None,
    ) -> list[Chunk]:
        """Chunk a QCM document grouping questions into blocks of 5.

        Strategy:
        1. Collect all paragraph/title fragments from the section tree,
           and sort them by their original doc_order to restore document sequence.
        2. Explode each fragment into lines.
        3. Iterate through lines in correct sequence. Start a new question
           list when a line matches `_QCM_QUESTION_PATTERN`.
        4. Group questions into chunks of at most 5 questions (and within max_tokens).
        """
        # ── 1. Collect fragments from tree (no duplicates) ──────────────────
        @dataclass
        class _Frag:
            text: str
            page: int
            doc_order: int

        frags: list[_Frag] = []
        _seen_orders: set[int] = set()

        def _collect(node: Section) -> None:
            sec_order = int(node.metadata.extras.get("order", -1))
            if node.title and node.title.strip() and sec_order >= 0:
                if sec_order not in _seen_orders:
                    _seen_orders.add(sec_order)
                    page_start, _ = self._page_span(node)
                    frags.append(_Frag(
                        text=node.title.strip(),
                        page=page_start,
                        doc_order=sec_order,
                    ))

            for para in node.paragraphs:
                if not para.text or not para.text.strip():
                    continue
                para_order = int(para.metadata.extras.get("order", -1))
                if para_order >= 0 and para_order in _seen_orders:
                    continue
                if para_order >= 0:
                    _seen_orders.add(para_order)
                page_num = int(para.metadata.extras.get("page_number", 1)) or 1
                frags.append(_Frag(
                    text=para.text.strip(),
                    page=page_num,
                    doc_order=para_order,
                ))

            for item in node.lists:
                if not item.text or not item.text.strip():
                    continue
                item_order = int(item.metadata.extras.get("order", -1))
                if item_order >= 0 and item_order in _seen_orders:
                    continue
                if item_order >= 0:
                    _seen_orders.add(item_order)
                page_num = int(item.metadata.extras.get("page_number", 1)) or 1
                frags.append(_Frag(
                    text=item.text.strip(),
                    page=page_num,
                    doc_order=item_order,
                ))

            for child in node.children:
                _collect(child)

        for root in document.sections:
            _collect(root)

        if not frags:
            return []

        # Sort by doc_order to restore correct sequence
        frags.sort(key=lambda f: f.doc_order if f.doc_order >= 0 else float("inf"))

        # ── 2. Expand to lines ──────────────────────────────────────────────
        @dataclass
        class _Line:
            text: str
            page: int

        lines: list[_Line] = []
        for frag in frags:
            for raw in frag.text.split("\n"):
                stripped = raw.strip()
                if stripped:
                    lines.append(_Line(text=stripped, page=frag.page))

        # ── 3. Parse into individual questions ──────────────────────────────
        questions: list[list[_Line]] = []
        current_question: list[_Line] = []

        for line in lines:
            if _QCM_QUESTION_PATTERN.match(line.text) and current_question:
                questions.append(current_question)
                current_question = [line]
            else:
                current_question.append(line)

        if current_question:
            questions.append(current_question)

        # ── 4. Group questions by 5 (and respect max_tokens limit) ─────────
        chunks: list[Chunk] = []
        order = 0
        current_chunk_lines: list[_Line] = []
        chunk_question_count = 0

        def flush_chunk() -> None:
            nonlocal order
            if current_chunk_lines:
                chunk_text = "\n\n".join(ln.text for ln in current_chunk_lines).strip()
                if chunk_text:
                    pages = [ln.page for ln in current_chunk_lines if ln.page]
                    page_start = min(pages) if pages else 1
                    page_end = max(pages) if pages else page_start

                    chunk = self._build_chunk(
                        chunk_text,
                        document_id=document.document_id,
                        document_name=document_name,
                        source_path=source_path,
                        order=order,
                        page_start=page_start,
                        page_end=page_end,
                        chapter=None,
                        section=None,
                        subsection=None,
                        section_ids=[],
                        content_type=content_type,
                    )
                    chunks.append(chunk)
                    order += 1
                current_chunk_lines.clear()
                nonlocal chunk_question_count
                chunk_question_count = 0

        for q in questions:
            q_text = "\n\n".join(ln.text for ln in q).strip()
            q_tokens = self._token_counter.count(q_text)
            current_tokens = self._token_counter.count("\n\n".join(ln.text for ln in current_chunk_lines))

            if current_chunk_lines and (chunk_question_count >= 5 or (current_tokens + q_tokens > self._max_tokens)):
                flush_chunk()

            current_chunk_lines.extend(q)
            chunk_question_count += 1

        flush_chunk()
        return chunks

        flush_chunk()
        return chunks

    def _chunk_exercises(
        self,
        document: StructuredDocument,
        *,
        document_name: str | None,
        source_path: str | None,
        content_type: str | None,
        parsed_document: "ParsedDocument | None" = None,  # type: ignore[name-defined]
    ) -> list[Chunk]:
        """Chunk an exercise/TD/TP/Exam document: 1 chunk per exercise.

        Strategy
        --------
        1. Walk the section tree (no duplicates) to collect every title and
           paragraph as a flat fragment, keyed by original block order.
        2. Sort all fragments by block order so the real document sequence is
           restored regardless of which tree node they were attached to.
        3. Split each fragment's text into individual lines.
        4. Detect the best split pattern: if the document contains main markers
           (exercice, tp, td, partie, etc.), we split only on those. Otherwise,
           we split on question/q markers as well.
        5. Group lines, migrate trailing "Contexte" lines to the next exercise.
        6. Split any exercise chunks that are too large (exceeding max_tokens)
           into sub-chunks with overlap.
        """
        # ── 1. Collect fragments from tree (no duplicates) ──────────────────
        @dataclass
        class _Frag:
            text: str
            page: int
            doc_order: int

        frags: list[_Frag] = []
        _seen_orders: set[int] = set()

        def _collect(node: Section) -> None:
            sec_order = int(node.metadata.extras.get("order", -1))
            # Only include section titles that have a real block order;
            # root fallback nodes like "Document" have order=-1 and are skipped.
            if node.title and node.title.strip() and sec_order >= 0:
                if sec_order not in _seen_orders:
                    _seen_orders.add(sec_order)
                    page_start, _ = self._page_span(node)
                    frags.append(_Frag(
                        text=node.title.strip(),
                        page=page_start,
                        doc_order=sec_order,
                    ))

            for para in node.paragraphs:
                if not para.text or not para.text.strip():
                    continue
                para_order = int(para.metadata.extras.get("order", -1))
                if para_order >= 0 and para_order in _seen_orders:
                    continue
                if para_order >= 0:
                    _seen_orders.add(para_order)
                page_num = int(para.metadata.extras.get("page_number", 1)) or 1
                frags.append(_Frag(
                    text=para.text.strip(),
                    page=page_num,
                    doc_order=para_order,
                ))

            for item in node.lists:
                if not item.text or not item.text.strip():
                    continue
                item_order = int(item.metadata.extras.get("order", -1))
                if item_order >= 0 and item_order in _seen_orders:
                    continue
                if item_order >= 0:
                    _seen_orders.add(item_order)
                page_num = int(item.metadata.extras.get("page_number", 1)) or 1
                frags.append(_Frag(
                    text=item.text.strip(),
                    page=page_num,
                    doc_order=item_order,
                ))

            for child in node.children:
                _collect(child)

        for root in document.sections:
            _collect(root)

        if not frags:
            return []

        # ── 2. Sort by original block order ─────────────────────────────────
        frags.sort(key=lambda f: f.doc_order if f.doc_order >= 0 else float("inf"))

        # ── 3. Expand to lines ──────────────────────────────────────────────
        @dataclass
        class _Line:
            text: str
            page: int

        lines: list[_Line] = []
        for frag in frags:
            for raw in frag.text.split("\n"):
                stripped = raw.strip()
                if stripped:
                    lines.append(_Line(text=stripped, page=frag.page))

        # ── 4. Detect split pattern ─────────────────────────────────────────
        has_main_markers = any(_EXERCISE_PATTERN.match(line.text) for line in lines)
        split_pattern = _EXERCISE_PATTERN if has_main_markers else _QUESTION_EXERCISE_PATTERN

        # ── 5. Group by exercise/part ───────────────────────────────────────
        groups: list[list[_Line]] = []
        current_group: list[_Line] = []
        _CONTEXT_RE = re.compile(r"^\s*Contexte\b", re.IGNORECASE)

        for line in lines:
            if split_pattern.match(line.text) and current_group:
                # Pull back trailing Contexte lines
                carry: list[_Line] = []
                while current_group and _CONTEXT_RE.match(current_group[-1].text):
                    carry.insert(0, current_group.pop())
                groups.append(current_group)
                current_group = carry + [line]
            else:
                current_group.append(line)

        if current_group:
            groups.append(current_group)

        # Merge groups that don't start with split_pattern (except first group)
        merged: list[list[_Line]] = []
        for grp in groups:
            if merged and not split_pattern.match(grp[0].text):
                merged[-1].extend(grp)
            else:
                merged.append(grp)
        groups = merged

        # ── 6. Split groups exceeding max_tokens (rolling overlap) ────────
        final_groups: list[list[_Line]] = []
        for grp in groups:
            grp_text = "\n\n".join(ln.text for ln in grp)
            if self._token_counter.count(grp_text) <= self._max_tokens:
                final_groups.append(grp)
            else:
                # Rolling split helper
                current_sub: list[_Line] = []
                for line in grp:
                    test_text = "\n\n".join(ln.text for ln in (current_sub + [line]))
                    if self._token_counter.count(test_text) <= self._max_tokens:
                        current_sub.append(line)
                    else:
                        if current_sub:
                            final_groups.append(list(current_sub))
                            # Calculate overlap lines
                            overlap_lines: list[_Line] = []
                            overlap_tokens_count = 0
                            for ol in reversed(current_sub):
                                ol_tok = self._token_counter.count(ol.text)
                                if overlap_tokens_count + ol_tok <= self._overlap_tokens:
                                    overlap_lines.insert(0, ol)
                                    overlap_tokens_count += ol_tok
                                else:
                                    break
                            current_sub = overlap_lines + [line]
                        else:
                            current_sub.append(line)
                if current_sub:
                    final_groups.append(current_sub)
        groups = final_groups

        # ── 7. Build chunks ──────────────────────────────────────────────────
        chunks: list[Chunk] = []
        for order, group in enumerate(groups):
            text = "\n\n".join(ln.text for ln in group).strip()
            if not text:
                continue

            pages = [ln.page for ln in group if ln.page]
            page_start = min(pages) if pages else 1
            page_end = max(pages) if pages else page_start

            chunk = self._build_chunk(
                text,
                document_id=document.document_id,
                document_name=document_name,
                source_path=source_path,
                order=order,
                page_start=page_start,
                page_end=page_end,
                chapter=None,
                section=None,
                subsection=None,
                section_ids=[],
                content_type=content_type,
            )
            chunks.append(chunk)

        return chunks

    def _build_chunk(
        self,
        text: str,
        *,
        document_id: str,
        document_name: str | None,
        source_path: str | None,
        order: int,
        page_start: int,
        page_end: int,
        chapter: str | None,
        section: str | None,
        subsection: str | None,
        section_ids: list[str],
        content_type: str | None,
    ) -> Chunk:
        token_count = self._token_counter.count(text)
        return Chunk(
            id=str(uuid.uuid4()),
            document_id=document_id,
            document_name=document_name,
            text=text,
            chunk_order=order,
            page_start=page_start,
            page_end=page_end,
            chapter=chapter,
            section=section,
            subsection=subsection,
            token_count=token_count,
            keywords=self._keywords(
                text,
                chapter=chapter,
                section=section,
                subsection=subsection,
            ),
            source_path=source_path,
            content_type=content_type,
            metadata=Metadata(
                title=document_name,
                source=source_path,
                extras={
                    "chunker": self.name,
                    "section_ids": list(section_ids),
                    "min_tokens": self._min_tokens,
                    "max_tokens": self._max_tokens,
                    "overlap_tokens": self._overlap_tokens,
                },
            ),
        )

    def _chunk_chapter(
        self,
        chapter_root: Section,
        *,
        document_id: str,
        document_name: str | None,
        source_path: str | None,
        start_order: int,
        content_type: str | None = None,
    ) -> tuple[list[Chunk], int]:
        """Chunk a single chapter subtree without mixing other chapters.

        Args:
            chapter_root: Top-level section for the chapter.
            document_id: Parent document identifier.
            document_name: Document display name.
            source_path: Logical source path.
            start_order: Next chunk order index.

        Returns:
            ``(chunks, next_order)``.
        """
        units = list(self._iter_units(chapter_root))
        drafts: list[_ChunkDraft] = []
        current = _ChunkDraft()

        for unit in units:
            for piece in self._unit_pieces(unit):
                piece_tokens = self._token_counter.count(piece)
                current_tokens = self._token_counter.count(current.text)

                if current.parts and current_tokens + piece_tokens > self._max_tokens:
                    drafts.append(current)
                    # Overlap across distinct hierarchical pieces is skipped so a
                    # section title always remains the leading context of its body.
                    current = _ChunkDraft()

                current.append(
                    piece,
                    chapter=unit.chapter,
                    section=unit.section,
                    subsection=unit.subsection,
                    page_start=unit.page_start,
                    page_end=unit.page_end,
                    section_id=unit.section_id,
                )

                if self._token_counter.count(current.text) >= self._min_tokens:
                    # Keep accumulating until max would be exceeded by next piece.
                    continue

        if current.parts:
            drafts.append(current)

        chunks: list[Chunk] = []
        order = start_order
        for draft in drafts:
            text = draft.text.strip()
            if not text:
                continue
            token_count = self._token_counter.count(text)
            chunk = Chunk(
                id=str(uuid.uuid4()),
                document_id=document_id,
                document_name=document_name,
                text=text,
                chunk_order=order,
                page_start=draft.page_start or 1,
                page_end=draft.page_end or draft.page_start or 1,
                chapter=draft.chapter,
                section=draft.section,
                subsection=draft.subsection,
                token_count=token_count,
                keywords=self._keywords(
                    text,
                    chapter=draft.chapter,
                    section=draft.section,
                    subsection=draft.subsection,
                ),
                source_path=source_path,
                content_type=content_type,
                metadata=Metadata(
                    title=document_name,
                    source=source_path,
                    extras={
                        "chunker": self.name,
                        "section_ids": list(draft.section_ids),
                        "min_tokens": self._min_tokens,
                        "max_tokens": self._max_tokens,
                        "overlap_tokens": self._overlap_tokens,
                    },
                ),
            )
            chunks.append(chunk)
            order += 1
        return chunks, order

    def _iter_units(
        self,
        node: Section,
        *,
        chapter: str | None = None,
        section: str | None = None,
        subsection: str | None = None,
    ) -> list[_ContentUnit]:
        """Collect heading+body units for a chapter subtree.

        Args:
            node: Current section node.
            chapter: Inherited chapter label.
            section: Inherited section label.
            subsection: Inherited subsection label.

        Returns:
            Content units in document order.
        """
        role = str(node.metadata.extras.get("role", ""))
        next_chapter, next_section, next_subsection = self._update_path(
            node,
            role=role,
            chapter=chapter,
            section=section,
            subsection=subsection,
        )

        units: list[_ContentUnit] = []
        bodies = [paragraph.text for paragraph in node.paragraphs if paragraph.text]
        bodies.extend(item.text for item in node.lists if item.text)
        page_start, page_end = self._page_span(node)

        if bodies:
            units.append(
                _ContentUnit(
                    title=node.title,
                    bodies=bodies,
                    chapter=next_chapter,
                    section=next_section,
                    subsection=next_subsection,
                    page_start=page_start,
                    page_end=page_end,
                    section_id=node.id,
                )
            )
        elif not node.children and node.title:
            # Keep leaf headings even when they currently have no body.
            units.append(
                _ContentUnit(
                    title=node.title,
                    bodies=[],
                    chapter=next_chapter,
                    section=next_section,
                    subsection=next_subsection,
                    page_start=page_start,
                    page_end=page_end,
                    section_id=node.id,
                )
            )
        elif node.title and _EXERCISE_PATTERN.match(node.title):
            # Keep intermediate headings if they mark a new exercise.
            units.append(
                _ContentUnit(
                    title=node.title,
                    bodies=[],
                    chapter=next_chapter,
                    section=next_section,
                    subsection=next_subsection,
                    page_start=page_start,
                    page_end=page_end,
                    section_id=node.id,
                )
            )

        for child in node.children:
            units.extend(
                self._iter_units(
                    child,
                    chapter=next_chapter,
                    section=next_section,
                    subsection=next_subsection,
                )
            )
        return units

    def _unit_pieces(self, unit: _ContentUnit) -> list[str]:
        """Split a unit into pieces that respect max token size.

        The section title is prefixed to every piece so a heading is never
        separated from its content.

        Args:
            unit: Hierarchical content unit.

        Returns:
            Text pieces ready for packing.
        """
        title = unit.title.strip()
        bodies = [body.strip() for body in unit.bodies if body and body.strip()]
        if not bodies:
            return [title] if title else []

        pieces: list[str] = []
        current_bodies: list[str] = []

        def flush() -> None:
            if not current_bodies and not title:
                return
            payload = self._format_piece(title, current_bodies)
            pieces.append(payload)
            current_bodies.clear()

        for body in bodies:
            candidate_bodies = [*current_bodies, body]
            candidate = self._format_piece(title, candidate_bodies)
            if self._token_counter.count(candidate) <= self._max_tokens:
                current_bodies.append(body)
                continue

            if current_bodies:
                flush()

            standalone = self._format_piece(title, [body])
            if self._token_counter.count(standalone) <= self._max_tokens:
                current_bodies.append(body)
                continue

            # Oversized single paragraph: split by tokens with title prefix.
            pieces.extend(self._split_oversized_body(title, body))

        if current_bodies:
            flush()
        return pieces

    def _split_oversized_body(self, title: str, body: str) -> list[str]:
        """Split an oversized paragraph while keeping the title prefix.

        Args:
            title: Section title prefix.
            body: Oversized body text.

        Returns:
            Title-prefixed token windows.
        """
        title_prefix = f"{title}\n\n" if title else ""
        title_tokens = self._token_counter.encode(title_prefix)
        available = self._max_tokens - len(title_tokens)
        if available < 1:
            available = self._max_tokens

        body_tokens = self._token_counter.encode(body)
        if not body_tokens:
            return [title] if title else []

        windows: list[str] = []
        start = 0
        step = max(available - self._overlap_tokens, 1)
        while start < len(body_tokens):
            end = min(start + available, len(body_tokens))
            window = self._token_counter.decode(body_tokens[start:end])
            windows.append(f"{title_prefix}{window}".strip())
            if end >= len(body_tokens):
                break
            start += step
        return windows

    def _overlap_prefix(self, text: str) -> str:
        """Return the trailing overlap window for the next chunk.

        Args:
            text: Previous chunk text.

        Returns:
            Overlap text, possibly empty.
        """
        if self._overlap_tokens <= 0 or not text:
            return ""
        tokens = self._token_counter.encode(text)
        if not tokens:
            return ""
        overlap = tokens[-self._overlap_tokens :]
        return self._token_counter.decode(overlap).strip()

    @staticmethod
    def _format_piece(title: str, bodies: list[str]) -> str:
        """Format a title-prefixed content piece.

        Args:
            title: Section title.
            bodies: Body fragments.

        Returns:
            Combined text payload.
        """
        parts: list[str] = []
        if title:
            parts.append(title)
        parts.extend(bodies)
        return "\n\n".join(parts).strip()

    @staticmethod
    def _update_path(
        node: Section,
        *,
        role: str,
        chapter: str | None,
        section: str | None,
        subsection: str | None,
    ) -> tuple[str | None, str | None, str | None]:
        """Update chapter/section/subsection labels from a node.

        Args:
            node: Current section.
            role: Semantic role from metadata.
            chapter: Inherited chapter.
            section: Inherited section.
            subsection: Inherited subsection.

        Returns:
            Updated ``(chapter, section, subsection)`` tuple.
        """
        title = node.title.strip() or None
        if role == "title":
            return chapter or title, section, subsection
        if role == "chapter" or node.level == 0:
            return title or chapter, None, None
        if role == "section" or node.level == 1:
            return chapter, title or section, None
        if role == "subsection" or node.level >= 2:
            return chapter, section, title or subsection
        if chapter is None:
            return title, section, subsection
        if section is None:
            return chapter, title, subsection
        return chapter, section, title or subsection

    @staticmethod
    def _page_span(node: Section) -> tuple[int, int]:
        """Compute page span from a section's paragraphs/lists metadata.

        Args:
            node: Section node.

        Returns:
            ``(page_start, page_end)``.
        """
        pages: list[int] = []
        declared = node.metadata.extras.get("page_number")
        if isinstance(declared, int) and declared >= 1:
            pages.append(declared)

        for paragraph in [*node.paragraphs, *node.lists]:
            page = HierarchicalChunker._paragraph_page(paragraph)
            if page is not None:
                pages.append(page)

        if not pages:
            return 1, 1
        return min(pages), max(pages)

    @staticmethod
    def _paragraph_page(paragraph: Paragraph) -> int | None:
        """Extract page number provenance from paragraph metadata.

        Args:
            paragraph: Paragraph value object.

        Returns:
            Page number when present.
        """
        raw = paragraph.metadata.extras.get("page_number")
        if isinstance(raw, int) and raw >= 1:
            return raw
        return None

    @staticmethod
    def _keywords(
        text: str,
        *,
        chapter: str | None,
        section: str | None,
        subsection: str | None,
    ) -> tuple[str, ...]:
        """Build lightweight keywords from outline labels and text.

        Args:
            text: Chunk text.
            chapter: Chapter label.
            section: Section label.
            subsection: Subsection label.

        Returns:
            Deduplicated keyword tuple.
        """
        keywords: list[str] = []
        for label in (chapter, section, subsection):
            if label:
                keywords.append(label.strip())
        for match in _WORD_RE.findall(text):
            token = match.lower()
            if token not in {item.lower() for item in keywords}:
                keywords.append(token)
            if len(keywords) >= 12:
                break
        return tuple(keywords)
