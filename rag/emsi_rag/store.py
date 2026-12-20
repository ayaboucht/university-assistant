"""Stockage vectoriel : mémoire (tests) et PostgreSQL + pgvector (production)."""
import numpy as np

from .models import Chunk


class MemoryStore:
    def __init__(self):
        self.chunks: list[Chunk] = []
        self.vecs = np.zeros((0, 0), dtype="float32")

    def add(self, chunks: list[Chunk], vecs: np.ndarray) -> None:
        self.chunks += chunks
        self.vecs = vecs if self.vecs.size == 0 else np.vstack([self.vecs, vecs])

    def delete_document(self, name: str) -> None:
        keep = [i for i, c in enumerate(self.chunks) if c.document_name != name]
        self.chunks = [self.chunks[i] for i in keep]
        self.vecs = self.vecs[keep] if keep else np.zeros((0, 0), dtype="float32")

    def search(self, qvec: np.ndarray, k: int) -> list[tuple[Chunk, float]]:
        if not self.chunks:
            return []
        scores = self.vecs @ qvec  # vecteurs normalisés => cosinus
        top = np.argsort(-scores)[:k]
        return [(self.chunks[i], float(scores[i])) for i in top]


class PgVectorStore:
    """Nécessite : pip install psycopg[binary] pgvector ; image pgvector/pgvector:pg16."""

    def __init__(self, dsn: str, dim: int):
        import psycopg
        from pgvector.psycopg import register_vector

        self.conn = psycopg.connect(dsn, autocommit=True)
        self.conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
        register_vector(self.conn)
        self.conn.execute(
            f"""CREATE TABLE IF NOT EXISTS rag_chunks (
                id BIGSERIAL PRIMARY KEY,
                document_name TEXT NOT NULL,
                page INT,
                category TEXT,
                text TEXT NOT NULL,
                embedding vector({dim}) NOT NULL)"""
        )
        self.conn.execute(
            "CREATE INDEX IF NOT EXISTS rag_chunks_emb ON rag_chunks "
            "USING hnsw (embedding vector_cosine_ops)"
        )

    def add(self, chunks, vecs):
        with self.conn.cursor() as cur:
            cur.executemany(
                "INSERT INTO rag_chunks (document_name,page,category,text,embedding) "
                "VALUES (%s,%s,%s,%s,%s)",
                [(c.document_name, c.page, c.category, c.text, v) for c, v in zip(chunks, vecs)],
            )

    def delete_document(self, name):
        self.conn.execute("DELETE FROM rag_chunks WHERE document_name=%s", (name,))

    def search(self, qvec, k):
        rows = self.conn.execute(
            "SELECT document_name,page,category,text,1-(embedding <=> %s) AS score "
            "FROM rag_chunks ORDER BY embedding <=> %s LIMIT %s",
            (qvec, qvec, k),
        ).fetchall()
        return [(Chunk(document_name=r[0], page=r[1], category=r[2], text=r[3]), float(r[4])) for r in rows]
