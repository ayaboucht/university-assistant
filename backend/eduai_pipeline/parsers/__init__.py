"""Document parsing module.

Transforms ``ExtractionResult`` into ``ParsedDocument`` by identifying
flat logical blocks. No cleaning, hierarchy, chunking, or embedding.
"""

from parsers.base import AbstractParser
from parsers.interfaces import DocumentParser
from parsers.logical_parser import LogicalDocumentParser
from parsers.registry import ParserRegistry

__all__ = [
    "AbstractParser",
    "DocumentParser",
    "LogicalDocumentParser",
    "ParserRegistry",
]
