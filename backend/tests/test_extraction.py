import io

import pytest
from docx import Document as DocxDocument
from pypdf import PdfWriter

from backend.services.exceptions import ExtractionError, UnsupportedFileError
from backend.services.extraction import extract_docx, extract_markdown, extract_pdf, extract_text


def test_markdown_extracts_text() -> None:
    segment = extract_markdown(b"# Title\n\nHello world")
    assert segment.text == "# Title\n\nHello world"
    assert segment.page_number == 1


def test_markdown_invalid_utf8_raises() -> None:
    with pytest.raises(ExtractionError):
        extract_markdown(b"\xff\xfe\x00invalid")


def test_unsupported_extension_raises() -> None:
    with pytest.raises(UnsupportedFileError):
        extract_text("file.txt", "text/plain", b"x")


def test_docx_extracts_text() -> None:
    document = DocxDocument()
    document.add_paragraph("Hello from DOCX")
    buffer = io.BytesIO()
    document.save(buffer)
    segment = extract_docx(buffer.getvalue())
    assert "Hello from DOCX" in segment.text


def test_pdf_extracts_pages() -> None:
    writer = PdfWriter()
    writer.add_blank_page(width=612, height=792)
    buffer = io.BytesIO()
    writer.write(buffer)
    segments = extract_pdf(buffer.getvalue())
    assert segments == []


def test_pdf_invalid_raises() -> None:
    with pytest.raises(ExtractionError):
        extract_pdf(b"not a pdf")
