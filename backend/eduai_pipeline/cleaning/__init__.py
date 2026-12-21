"""Text cleaning module.

Cleans ``StructuredDocument`` body text without modifying section titles
or hierarchy. No chunking or embedding is performed.
"""

from cleaning.base import AbstractCleaner
from cleaning.interfaces import CleaningPipeline, TextCleaner
from cleaning.registry import CleanerRegistry
from cleaning.structured_cleaner import StructuredDocumentCleaner
from cleaning.text_normalizer import normalize_text

__all__ = [
    "AbstractCleaner",
    "CleanerRegistry",
    "CleaningPipeline",
    "StructuredDocumentCleaner",
    "TextCleaner",
    "normalize_text",
]
