"""Mutable pipeline execution context."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from models.chunk import Chunk
from models.document import Document
from models.embedded_chunk import EmbeddedChunk
from models.extraction_result import ExtractionResult
from models.parsed_document import ParsedDocument
from models.structured_document import StructuredDocument


@dataclass(slots=True)
class PipelineContext:
    """Shared mutable context passed across pipeline stages.

    Stages enrich this object in place so large pedagogical documents
    (up to ~1000 pages) are not recopied between steps.

    Attributes:
        run_id: Unique identifier for the pipeline run.
        source: Logical source path or URI reference.
        options: Stage-specific options.
        document: Loaded document when available.
        extraction_result: Extraction output when available.
        parsed_document: Parsed document when available.
        structured_document: Structured document when available.
        chunks: Chunks produced by the chunking stage.
        embedded_chunks: Embedded chunks produced by the embedding stage.
        extras: Free-form cross-stage annotations.
    """

    run_id: str
    source: str
    options: dict[str, Any] = field(default_factory=dict)
    document: Document | None = None
    extraction_result: ExtractionResult | None = None
    parsed_document: ParsedDocument | None = None
    structured_document: StructuredDocument | None = None
    chunks: list[Chunk] = field(default_factory=list)
    embedded_chunks: list[EmbeddedChunk] = field(default_factory=list)
    extras: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        """Validate required context identifiers.

        Raises:
            ValueError: If run_id or source is empty.
        """
        if not self.run_id:
            raise ValueError("run_id must be a non-empty string.")
        if not self.source:
            raise ValueError("source must be a non-empty string.")
