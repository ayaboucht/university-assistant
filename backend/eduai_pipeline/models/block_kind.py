"""Logical block kind enumeration for parsed documents."""

from __future__ import annotations

from enum import Enum


class BlockKind(str, Enum):
    """Kind of logical block identified by the parser.

    Values:
        PARAGRAPH: Prose paragraph candidate.
        LINE: Single non-empty text line.
        TEXT_BLOCK: Contiguous run of non-empty lines.
        LIST: Ordered or unordered list run.
        TABLE: Table inherited from extraction.
        FIGURE: Figure/image inherited from extraction.
        CAPTION: Caption-like line associated with a figure or table.
    """

    PARAGRAPH = "paragraph"
    LINE = "line"
    TEXT_BLOCK = "text_block"
    LIST = "list"
    TABLE = "table"
    FIGURE = "figure"
    CAPTION = "caption"
