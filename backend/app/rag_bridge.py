"""Pont entre l’API FastAPI et le package autonome emsi_rag."""

import logging
import shutil
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Annotated, Any, Protocol

from fastapi import Depends

from .config import Settings
from .dependencies import get_settings


class RagGateway(Protocol):
    """Interface minimale attendue par les routes backend."""

    def ask(self, question: str) -> Any:
        """Interroge le moteur RAG et retourne un objet RagAnswer."""

    def ingest_file(
        self, file_path: Path, document_name: str, category: str | None = None
    ) -> int:
        """Indexe un fichier sous son nom d’origine."""

    def delete_document(self, document_name: str) -> None:
        """Retire un document de l’index vectoriel."""


def _ensure_rag_importable() -> None:
    """Ajoute le dossier rag/ au PYTHONPATH si emsi_rag n’est pas installé."""
    for parent in Path(__file__).resolve().parents:
        candidate = parent / "rag"
        if (candidate / "emsi_rag").is_dir():
            rag_dir = str(candidate)
            if rag_dir not in sys.path:
                sys.path.insert(0, rag_dir)
            break


def _pgvector_dsn(database_url: str) -> str:
    """Convertit une URL SQLAlchemy psycopg en DSN PostgreSQL standard."""
    return database_url.replace("postgresql+psycopg://", "postgresql://", 1)


class EmsiRagGateway:
    """Adaptateur thread-safe encapsulant RagService sans modifier rag/."""

    def __init__(self, settings: Settings) -> None:
        """Initialise l’embedder, le store vectoriel et le LLM selon la config."""
        _ensure_rag_importable()
        from emsi_rag import RagService
        from emsi_rag.embeddings import HashingEmbedder, SentenceTransformerEmbedder
        from emsi_rag.llm import ExtractiveLLM, OpenAICompatibleLLM
        from emsi_rag.store import MemoryStore, PgVectorStore

        if settings.rag_embedder == "hashing":
            embedder: Any = HashingEmbedder()
            default_threshold = 0.25
        else:
            embedder = SentenceTransformerEmbedder(settings.rag_embedding_model)
            default_threshold = 0.80

        threshold = (
            settings.rag_threshold
            if settings.rag_threshold is not None
            else default_threshold
        )

        if settings.database_url and settings.database_url.startswith("postgresql"):
            store: Any = PgVectorStore(
                _pgvector_dsn(settings.database_url), embedder.dim
            )
        else:
            store = MemoryStore()

        api_key = settings.llm_api_key or settings.gemini_api_key
        if api_key is not None and api_key.get_secret_value().strip():
            llm: Any = OpenAICompatibleLLM(
                base_url=settings.llm_base_url,
                api_key=api_key.get_secret_value().strip(),
                model=settings.llm_model,
            )
        else:
            llm = ExtractiveLLM()

        self._service = RagService(
            embedder=embedder,
            store=store,
            llm=llm,
            top_k=settings.rag_top_k,
            threshold=threshold,
        )

    def ask(self, question: str) -> Any:
        """Interroge le moteur RAG."""
        return self._service.ask(question)

    def ingest_file(
        self, file_path: Path, document_name: str, category: str | None = None
    ) -> int:
        """Extrait et découpe via le pipeline hiérarchique, puis indexe dans pgvector."""
        from emsi_rag.ingest import build_chunks
        from emsi_rag.models import Chunk as RagChunk

        clean_name = Path(document_name).name
        with TemporaryDirectory() as tmp_dir:
            named_copy = Path(tmp_dir) / clean_name
            shutil.copy2(file_path, named_copy)

            # 1. Essai avec le pipeline hiérarchique (EduAI Nexus)
            try:
                from eduai_pipeline.ingest_adapter import extract_hierarchical_chunks

                extracted = extract_hierarchical_chunks(named_copy, clean_name)
            except Exception:
                logging.getLogger(__name__).warning(
                    "Pipeline hiérarchique indisponible pour %s, repli sur emsi_rag",
                    clean_name,
                    exc_info=True,
                )
                extracted = []

            if extracted:
                self._service.store.delete_document(clean_name)
                rag_chunks = [
                    RagChunk(
                        document_name=clean_name,
                        page=page,
                        text=text,
                        category=category,
                    )
                    for page, text in extracted
                ]
                vecs = self._service.embedder.embed([c.text for c in rag_chunks])
                self._service.store.add(rag_chunks, vecs)
                return len(rag_chunks)

            # 2. Repli sur emsi_rag si le pipeline hiérarchique n’est pas disponible
            count = int(self._service.ingest_file(named_copy, category=category))
            if count == 0:
                chunks = build_chunks(
                    named_copy,
                    category,
                    self._service.chunk_size,
                    self._service.chunk_overlap,
                )
                if chunks:
                    self._service.store.add(
                        chunks, self._service.embedder.embed([c.text for c in chunks])
                    )
                    return len(chunks)
            return count

    def delete_document(self, document_name: str) -> None:
        """Supprime les vecteurs associés à ce nom de document."""
        self._service.store.delete_document(Path(document_name).name)


_cached_gateway: EmsiRagGateway | None = None


def get_rag_gateway(
    settings: Annotated[Settings, Depends(get_settings)],
) -> RagGateway | None:
    """Retourne la passerelle RAG active ou None si le RAG est désactivé."""
    global _cached_gateway
    if not settings.rag_enabled:
        return None
    if _cached_gateway is None:
        _cached_gateway = EmsiRagGateway(settings)
    return _cached_gateway
