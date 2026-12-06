"""Unit tests for the grounding rules.

Citation resolution is the safety boundary between a model's reply and what a
client sees, so it is tested without a database, a vector store or a model.
"""

from __future__ import annotations

from app.knowledge.retrieval import resolve_matches
from app.knowledge.types import RetrievedChunk, VectorMatch
from app.services.knowledge import EXCERPT_CHARS, MAX_CITATIONS, _excerpt, _resolve_citations


def chunk(number: int, *, document_id: int = 1, page: int | None = 2) -> RetrievedChunk:
    return RetrievedChunk(
        document_id=document_id,
        document_name=f"handbook-{document_id}.pdf",
        page_number=page,
        chunk_index=number,
        text=f"Warranty text for chunk {number}.",
        score=0.9 - number * 0.01,
    )


# --- citation resolution ---------------------------------------------------
def test_valid_citation_numbers_map_to_real_chunks() -> None:
    chunks = [chunk(0), chunk(1), chunk(2)]
    citations = _resolve_citations([2, 1], chunks)

    assert [citation.number for citation in citations] == [2, 1]
    assert citations[0].document_name == "handbook-1.pdf"
    # Citation 2 is the second retrieved chunk, not the chunk numbered 2.
    assert citations[0].chunk_index == chunks[1].chunk_index
    assert citations[0].page_number == 2
    assert citations[0].excerpt == chunks[1].text
    assert citations[1].chunk_index == chunks[0].chunk_index


def test_out_of_range_citations_are_discarded() -> None:
    chunks = [chunk(0), chunk(1)]
    assert _resolve_citations([0, 3, 99, -1], chunks) == []


def test_partially_invalid_citations_keep_only_the_valid_ones() -> None:
    citations = _resolve_citations([1, 42], [chunk(0)])
    assert [citation.number for citation in citations] == [1]


def test_duplicate_citations_are_collapsed() -> None:
    citations = _resolve_citations([1, 1, "1"], [chunk(0), chunk(1)])
    assert [citation.number for citation in citations] == [1]


def test_numeric_strings_are_accepted_and_junk_is_ignored() -> None:
    assert [c.number for c in _resolve_citations(["2"], [chunk(0), chunk(1)])] == [2]
    assert _resolve_citations(["abc", None, True, {"n": 1}], [chunk(0)]) == []


def test_non_list_citation_payload_is_rejected() -> None:
    assert _resolve_citations("1,2", [chunk(0)]) == []
    assert _resolve_citations(None, [chunk(0)]) == []


def test_citation_count_is_capped() -> None:
    chunks = [chunk(index) for index in range(10)]
    citations = _resolve_citations(list(range(1, 11)), chunks)
    assert len(citations) == MAX_CITATIONS


def test_citations_never_copy_a_name_from_the_model() -> None:
    """Every field comes from the stored chunk, not from model output."""
    citations = _resolve_citations([1], [chunk(0, document_id=8)])
    assert citations[0].document_name == "handbook-8.pdf"
    assert citations[0].document_id == 8


# --- retrieval payload hygiene ---------------------------------------------
def test_malformed_payloads_are_dropped() -> None:
    matches = [
        VectorMatch(id="a", score=0.9, payload={"document_id": 1}),
        VectorMatch(id="b", score=0.8, payload={"document_id": "1", "text": "x"}),
        VectorMatch(id="c", score=0.7, payload={"document_id": 2, "text": "   "}),
        VectorMatch(
            id="d",
            score=0.6,
            payload={
                "document_id": 3,
                "document_name": "ok.txt",
                "chunk_index": 0,
                "text": "kept",
            },
        ),
    ]

    resolved = resolve_matches(matches)
    assert [item.document_id for item in resolved] == [3]
    assert resolved[0].page_number is None


def test_duplicate_hits_are_collapsed_and_sorted() -> None:
    payload = {
        "document_id": 1,
        "document_name": "a.txt",
        "chunk_index": 4,
        "text": "text",
    }
    matches = [
        VectorMatch(id="a", score=0.5, payload=payload),
        VectorMatch(id="b", score=0.8, payload=payload),
    ]
    resolved = resolve_matches(matches)
    assert len(resolved) == 1
    assert resolved[0].score == 0.8


# --- excerpts --------------------------------------------------------------
def test_excerpt_is_collapsed_and_truncated() -> None:
    assert _excerpt("a\n\n b\t c") == "a b c"
    long = "word " * 200
    excerpt = _excerpt(long)
    assert len(excerpt) <= EXCERPT_CHARS + 1  # at most the limit plus the ellipsis
    assert excerpt.endswith("…")
    assert not excerpt[:-1].endswith(" ")
