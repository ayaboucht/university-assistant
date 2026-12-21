"""Content extraction module.

Transforms source files into ``ExtractionResult`` payloads. No cleaning,
structuring, chunking, or embedding is performed here.
"""

from extractors.base import AbstractExtractor
from extractors.docx_extractor import DocxExtractor
from extractors.pdf_extractor import PdfExtractor
from extractors.pptx_extractor import PptxExtractor
from extractors.registry import ExtractorRegistry

__all__ = [
    "AbstractExtractor",
    "DocxExtractor",
    "ExtractorRegistry",
    "PdfExtractor",
    "PptxExtractor",
]
