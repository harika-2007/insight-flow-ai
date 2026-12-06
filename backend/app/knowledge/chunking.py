"""Configurable, page-aware chunking with overlap.

Chunks never span a page boundary: a citation that points at page 4 must quote
text that is actually on page 4. Within a page the text is cut close to
``chunk_size`` characters, preferring paragraph and sentence boundaries, and
each new chunk starts ``overlap`` characters before the previous one ended so a
sentence straddling a boundary is still retrievable from either side.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from typing import Final

from app.knowledge.types import Chunk, ContentPage

#: Preferred cut points, longest first: paragraph, line, sentence, clause.
BOUNDARIES: Final[tuple[str, ...]] = ("\n\n", "\n", ". ", "? ", "! ", "; ", ", ")
#: A boundary is only used if it falls in the last part of the window.
MIN_BOUNDARY_RATIO: Final = 0.55


def chunk_pages(
    pages: Sequence[ContentPage], *, chunk_size: int, overlap: int
) -> list[Chunk]:
    """Split pages into overlapping chunks, preserving page numbers."""
    if chunk_size < 1:
        raise ValueError("chunk_size must be positive")

    # Defensive clamp: an overlap that large would stop the loop advancing.
    effective_overlap = min(max(0, overlap), chunk_size // 2)
    chunks: list[Chunk] = []

    for page in pages:
        text = page.text
        if not text.strip():
            continue

        start = 0
        length = len(text)
        while start < length:
            limit = min(start + chunk_size, length)
            end = limit if limit >= length else _cut_point(text, start, limit)
            piece = text[start:end].strip()
            if piece:
                chunks.append(
                    Chunk(
                        index=len(chunks),
                        text=piece,
                        page_number=page.page_number,
                        char_start=start,
                        char_end=end,
                    )
                )
            if end >= length:
                break
            start = max(end - effective_overlap, start + 1)

    return chunks


def _cut_point(text: str, start: int, limit: int) -> int:
    """Choose an end offset at or before ``limit``, near a natural boundary."""
    window = text[start:limit]
    floor = int(len(window) * MIN_BOUNDARY_RATIO)
    best = -1
    for token in BOUNDARIES:
        index = window.rfind(token)
        if index >= floor:
            best = max(best, index + len(token))
    return start + best if best > 0 else limit


def iter_chunk_texts(chunks: Iterable[Chunk]) -> Iterable[str]:
    """Convenience for embedding batches."""
    for chunk in chunks:
        yield chunk.text
