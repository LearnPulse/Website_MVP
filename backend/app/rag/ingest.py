"""Document ingest: read a PDF or text file, chunk it, extract its concepts."""

import io
import logging
import uuid
from typing import Any

from pypdf import PdfReader

from app.agent.concept_extractor import extract_concepts

logger = logging.getLogger(__name__)


# ── Document reading ──────────────────────────────────────────────────────

def _read_pages(data: bytes, file_name: str) -> list[tuple[str, int | None]]:
    if file_name.lower().endswith(".pdf"):
        pages = PdfReader(io.BytesIO(data)).pages
        # Postgres text can't hold NUL characters, which some PDFs contain.
        return [((p.extract_text() or "").replace("\x00", ""), n) for n, p in enumerate(pages, 1)]
    return [(data.decode("utf-8", errors="ignore").replace("\x00", ""), None)]


# ── Chunking ──────────────────────────────────────────────────────────────

def _chunk_pages(
    pages: list[tuple[str, int | None]],
    max_chars: int = 800,
    overlap: int = 100,
) -> list[dict[str, Any]]:
    chunks: list[dict[str, Any]] = []
    for text, page_number in pages:
        if not text:
            continue
        start = 0
        while start < len(text):
            end = min(len(text), start + max_chars)
            chunk = text[start:end].strip()
            if chunk:
                chunks.append({"text": chunk, "page": page_number})
            if end >= len(text):
                break
            start = end - overlap
    return chunks


# ── Main entry point ──────────────────────────────────────────────────────

def process_document(data: bytes, file_name: str) -> dict[str, Any]:
    """Read, chunk and extract concepts. Doesn't touch the database, so it can
    run in a worker thread and be tested without one."""
    source_id = f"source_{uuid.uuid4().hex}"
    chunks = _chunk_pages(_read_pages(data, file_name))
    for i, chunk in enumerate(chunks):
        chunk["id"] = f"{source_id}_{i}"
    concepts, relationships = extract_concepts(chunks)
    logger.info("Processed chunks=%d concepts=%d", len(chunks), len(concepts))
    return {
        "source_id": source_id,
        "chunks": chunks,
        "concepts": concepts,
        "relationships": relationships,
    }
