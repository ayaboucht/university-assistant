"""Document structuring module.

Transforms ``ParsedDocument`` into ``StructuredDocument`` by building a
Section parent/child hierarchy. No cleaning, chunking, or embedding.
"""

from structuring.base import AbstractStructurer
from structuring.hierarchical_structurer import HierarchicalStructurer
from structuring.interfaces import DocumentStructurer
from structuring.registry import StructurerRegistry

__all__ = [
    "AbstractStructurer",
    "DocumentStructurer",
    "HierarchicalStructurer",
    "StructurerRegistry",
]
