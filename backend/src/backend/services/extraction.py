import io
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from docx import Document as DocxDocument
from pypdf import PdfReader

from backend.services.exceptions import ExtractionError, UnsupportedFileError


@dataclass(frozen=True)
class TextSegment:
    page_number: Optional[int]
    text: str


def extract_markdown(content: bytes) -> TextSegment:
    try:
        text = content.decode("utf-8")
    except UnicodeDecodeError as error:
        raise ExtractionError("markdown content is not valid UTF-8") from error
    return TextSegment(page_number=1, text=text)


def extract_pdf(content: bytes) -> list[TextSegment]:
    try:
        reader = PdfReader(io.BytesIO(content))
        segments: list[TextSegment] = []
        for index, page in enumerate(reader.pages):
            page_text = page.extract_text() or ""
            if page_text.strip():
                segments.append(TextSegment(page_number=index + 1, text=page_text.strip()))
        return segments
    except Exception as error:
        raise ExtractionError(f"failed to extract text from pdf: {type(error).__name__}") from error


def extract_docx(content: bytes) -> TextSegment:
    try:
        document = DocxDocument(io.BytesIO(content))
        parts = [paragraph.text for paragraph in document.paragraphs if paragraph.text and paragraph.text.strip()]
        return TextSegment(page_number=1, text="\n\n".join(parts))
    except Exception as error:
        raise ExtractionError(f"failed to extract text from docx: {type(error).__name__}") from error


def extract_text(filename: str, content_type: str, data: bytes) -> list[TextSegment]:
    ext = Path(filename).suffix.lower()
    if ext == ".pdf":
        return extract_pdf(data)
    if ext == ".docx":
        return [extract_docx(data)]
    if ext in (".md", ".markdown"):
        return [extract_markdown(data)]
    raise UnsupportedFileError(f"unsupported file type: {filename}")
