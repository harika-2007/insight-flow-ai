"""Chunking: size, overlap and page boundaries.

A citation is only trustworthy if a chunk never borrows text from another page,
so that property is asserted directly.
"""

from __future__ import annotations

from app.knowledge.chunking import chunk_pages
from app.knowledge.types import ContentPage

LONG_TEXT = " ".join(f"Sentence number {index} carries detail." for index in range(1, 80))


def page(text: str, number: int | None) -> ContentPage:
    return ContentPage(text=text, page_number=number)


def test_short_page_produces_one_chunk() -> None:
    chunks = chunk_pages([page("A short paragraph.", 1)], chunk_size=900, overlap=150)

    assert len(chunks) == 1
    assert chunks[0].index == 0
    assert chunks[0].page_number == 1
    assert chunks[0].text == "A short paragraph."


def test_long_page_is_split_within_the_size_limit() -> None:
    chunks = chunk_pages([page(LONG_TEXT, 3)], chunk_size=300, overlap=60)

    assert len(chunks) > 1
    assert all(len(chunk.text) <= 300 for chunk in chunks)
    assert all(chunk.page_number == 3 for chunk in chunks)
    assert [chunk.index for chunk in chunks] == list(range(len(chunks)))


def test_consecutive_chunks_overlap() -> None:
    chunks = chunk_pages([page(LONG_TEXT, None)], chunk_size=300, overlap=80)

    assert len(chunks) > 1
    for previous, current in zip(chunks, chunks[1:], strict=False):
        # The next chunk starts before the previous one ended.
        assert current.char_start < previous.char_end
        assert previous.char_end - current.char_start <= 80


def test_chunks_never_cross_a_page_boundary() -> None:
    first = "Alpha page content. " * 40
    second = "Beta page content. " * 40
    chunks = chunk_pages(
        [page(first, 1), page(second, 2)], chunk_size=200, overlap=40
    )

    page_one = [chunk for chunk in chunks if chunk.page_number == 1]
    page_two = [chunk for chunk in chunks if chunk.page_number == 2]
    assert page_one and page_two
    assert all("Beta" not in chunk.text for chunk in page_one)
    assert all("Alpha" not in chunk.text for chunk in page_two)
    # Page-one offsets are relative to page one, not to the whole document.
    assert max(chunk.char_end for chunk in page_one) <= len(first)


def test_empty_pages_are_skipped() -> None:
    chunks = chunk_pages(
        [page("", 1), page("Only this page has text.", 2)], chunk_size=900, overlap=100
    )

    assert len(chunks) == 1
    assert chunks[0].page_number == 2
    assert chunks[0].index == 0


def test_overlap_larger_than_chunk_still_terminates() -> None:
    chunks = chunk_pages([page(LONG_TEXT, None)], chunk_size=100, overlap=500)

    assert chunks
    assert all(len(chunk.text) <= 100 for chunk in chunks)
    # Every chunk must make progress even with the clamped overlap.
    starts = [chunk.char_start for chunk in chunks]
    assert starts == sorted(set(starts))


def test_text_is_cut_near_a_sentence_boundary() -> None:
    text = "First sentence ends here. Second sentence follows it closely."
    chunks = chunk_pages([page(text, None)], chunk_size=30, overlap=0)

    assert chunks[0].text.endswith(".")
