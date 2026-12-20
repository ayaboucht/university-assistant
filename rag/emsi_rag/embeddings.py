"""Embedders. Production : sentence-transformers multilingue. Tests/hors-ligne : hachage."""
import re
import unicodedata
import zlib
from typing import Protocol

import numpy as np


class Embedder(Protocol):
    dim: int

    def embed(self, texts: list[str]) -> np.ndarray: ...


class SentenceTransformerEmbedder:
    """Ex. 'intfloat/multilingual-e5-small' (préfixes query:/passage:) ou
    'paraphrase-multilingual-MiniLM-L12-v2' (sans préfixe)."""

    def __init__(self, model: str = "intfloat/multilingual-e5-small"):
        from sentence_transformers import SentenceTransformer

        self.model = SentenceTransformer(model)
        self.dim = self.model.get_sentence_embedding_dimension()
        self.e5 = "e5" in model.lower()

    def embed(self, texts, is_query: bool = False):
        if self.e5:
            texts = [("query: " if is_query else "passage: ") + t for t in texts]
        return np.asarray(self.model.encode(texts, normalize_embeddings=True), dtype="float32")


def _norm(t: str) -> str:
    t = unicodedata.normalize("NFKD", t.lower())
    return re.sub(r"[^a-z0-9 ]+", " ", "".join(c for c in t if not unicodedata.combining(c)))


class HashingEmbedder:
    """Embedder lexical sans dépendance lourde (mots + trigrammes de caractères).
    Sert aux tests et au développement hors-ligne ; moins bon que le sémantique."""

    def __init__(self, dim: int = 2048):
        self.dim = dim

    def embed(self, texts, is_query: bool = False):
        out = np.zeros((len(texts), self.dim), dtype="float32")
        for i, t in enumerate(texts):
            n = _norm(t)
            toks = [w for w in n.split() if len(w) > 2]
            feats = toks + [w[j : j + 3] for w in toks for j in range(max(1, len(w) - 2))]
            for f in feats:
                out[i, zlib.crc32(f.encode()) % self.dim] += 1.0
        out = np.log1p(out)
        norms = np.linalg.norm(out, axis=1, keepdims=True)
        return out / np.where(norms == 0, 1, norms)
