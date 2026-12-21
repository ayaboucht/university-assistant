"""Domain models for the pedagogical RAG pipeline.

These types define data contracts between stages. They contain no
business logic, disk access, or network access.
"""

from models.block_kind import BlockKind
from models.bounding_box import BoundingBox
from models.chunk import Chunk
from models.document import Document
from models.embedded_chunk import EmbeddedChunk
from models.extraction_result import ExtractionResult
from models.image import Image
from models.logical_block import LogicalBlock
from models.metadata import Metadata
from models.page import Page
from models.paragraph import Paragraph
from models.parsed_document import ParsedDocument
from models.pipeline_context import PipelineContext
from models.section import Section
from models.structured_document import StructuredDocument
from models.table import Table

__all__ = [
    "BlockKind",
    "BoundingBox",
    "Chunk",
    "Document",
    "EmbeddedChunk",
    "ExtractionResult",
    "Image",
    "LogicalBlock",
    "Metadata",
    "Page",
    "Paragraph",
    "ParsedDocument",
    "PipelineContext",
    "Section",
    "StructuredDocument",
    "Table",
]
