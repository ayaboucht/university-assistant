"""Typed settings for the RAG pipeline.

Loads values from environment variables (via ``python-dotenv``) while
preserving the public ``Settings`` dataclass API and existing defaults.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Mapping

from dotenv import load_dotenv

load_dotenv()


def _env_str(name: str, default: str) -> str:
    """Return a string env value or ``default`` when missing/blank."""
    value = os.environ.get(name)
    if value is None or value.strip() == "":
        return default
    return value.strip()


def _env_optional_str(name: str, default: str | None = None) -> str | None:
    """Return an optional string env value or ``default`` when missing/blank."""
    value = os.environ.get(name)
    if value is None or value.strip() == "":
        return default
    return value.strip()


def _env_bool(name: str, default: bool) -> bool:
    """Return a boolean env value or ``default`` when missing/blank/invalid."""
    value = os.environ.get(name)
    if value is None or value.strip() == "":
        return default
    normalized = value.strip().lower()
    if normalized in {"1", "true", "yes", "on"}:
        return True
    if normalized in {"0", "false", "no", "off"}:
        return False
    return default


def _env_int(name: str, default: int) -> int:
    """Return an int env value or ``default`` when missing/blank."""
    value = os.environ.get(name)
    if value is None or value.strip() == "":
        return default
    return int(value.strip())


def _env_optional_int(name: str, default: int | None = None) -> int | None:
    """Return an optional int env value or ``default`` when missing/blank."""
    value = os.environ.get(name)
    if value is None or value.strip() == "":
        return default
    return int(value.strip())


def _default_extras() -> dict[str, str]:
    """Build extras from env keys that have no dedicated Settings field."""
    extras: dict[str, str] = {}
    folder_id = _env_optional_str("GOOGLE_DRIVE_FOLDER_ID")
    if folder_id is not None:
        extras["google_drive_folder_id"] = folder_id
    return extras


@dataclass(frozen=True, slots=True)
class Settings:
    """Immutable application settings surface.

    Instantiating ``Settings()`` reads the current process environment
    (populated by ``load_dotenv()`` at import time). Explicit constructor
    arguments still override environment-derived values.
    """

    environment: str = field(
        default_factory=lambda: _env_str("ENVIRONMENT", "development")
    )
    log_level: str = field(default_factory=lambda: _env_str("LOG_LEVEL", "INFO"))

    # Storage backends
    local_storage_root: str = field(
        default_factory=lambda: _env_str("LOCAL_STORAGE_ROOT", "./data")
    )
    google_drive_enabled: bool = field(
        default_factory=lambda: _env_bool("GOOGLE_DRIVE_ENABLED", False)
    )
    supabase_storage_enabled: bool = field(
        default_factory=lambda: _env_bool("SUPABASE_STORAGE_ENABLED", False)
    )
    supabase_url: str | None = field(
        default_factory=lambda: _env_optional_str("SUPABASE_URL")
    )
    supabase_bucket: str | None = field(
        default_factory=lambda: _env_optional_str("SUPABASE_BUCKET")
    )
    supabase_service_key: str | None = field(
        default_factory=lambda: _env_optional_str("SUPABASE_SERVICE_KEY")
    )

    # Embedding / vector store
    embedding_model: str = field(
        default_factory=lambda: _env_str(
            "EMBEDDING_MODEL",
            "sentence-transformers/all-MiniLM-L6-v2",
        )
    )
    embedding_dimension: int | None = field(
        default_factory=lambda: _env_optional_int("EMBEDDING_DIMENSION")
    )
    vector_store_collection: str = field(
        default_factory=lambda: _env_str(
            "VECTOR_STORE_COLLECTION",
            "document_chunks",
        )
    )

    # Large-document processing defaults
    max_pages_per_document: int = field(
        default_factory=lambda: _env_int("MAX_PAGES_PER_DOCUMENT", 1000)
    )
    chunk_min_tokens: int = 300
    chunk_size: int = field(default_factory=lambda: _env_int("CHUNK_SIZE", 500))
    chunk_overlap: int = field(default_factory=lambda: _env_int("CHUNK_OVERLAP", 50))
    batch_size: int = field(default_factory=lambda: _env_int("BATCH_SIZE", 32))

    extras: Mapping[str, str] = field(default_factory=_default_extras)
