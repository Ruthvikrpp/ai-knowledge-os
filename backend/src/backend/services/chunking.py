from dataclasses import dataclass
from typing import Optional

DEFAULT_CHUNK_SIZE = 800
DEFAULT_OVERLAP = 120


@dataclass
class Chunk:
    content: str
    page_number: Optional[int]
    token_count: int
    metadata: dict


def estimate_tokens(text: str) -> int:
    return max(1, int(len(text) / 4))


def _tail_overlap(content: str, overlap_tokens: int) -> str:
    if overlap_tokens <= 0:
        return ""
    tail = content[-max(1, int(overlap_tokens * 4)) :]
    split = tail.rfind(" ")
    tail = tail[: split + 1] if split >= 0 else tail
    return tail.strip()


class Chunker:
    def __init__(self, chunk_size: int = DEFAULT_CHUNK_SIZE, overlap: int = DEFAULT_OVERLAP) -> None:
        self.chunk_size = chunk_size
        self.overlap = overlap

    def chunk(self, segments) -> list[Chunk]:
        paragraphs: list[tuple[Optional[int], str]] = []
        for segment in segments or []:
            text = (segment.text or "").strip()
            if not text:
                continue
            for paragraph in text.split("\n\n"):
                paragraph = paragraph.strip()
                if paragraph:
                    paragraphs.append((segment.page_number, paragraph))

        groups: list[list[tuple[Optional[int], str]]] = []
        current: list[tuple[Optional[int], str]] = []
        current_tokens = 0
        for page_number, text in paragraphs:
            tokens = estimate_tokens(text)
            if current and current_tokens + tokens > self.chunk_size:
                groups.append(current)
                current = []
                current_tokens = 0
            current.append((page_number, text))
            current_tokens += tokens
        if current:
            groups.append(current)

        chunks: list[Chunk] = []
        for index, group in enumerate(groups):
            content = "\n\n".join(text for _, text in group)
            token_count = estimate_tokens(content)
            page_number = group[0][0]
            if index > 0 and self.overlap > 0:
                tail = _tail_overlap(chunks[index - 1].content, self.overlap)
                if tail:
                    content = f"{tail}\n\n{content}"
                    token_count = estimate_tokens(content)
            chunks.append(
                Chunk(content=content, page_number=page_number, token_count=token_count, metadata={})
            )
        return chunks
