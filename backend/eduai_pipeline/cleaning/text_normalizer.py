"""Pure text normalization helpers for the cleaning module.

These functions operate on strings only. They do not alter document
hierarchy or section titles.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable

_FTFY_FIX_TEXT: Callable[[str], str] | None
try:
    from ftfy import fix_text as _FTFY_FIX_TEXT
except ImportError:  # pragma: no cover - optional dependency
    _FTFY_FIX_TEXT = None

# Zero-width / BOM / bidi marks / soft hyphen, etc.
_INVISIBLE_RE = re.compile(
    "["
    "\u00ad"  # soft hyphen
    "\u200b-\u200f"  # zero-width + directional marks
    "\u202a-\u202e"  # bidi embeddings
    "\u2060-\u2064"  # word joiner / invisible operators
    "\ufeff"  # BOM / ZWNBSP
    "\u2066-\u2069"  # isolate marks
    "]"
)
_HYPHEN_LINEBREAK_RE = re.compile(r"(?<=\w)-\n(?=\w)")
_MULTISPACE_RE = re.compile(r"[^\S\n]+")
_MULTI_BLANK_LINES_RE = re.compile(r"\n{3,}")
_SURROGATE_RE = re.compile(r"[\ud800-\udfff]")


def fix_encoding(text: str) -> str:
    """Repair common encoding issues when ``ftfy`` is installed.

    Args:
        text: Raw input text.

    Returns:
        Encoding-repaired text, or the original text when ``ftfy`` is absent.
    """
    if _FTFY_FIX_TEXT is None:
        return text
    return _FTFY_FIX_TEXT(text)


def remove_invalid_unicode(text: str) -> str:
    """Drop invalid Unicode code points and lone surrogates.

    Args:
        text: Raw input text.

    Returns:
        Text without invalid Unicode scalars.
    """
    cleaned = _SURROGATE_RE.sub("", text)
    cleaned = cleaned.encode("utf-8", errors="ignore").decode("utf-8")
    return "".join(
        char
        for char in cleaned
        if unicodedata.category(char) != "Cs"
    )


def remove_invisible_characters(text: str) -> str:
    """Remove invisible / zero-width characters.

    Args:
        text: Raw input text.

    Returns:
        Text without invisible characters.
    """
    return _INVISIBLE_RE.sub("", text)


def join_hyphenated_linebreaks(text: str) -> str:
    """Join word hyphenations split across line breaks.

    Example:
        ``informa-\\ntion`` → ``information``

    Args:
        text: Raw input text.

    Returns:
        Text with hyphenated line-break césures rejoined.
    """
    return _HYPHEN_LINEBREAK_RE.sub("", text)


def normalize_whitespace(text: str) -> str:
    """Collapse repeated horizontal spaces and useless blank lines.

    Newlines separating paragraphs are preserved as a single blank line
    maximum. Horizontal whitespace runs become a single space.

    Args:
        text: Raw input text.

    Returns:
        Whitespace-normalized text.
    """
    cleaned = text.replace("\r\n", "\n").replace("\r", "\n")
    cleaned = _MULTISPACE_RE.sub(" ", cleaned)
    cleaned = _MULTI_BLANK_LINES_RE.sub("\n\n", cleaned)
    lines = [line.rstrip(" \t") for line in cleaned.split("\n")]
    while lines and lines[0] == "":
        lines.pop(0)
    while lines and lines[-1] == "":
        lines.pop()
    return "\n".join(lines)


def normalize_text(text: str) -> str:
    """Apply the full cleaning chain to a text payload.

    Args:
        text: Raw input text.

    Returns:
        Cleaned text.
    """
    if not text:
        return text
    cleaned = fix_encoding(text)
    cleaned = remove_invalid_unicode(cleaned)
    cleaned = remove_invisible_characters(cleaned)
    cleaned = join_hyphenated_linebreaks(cleaned)
    cleaned = normalize_whitespace(cleaned)
    return cleaned
