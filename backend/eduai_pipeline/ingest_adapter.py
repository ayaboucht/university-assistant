"""Adaptateur d’extraction, nettoyage et chunking hiérarchique (EduAI Nexus)."""

from __future__ import annotations

import sys
import uuid
from pathlib import Path

PIPELINE_ROOT = Path(__file__).resolve().parent


def _ensure_pipeline_path() -> None:
    root_str = str(PIPELINE_ROOT)
    if root_str not in sys.path:
        sys.path.insert(0, root_str)


def extract_hierarchical_chunks(
    file_path: Path,
    document_name: str | None = None,
) -> list[tuple[int | None, str]]:
    """Exécute Extraction -> Parsing -> Structuring -> Cleaning -> HierarchicalChunking."""
    _ensure_pipeline_path()

    from chunking.hierarchical_chunker import HierarchicalChunker
    from chunking.registry import ChunkerRegistry
    from chunking.tokenizer import WhitespaceTokenCounter
    from cleaning.registry import CleanerRegistry
    from extractors.registry import ExtractorRegistry
    from models.document import Document
    from models.pipeline_context import PipelineContext
    from parsers.registry import ParserRegistry
    from structuring.registry import StructurerRegistry
    from utils.content_type import detect_content_type

    path = Path(file_path)
    doc_name = document_name or path.name
    doc_id = str(uuid.uuid4())

    extractors = ExtractorRegistry.with_defaults()
    parsers = ParserRegistry.with_defaults()
    structurers = StructurerRegistry.with_defaults()
    cleaners = CleanerRegistry.with_defaults()
    chunkers = ChunkerRegistry()
    chunkers.register(HierarchicalChunker(token_counter=WhitespaceTokenCounter()))

    extraction = extractors.extract(path, document_id=doc_id)
    content_type = detect_content_type(str(path), text_content=extraction.text)
    extraction.metadata.extras["content_type"] = content_type

    context = PipelineContext(
        run_id=str(uuid.uuid4()),
        source=str(path),
        options={"document_path": str(path), "content_type": content_type},
    )
    context.extraction_result = extraction
    context.document = Document(
        id=extraction.document_id,
        name=Path(doc_name).stem,
        source=str(path),
        content=extraction.text,
        pages=list(extraction.pages),
        metadata=extraction.metadata,
    )

    parsed = parsers.parse(extraction, context=context)
    context.parsed_document = parsed

    structured = structurers.structure(parsed, context=context)
    context.structured_document = structured

    cleaned = cleaners.clean(structured, context=context)
    context.structured_document = cleaned

    chunks = list(chunkers.chunk(cleaned, context=context))
    results: list[tuple[int | None, str]] = []
    for chunk in chunks:
        text = chunk.text.strip()
        if not text:
            continue
        headers = [h for h in (chunk.chapter, chunk.section, chunk.subsection) if h]
        prefix = f"[{' > '.join(headers)}]\n" if headers else ""
        results.append((chunk.page_start, f"{prefix}{text}"))
    return results
