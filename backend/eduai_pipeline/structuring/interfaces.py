"""Legacy structuring interface aliases."""

from __future__ import annotations

from structuring.base import AbstractStructurer

# Backward-compatible name used by earlier architecture sketches.
DocumentStructurer = AbstractStructurer

__all__ = ["DocumentStructurer"]
