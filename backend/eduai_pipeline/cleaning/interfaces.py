"""Legacy cleaning interface aliases and text-level contracts."""

from __future__ import annotations

from abc import ABC, abstractmethod

from cleaning.base import AbstractCleaner
from models.pipeline_context import PipelineContext


class TextCleaner(ABC):
    """Contract for a single string-level cleaning transformation."""

    @abstractmethod
    def clean(
        self,
        text: str,
        *,
        context: PipelineContext | None = None,
    ) -> str:
        """Apply a cleaning transformation to raw text."""


# Backward-compatible name used by earlier architecture sketches.
CleaningPipeline = AbstractCleaner

__all__ = ["CleaningPipeline", "TextCleaner"]
