"""Secure upload validation and text extraction for PDF, DOCX and TXT.

Validation is layered so a wrong file fails before any parser runs:

1. the extension must be one of the three supported types;
2. the declared size must be within ``KNOWLEDGE_MAX_UPLOAD_BYTES``;
3. the bytes must match the extension (``%PDF-`` header, a DOCX zip that
   contains ``word/document.xml``, decodable text without NUL bytes);
4. the archive's declared uncompressed size must not be wildly larger than the
   upload, which stops a small zip bomb from exhausting memory;
5. only then is text extracted, cleaned and checked for content.

Extracted text is normalised (Unicode NFKC, CRLF collapsed, control characters
removed, runs of whitespace squeezed) so chunk boundaries and citations line up
with what a reader sees.
"""

from __future__ import annotations

import io
import re
import unicodedata
import zipfile
from collections.abc import Iterable
from pathlib import PurePosixPath
from typing import Final

from app.knowledge.errors import (
    DocumentExtractionError,
    EmptyDocumentError,
    FileTooLargeError,
    UnsupportedFileTypeError,
)
from app.knowledge.types import ContentPage, ExtractedDocument, content_checksum

PDF_MIME: Final = "application/pdf"
DOCX_MIME: Final = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
TEXT_MIME: Final = "text/plain"

EXTENSION_MIME: Final[dict[str, str]] = {
    ".pdf": PDF_MIME,
    ".docx": DOCX_MIME,
    ".txt": TEXT_MIME,
}

#: DOCX stores text as XML; a legitimately large document still expands by less
#: than this factor. Anything above it is treated as a decompression bomb.
MAX_ZIP_EXPANSION: Final = 60
#: A page with fewer characters than this has no usable content.
MIN_DOCUMENT_CHARS: Final = 20
MAX_FILENAME_LENGTH: Final = 255

_CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_INLINE_SPACE = re.compile(r"[ \t\f\v]+")
_PDF_HEADER = b"%PDF-"


def extract_document(
    content: bytes,
    filename: str,
    *,
    max_bytes: int,
    declared_content_type: str | None = None,
) -> ExtractedDocument:
    """Validate ``content`` and return clean, page-aware text.

    ``declared_content_type`` is used only to fill the stored metadata: the
    browser's value is never trusted for the decision, which is made from the
    filename and the bytes themselves.
    """
    safe_name = sanitise_filename(filename)
    extension = PurePosixPath(safe_name).suffix.lower()
    expected_mime = EXTENSION_MIME.get(extension)
    if expected_mime is None:
        raise UnsupportedFileTypeError(
            details={"filename": safe_name, "supported": sorted(EXTENSION_MIME)}
        )

    if not content:
        raise EmptyDocumentError("The uploaded file is empty.")

    if len(content) > max_bytes:
        raise FileTooLargeError(
            f"The uploaded file is {len(content)} bytes; the limit is {max_bytes} bytes.",
            details={"byte_size": len(content), "max_bytes": max_bytes},
        )

    if extension == ".pdf":
        _require_pdf(content, safe_name)
        pages = tuple(_pdf_pages(content, max_bytes))
    elif extension == ".docx":
        _require_docx(content, safe_name, max_bytes)
        pages = (_docx_page(content),)
    else:
        pages = (ContentPage(text=clean_text(_decode_text(content)), page_number=None),)

    pages = tuple(page for page in pages if page.text)
    char_count = sum(len(page.text) for page in pages)
    if char_count < MIN_DOCUMENT_CHARS:
        raise EmptyDocumentError(
            "No extractable text was found. Scanned PDFs need OCR before upload.",
            details={"char_count": char_count},
        )

    return ExtractedDocument(
        filename=safe_name,
        # The extension decides the stored type; the browser's header is only
        # advisory, so a mislabelled upload cannot claim a different parser.
        content_type=expected_mime,
        byte_size=len(content),
        checksum=content_checksum(content),
        pages=pages,
        char_count=char_count,
        page_count=len(pages) or 1,
    )


def sanitise_filename(filename: str | None) -> str:
    """Reduce a client filename to a safe basename.

    Only the basename is kept, so ``../../etc/passwd`` cannot describe a path,
    and control characters are removed before the name is stored or displayed.
    """
    raw = (filename or "").replace("\\", "/")
    base = PurePosixPath(raw).name.strip()
    base = _CONTROL_CHARS.sub("", base).strip()
    if not base or base in {".", ".."}:
        return "document"
    if len(base) > MAX_FILENAME_LENGTH:
        stem = PurePosixPath(base)
        suffix = stem.suffix[:16]
        base = f"{stem.stem[: MAX_FILENAME_LENGTH - len(suffix)]}{suffix}"
    return base


def clean_text(raw: str) -> str:
    """Normalise extracted text without changing its meaning."""
    text = unicodedata.normalize("NFKC", raw)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = text.replace("\u00a0", " ").replace("\u00ad", "")
    text = _CONTROL_CHARS.sub("", text)

    cleaned: list[str] = []
    blank_run = 0
    for line in text.split("\n"):
        stripped = _INLINE_SPACE.sub(" ", line).strip()
        if stripped:
            cleaned.append(stripped)
            blank_run = 0
        else:
            blank_run += 1
            if blank_run == 1:
                cleaned.append("")
    return "\n".join(cleaned).strip()


# -- format guards ----------------------------------------------------------
def _require_pdf(content: bytes, filename: str) -> None:
    if not content.lstrip()[:5].startswith(_PDF_HEADER):
        raise UnsupportedFileTypeError(
            "The file is named .pdf but does not contain a PDF header.",
            details={"filename": filename},
        )


def _require_docx(content: bytes, filename: str, max_bytes: int) -> None:
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            names = set(archive.namelist())
            declared = sum(info.file_size for info in archive.infolist())
    except zipfile.BadZipFile as exc:
        raise UnsupportedFileTypeError(
            "The file is named .docx but is not a Word archive.",
            details={"filename": filename},
        ) from exc

    if "word/document.xml" not in names:
        raise UnsupportedFileTypeError(
            "The Word archive does not contain a document body.",
            details={"filename": filename},
        )
    if declared > max_bytes * MAX_ZIP_EXPANSION:
        raise FileTooLargeError(
            "The Word archive expands far beyond the upload limit.",
            details={"declared_uncompressed_bytes": declared, "max_bytes": max_bytes},
        )


def _decode_text(content: bytes) -> str:
    """Decode a text file, rejecting binary content."""
    if content.startswith((b"\xff\xfe", b"\xfe\xff")):
        try:
            return content.decode("utf-16")
        except UnicodeDecodeError as exc:
            raise DocumentExtractionError("The text file has a broken byte order mark.") from exc

    if b"\x00" in content[:2048]:
        raise UnsupportedFileTypeError(
            "The file is named .txt but contains binary data.",
        )

    for encoding in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            return content.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise DocumentExtractionError("The text file could not be decoded.")


# -- extractors -------------------------------------------------------------
def _pdf_pages(content: bytes, max_bytes: int) -> Iterable[ContentPage]:
    from pypdf import PdfReader
    from pypdf.errors import PdfReadError

    try:
        reader = PdfReader(io.BytesIO(content))
        if reader.is_encrypted:
            # Many PDFs are encrypted with an empty owner password; only an
            # unreadable document is rejected.
            try:
                reader.decrypt("")
            except Exception as exc:  # pypdf raises several types here
                raise DocumentExtractionError(
                    "The PDF is password protected and cannot be read."
                ) from exc
        for number, page in enumerate(reader.pages, start=1):
            try:
                raw = page.extract_text() or ""
            except Exception:  # a single damaged page must not lose the document
                raw = ""
            yield ContentPage(text=clean_text(raw), page_number=number)
    except (PdfReadError, ValueError, OSError) as exc:
        raise DocumentExtractionError("The PDF could not be parsed.") from exc


def _docx_page(content: bytes) -> ContentPage:
    import docx

    try:
        document = docx.Document(io.BytesIO(content))
    except Exception as exc:
        raise DocumentExtractionError("The Word document could not be parsed.") from exc

    blocks = [paragraph.text for paragraph in document.paragraphs]
    for table in document.tables:
        for row in table.rows:
            cells = [cell.text.strip() for cell in row.cells]
            if any(cells):
                blocks.append(" | ".join(cells))
    return ContentPage(text=clean_text("\n".join(blocks)), page_number=None)
