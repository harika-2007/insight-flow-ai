"""Upload validation and text extraction.

These run the real parsers: a two-page PDF built by the test helper, a Word
package, and plain text. Nothing here touches the network or the database.
"""

from __future__ import annotations

import pytest

from app.knowledge.errors import (
    EmptyDocumentError,
    FileTooLargeError,
    UnsupportedFileTypeError,
)
from app.knowledge.extraction import clean_text, extract_document, sanitise_filename
from tests.documents import build_docx, build_pdf

MAX_BYTES = 10 * 1024 * 1024


def extract(content: bytes, filename: str):
    return extract_document(content, filename, max_bytes=MAX_BYTES)


# --- plain text ------------------------------------------------------------
def test_txt_is_extracted_with_a_stable_checksum() -> None:
    first = extract(b"Quarterly sales grew by twelve percent.\n", "notes.txt")
    second = extract(b"Quarterly sales grew by twelve percent.\n", "notes.txt")

    assert first.content_type == "text/plain"
    assert first.page_count == 1
    assert first.pages[0].page_number is None
    assert "twelve percent" in first.pages[0].text
    assert first.checksum == second.checksum
    assert len(first.checksum) == 64


def test_cp1252_text_is_decoded_instead_of_rejected() -> None:
    content = "Caf\u00e9 revenue rose sharply in the second quarter.".encode("cp1252")
    document = extract(content, "cafe.txt")
    assert "Caf\u00e9" in document.text
    assert "sharp" in document.text.lower()


# --- PDF -------------------------------------------------------------------
def test_pdf_pages_keep_their_page_numbers() -> None:
    content = build_pdf(
        [
            "Introduction to the NovaMart handbook.",
            "The warranty period for hardware is 24 months from delivery.",
        ]
    )
    document = extract(content, "handbook.pdf")

    assert document.content_type == "application/pdf"
    assert document.page_count == 2
    assert [page.page_number for page in document.pages] == [1, 2]
    assert "Introduction" in document.pages[0].text
    assert "24 months" in document.pages[1].text
    # A page boundary must survive extraction: the second page does not
    # contain the first page's text.
    assert "Introduction" not in document.pages[1].text


# --- DOCX ------------------------------------------------------------------
def test_docx_paragraphs_are_extracted() -> None:
    content = build_docx(
        [
            "Support escalation policy",
            "Tier two tickets are answered within four business hours.",
        ]
    )
    document = extract(content, "policy.docx")

    assert document.page_count == 1
    assert document.pages[0].page_number is None
    assert "escalation policy" in document.text
    assert "four business hours" in document.text


# --- rejections ------------------------------------------------------------
def test_unsupported_extension_is_rejected() -> None:
    with pytest.raises(UnsupportedFileTypeError) as error:
        extract(b"plain text", "payload.exe")
    assert error.value.code == "unsupported_file_type"
    assert error.value.details["supported"] == [".docx", ".pdf", ".txt"]


def test_pdf_extension_without_a_pdf_header_is_rejected() -> None:
    with pytest.raises(UnsupportedFileTypeError):
        extract(b"This is not a PDF at all.", "fake.pdf")


def test_docx_extension_without_a_word_archive_is_rejected() -> None:
    with pytest.raises(UnsupportedFileTypeError):
        extract(b"PK but not really a document", "fake.docx")


def test_binary_content_named_txt_is_rejected() -> None:
    with pytest.raises(UnsupportedFileTypeError):
        extract(b"text\x00\x00binary", "data.txt")


def test_empty_file_is_rejected() -> None:
    with pytest.raises(EmptyDocumentError):
        extract(b"", "empty.txt")


def test_whitespace_only_document_is_rejected() -> None:
    with pytest.raises(EmptyDocumentError):
        extract(b"   \n\n \t \n", "blank.txt")


def test_file_above_the_limit_is_rejected() -> None:
    with pytest.raises(FileTooLargeError) as error:
        extract_document(b"x" * 2048, "big.txt", max_bytes=1024)
    assert error.value.details == {"byte_size": 2048, "max_bytes": 1024}


# --- filenames and cleaning ------------------------------------------------
def test_filename_is_reduced_to_a_safe_basename() -> None:
    assert sanitise_filename("../../etc/passwd") == "passwd"
    assert sanitise_filename(r"C:\Users\me\notes.txt") == "notes.txt"
    assert sanitise_filename("") == "document"
    assert sanitise_filename("..") == "document"
    long_name = "a" * 400 + ".txt"
    assert len(sanitise_filename(long_name)) <= 255


def test_extraction_uses_the_sanitised_name() -> None:
    document = extract(b"Quarterly revenue was strong.", "../../reports/q3.txt")
    assert document.filename == "q3.txt"


def test_text_cleaning_normalises_whitespace_and_control_characters() -> None:
    raw = "Title\r\n\r\n\r\nBody\u00a0text\x07   with   spaces\t and tabs\n\n\n\nEnd"
    cleaned = clean_text(raw)

    assert "\r" not in cleaned
    assert "\x07" not in cleaned
    assert "\n\n\n" not in cleaned
    assert "with spaces and tabs" in cleaned
    assert cleaned.startswith("Title")


def test_unicode_ligatures_are_normalised() -> None:
    assert "office" in clean_text("o\ufb03ce hours").lower()
