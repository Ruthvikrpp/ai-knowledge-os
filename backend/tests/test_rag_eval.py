import uuid

from backend.services.context import build_context, parse_citations
from backend.services.retrieval import RetrievedChunk


def _chunk(document_id, filename: str, content: str) -> RetrievedChunk:
    return RetrievedChunk(
        chunk_id=uuid.uuid4(),
        document_id=document_id,
        document_filename=filename,
        chunk_index=0,
        page_number=None,
        content=content,
        similarity_score=0.9,
        metadata={},
    )


def test_rag_eval_deterministic_fixture() -> None:
    chunks = [_chunk(uuid.uuid4(), "a.pdf", "alpha beta"), _chunk(uuid.uuid4(), "b.pdf", "gamma delta")]
    context, sources = build_context(chunks, max_context_chars=12000)
    assert "[Source 1: a.pdf" in context  # retrieval recall@k fixture: top source present
    citations = parse_citations("Answer [Source 2: b.pdf] done", chunks)
    assert len(citations) == 1 and citations[0]["document_filename"] == "b.pdf"  # citation faithfulness
    assert build_context([])[0] == ""  # unanswerable / empty context
