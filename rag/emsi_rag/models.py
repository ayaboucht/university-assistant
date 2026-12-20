"""Contrat de réponse RAG (à partager avec Aya et Rihab)."""
from pydantic import BaseModel, Field


class Source(BaseModel):
    document_name: str
    page: int | None = None
    excerpt: str


class RagAnswer(BaseModel):
    answer: str
    sources: list[Source] = Field(default_factory=list)
    is_grounded: bool
    abstained: bool


class Chunk(BaseModel):
    document_name: str
    page: int | None
    text: str
    category: str | None = None
