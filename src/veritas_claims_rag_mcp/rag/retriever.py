"""Hybrid SQLite FTS5 BM25 + lightweight numpy cosine similarity retriever."""

from __future__ import annotations

import hashlib
import re
import sqlite3
import unicodedata
from pathlib import Path

import numpy as np
from numpy.typing import NDArray
from pydantic import BaseModel, ConfigDict, Field

from veritas_claims_rag_mcp.rag.ingestor import PolicyChunk

_TOKEN_RE = re.compile(r"[a-z0-9]+")
_EMBEDDING_DIM = 128


class RetrievedChunk(BaseModel):
    """Ranked hybrid retrieval result."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    chunk_id: str = Field(min_length=1)
    source_path: str = Field(min_length=1)
    section: str = Field(min_length=1)
    content: str = Field(min_length=1)
    score: float = Field(ge=0.0, le=1.0)


def _embed_text(text: str) -> NDArray[np.float32]:
    """Compute a deterministic normalized 128-d numpy float32 vector."""
    vec = np.zeros(_EMBEDDING_DIM, dtype=np.float32)
    normalized = unicodedata.normalize("NFKC", text).casefold()
    tokens = _TOKEN_RE.findall(normalized)
    if not tokens:
        return vec
    for token in tokens:
        digest = hashlib.blake2b(token.encode("utf-8"), digest_size=8).digest()
        bucket = int.from_bytes(digest[:4], "little") % _EMBEDDING_DIM
        sign = 1.0 if (digest[4] & 1) == 0 else -1.0
        vec[bucket] += sign
    norm = float(np.linalg.norm(vec))
    if norm > 0.0:
        vec /= norm
    return vec


class HybridRetriever:
    """SQLite FTS5 BM25 + numpy dense cosine similarity retriever (< 50MB RAM)."""

    def __init__(self, db_path: Path | str = ":memory:") -> None:
        self._db_path = str(db_path)
        self._conn = sqlite3.connect(self._db_path)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        with self._conn:
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS policy_chunks (
                    chunk_id TEXT PRIMARY KEY,
                    source_path TEXT NOT NULL,
                    section TEXT NOT NULL,
                    content TEXT NOT NULL,
                    embedding BLOB NOT NULL
                )
                """
            )
            self._conn.execute(
                """
                CREATE VIRTUAL TABLE IF NOT EXISTS policy_chunks_fts USING fts5(
                    chunk_id UNINDEXED,
                    section,
                    content
                )
                """
            )

    def index_chunks(self, chunks: list[PolicyChunk]) -> int:
        """Upsert policy chunks into SQLite and FTS5 index."""
        if not chunks:
            return 0
        with self._conn:
            for chunk in chunks:
                emb_bytes = _embed_text(chunk.content).tobytes()
                self._conn.execute(
                    """
                    INSERT INTO policy_chunks (chunk_id, source_path, section, content, embedding)
                    VALUES (?, ?, ?, ?, ?)
                    ON CONFLICT(chunk_id) DO UPDATE SET
                        source_path=excluded.source_path,
                        section=excluded.section,
                        content=excluded.content,
                        embedding=excluded.embedding
                    """,
                    (
                        chunk.chunk_id,
                        chunk.source_path,
                        chunk.section,
                        chunk.content,
                        emb_bytes,
                    ),
                )
                self._conn.execute(
                    "DELETE FROM policy_chunks_fts WHERE chunk_id = ?",
                    (chunk.chunk_id,),
                )
                self._conn.execute(
                    "INSERT INTO policy_chunks_fts (chunk_id, section, content) VALUES (?, ?, ?)",
                    (chunk.chunk_id, chunk.section, chunk.content),
                )
        return len(chunks)

    def search(self, query: str, top_k: int = 5) -> list[RetrievedChunk]:
        """Execute hybrid FTS5 BM25 + numpy cosine similarity search."""
        normalized_query = unicodedata.normalize("NFKC", query).casefold()
        tokens = _TOKEN_RE.findall(normalized_query)
        if not tokens or top_k <= 0:
            return []

        fts_query = " OR ".join(dict.fromkeys(tokens))
        fts_scores: dict[str, float] = {}
        rows_fts = self._conn.execute(
            """
            SELECT chunk_id, bm25(policy_chunks_fts) AS rank
            FROM policy_chunks_fts
            WHERE policy_chunks_fts MATCH ?
            ORDER BY rank
            LIMIT ?
            """,
            (fts_query, top_k * 3),
        ).fetchall()
        for row in rows_fts:
            # SQLite bm25() returns negative values where more negative is better
            raw_rank = float(row["rank"])
            fts_scores[str(row["chunk_id"])] = 1.0 / (1.0 + max(0.0, -raw_rank))

        query_vec = _embed_text(query)
        all_rows = self._conn.execute(
            "SELECT chunk_id, source_path, section, content, embedding FROM policy_chunks"
        ).fetchall()

        scored: list[RetrievedChunk] = []
        for row in all_rows:
            cid = str(row["chunk_id"])
            vec = np.frombuffer(row["embedding"], dtype=np.float32)
            cosine = max(0.0, float(np.dot(query_vec, vec)))
            bm25_norm = 1.0 - fts_scores[cid] if cid in fts_scores else 0.0
            hybrid = min(1.0, max(0.0, 0.55 * cosine + 0.45 * bm25_norm))
            if hybrid > 0.0 or cid in fts_scores:
                scored.append(
                    RetrievedChunk(
                        chunk_id=cid,
                        source_path=str(row["source_path"]),
                        section=str(row["section"]),
                        content=str(row["content"]),
                        score=round(hybrid, 4),
                    )
                )

        scored.sort(key=lambda item: item.score, reverse=True)
        return scored[:top_k]

    def close(self) -> None:
        """Close the underlying SQLite connection."""
        self._conn.close()
