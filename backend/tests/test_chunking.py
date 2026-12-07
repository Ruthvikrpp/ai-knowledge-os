from backend.services.chunking import Chunker
from backend.services.extraction import TextSegment


def test_chunk_groups_paragraphs() -> None:
    chunks = Chunker().chunk([TextSegment(page_number=1, text="a\n\nb\n\nc")])
    assert len(chunks) == 1
    assert chunks[0].content == "a\n\nb\n\nc"


def test_chunk_produces_multiple_chunks_with_overlap() -> None:
    paragraphs = [f"paragraph {index} " + "x" * 300 for index in range(20)]
    chunks = Chunker(chunk_size=800, overlap=120).chunk([TextSegment(page_number=1, text="\n\n".join(paragraphs))])
    assert len(chunks) >= 2


def test_chunk_respects_page_metadata() -> None:
    chunks = Chunker().chunk(
        [
            TextSegment(page_number=3, text="word " * 400),
            TextSegment(page_number=7, text="other " * 400),
        ]
    )
    assert len(chunks) == 2
    assert chunks[0].page_number == 3
    assert chunks[1].page_number == 7
