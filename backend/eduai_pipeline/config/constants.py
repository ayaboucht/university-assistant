"""Pipeline-wide constants.

Structural defaults only — no runtime behavior.
"""

from __future__ import annotations

from typing import Final


class PipelineConstants:
    """Named constants shared across RAG modules."""

    DEFAULT_MAX_PAGES: Final[int] = 1000
    DEFAULT_CHUNK_MIN_TOKENS: Final[int] = 300
    DEFAULT_CHUNK_SIZE: Final[int] = 500
    DEFAULT_CHUNK_OVERLAP: Final[int] = 50
    DEFAULT_EMBEDDING_BATCH_SIZE: Final[int] = 32
    DEFAULT_VECTOR_TOP_K: Final[int] = 5

    STAGE_EXTRACT: Final[str] = "extract"
    STAGE_CLEAN: Final[str] = "clean"
    STAGE_STRUCTURE: Final[str] = "structure"
    STAGE_CHUNK: Final[str] = "chunk"
    STAGE_EMBEDDING: Final[str] = "embedding"
    STAGE_INDEX: Final[str] = "index"

    ENV_FILE_NAME: Final[str] = ".env"
