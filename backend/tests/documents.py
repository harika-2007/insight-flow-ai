"""Builders for real PDF and DOCX uploads in tests.

The fixtures are genuine files, not mocks: a two-page PDF with an xref table and
a Word package with the parts ``python-docx`` expects. That way the extraction
tests exercise the same parsers production uses.
"""

from __future__ import annotations

import io
import zipfile
from collections.abc import Iterable, Sequence
from xml.sax.saxutils import escape


def build_pdf(page_texts: Iterable[str]) -> bytes:
    """Return a minimal, well-formed PDF with one page per string."""
    header = b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n"
    objects: dict[int, bytes] = {
        1: b"<< /Type /Catalog /Pages 2 0 R >>",
        3: (
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica "
            b"/Encoding /WinAnsiEncoding >>"
        ),
    }

    kids: list[int] = []
    next_number = 4
    for text in page_texts:
        page_number = next_number
        content_number = next_number + 1
        next_number += 2
        stream = (
            f"BT /F1 12 Tf 72 720 Td ({_escape_pdf(text)}) Tj ET"
        ).encode("latin-1")
        objects[content_number] = (
            b"<< /Length "
            + str(len(stream)).encode()
            + b" >>\nstream\n"
            + stream
            + b"\nendstream"
        )
        objects[page_number] = (
            "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            f"/Contents {content_number} 0 R "
            "/Resources << /Font << /F1 3 0 R >> >> >>"
        ).encode("latin-1")
        kids.append(page_number)

    kids_refs = " ".join(f"{kid} 0 R" for kid in kids)
    objects[2] = (
        f"<< /Type /Pages /Kids [{kids_refs}] /Count {len(kids)} >>"
    ).encode("latin-1")

    body = bytearray(header)
    offsets: dict[int, int] = {}
    for number in sorted(objects):
        offsets[number] = len(body)
        body.extend(f"{number} 0 obj\n".encode())
        body.extend(objects[number])
        body.extend(b"\nendobj\n")

    largest = max(objects)
    xref_offset = len(body)
    body.extend(f"xref\n0 {largest + 1}\n".encode())
    body.extend(b"0000000000 65535 f \n")
    for number in range(1, largest + 1):
        body.extend(f"{offsets[number]:010d} 00000 n \n".encode())
    body.extend(
        (
            f"trailer\n<< /Size {largest + 1} /Root 1 0 R >>\n"
            f"startxref\n{xref_offset}\n%%EOF\n"
        ).encode()
    )
    return bytes(body)


def build_docx(paragraphs: Sequence[str]) -> bytes:
    """Return a minimal Word package containing the given paragraphs."""
    body = "".join(
        '<w:p><w:r><w:t xml:space="preserve">' + escape(paragraph) + "</w:t></w:r></w:p>"
        for paragraph in paragraphs
    )
    document = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f"<w:body>{body}</w:body></w:document>"
    )
    content_types = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" '
        'ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/word/document.xml" ContentType="application/vnd.'
        'openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
        "</Types>"
    )
    relationships = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/'
        'officeDocument" Target="word/document.xml"/>'
        "</Relationships>"
    )

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", content_types)
        archive.writestr("_rels/.rels", relationships)
        archive.writestr("word/document.xml", document)
    return buffer.getvalue()


def _escape_pdf(text: str) -> str:
    return text.replace("\\", r"\\").replace("(", r"\(").replace(")", r"\)")
