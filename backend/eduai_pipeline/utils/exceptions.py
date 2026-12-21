"""Exception hierarchy for the RAG pipeline."""

from __future__ import annotations


class RAGPipelineError(Exception):
    """Base exception for all RAG pipeline errors."""


class ConfigError(RAGPipelineError):
    """Raised when configuration loading or resolution fails."""


class StorageError(RAGPipelineError):
    """Raised when object storage operations fail."""


class LoaderError(RAGPipelineError):
    """Raised when document loading fails."""


class ExtractionError(RAGPipelineError):
    """Raised when content extraction fails."""


class CleaningError(RAGPipelineError):
    """Raised when text cleaning fails."""


class ParserError(RAGPipelineError):
    """Raised when logical document parsing fails."""


class StructuringError(RAGPipelineError):
    """Raised when document structuring fails."""


class ChunkingError(RAGPipelineError):
    """Raised when chunking fails."""


class EmbeddingError(RAGPipelineError):
    """Raised when embedding generation fails."""


class VectorStoreError(RAGPipelineError):
    """Raised when vector store operations fail."""


class PipelineError(RAGPipelineError):
    """Raised when pipeline orchestration fails."""
