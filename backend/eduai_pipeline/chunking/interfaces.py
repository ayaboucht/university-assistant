"""Legacy chunking interface aliases."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Sequence

from chunking.base import AbstractChunker
from models.pipeline_context import PipelineContext

# Backward-compatible name used by earlier architecture sketches.
Chunker = AbstractChunker


class ChunkingStrategy(ABC):
    """Strategy for deciding how a text payload is split."""

    @abstractmethod
    def split(
        self,
        text: str,
        *,
        context: PipelineContext | None = None,
    ) -> Sequence[str]:
        """Split text into chunk payloads."""


__all__ = ["Chunker", "ChunkingStrategy"]
