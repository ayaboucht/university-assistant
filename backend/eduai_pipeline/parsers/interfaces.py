"""Legacy parser interface aliases."""

from __future__ import annotations

from parsers.base import AbstractParser

# Backward-compatible name used by earlier architecture sketches.
DocumentParser = AbstractParser

__all__ = ["DocumentParser"]
