"""UTF-8 Markdown/text and pypdf PDF policy ingestor with bounded token batching."""

from __future__ import annotations

from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field
from pypdf import PdfReader

MAX_BATCH_TOKENS = 3900  # Strictly < 4,000 tokens per ingestion batch


class PolicyChunk(BaseModel):
    """Immutable ingested policy chunk."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    chunk_id: str = Field(min_length=1)
    source_path: str = Field(min_length=1)
    section: str = Field(min_length=1)
    content: str = Field(min_length=1)
    estimated_tokens: int = Field(ge=1, lt=4000)


def estimate_tokens(text: str) -> int:
    """Estimate token count conservatively (1 token ~= 4 chars)."""
    return max(1, (len(text) + 3) // 4)


class PolicyIngestor:
    """Loads UTF-8 Markdown/text and PDF documents into bounded chunks and batches."""

    def __init__(self, chunk_char_limit: int = 1600, overlap_chars: int = 160) -> None:
        if chunk_char_limit <= 0 or overlap_chars < 0 or overlap_chars >= chunk_char_limit:
            raise ValueError("Invalid chunk_char_limit or overlap_chars configuration.")
        self._chunk_char_limit = chunk_char_limit
        self._overlap_chars = overlap_chars

    def load_file_text(self, file_path: Path) -> str:
        """Read .md/.txt (UTF-8) or .pdf (pypdf) file content."""
        suffix = file_path.suffix.lower()
        if suffix in {".md", ".txt"}:
            return file_path.read_text(encoding="utf-8")
        if suffix == ".pdf":
            reader = PdfReader(str(file_path))
            pages = [page.extract_text() or "" for page in reader.pages]
            return "\n".join(pages).strip()
        raise ValueError(f"Unsupported policy file extension: {suffix}")

    def chunk_text(
        self,
        text: str,
        source_path: str,
        section: str = "general",
    ) -> list[PolicyChunk]:
        """Split text into overlapping chunks strictly under 4,000 tokens."""
        cleaned = text.strip()
        if not cleaned:
            return []

        chunks: list[PolicyChunk] = []
        start = 0
        index = 0
        step = self._chunk_char_limit - self._overlap_chars

        while start < len(cleaned):
            end = min(len(cleaned), start + self._chunk_char_limit)
            segment = cleaned[start:end].strip()
            if segment:
                tokens = estimate_tokens(segment)
                if tokens >= 4000:
                    raise ValueError(f"Chunk exceeded 4,000-token ceiling: {tokens}")
                chunks.append(
                    PolicyChunk(
                        chunk_id=f"{Path(source_path).stem}::chunk-{index}",
                        source_path=source_path,
                        section=section,
                        content=segment,
                        estimated_tokens=tokens,
                    )
                )
                index += 1
            if end >= len(cleaned):
                break
            start += step

        return chunks

    def batch_chunks(self, chunks: list[PolicyChunk]) -> list[list[PolicyChunk]]:
        """Group chunks into batches strictly under 4,000 tokens per batch."""
        batches: list[list[PolicyChunk]] = []
        current_batch: list[PolicyChunk] = []
        current_tokens = 0

        for chunk in chunks:
            if current_batch and current_tokens + chunk.estimated_tokens > MAX_BATCH_TOKENS:
                batches.append(current_batch)
                current_batch = []
                current_tokens = 0
            current_batch.append(chunk)
            current_tokens += chunk.estimated_tokens

        if current_batch:
            batches.append(current_batch)
        return batches

    def ingest_file(self, file_path: Path, section: str = "policy") -> list[list[PolicyChunk]]:
        """Load, chunk, and batch a single policy file."""
        text = self.load_file_text(file_path)
        chunks = self.chunk_text(text=text, source_path=str(file_path), section=section)
        return self.batch_chunks(chunks)
