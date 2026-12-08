from dataclasses import dataclass
from typing import Optional, Protocol, runtime_checkable


@dataclass(frozen=True)
class CompletionResult:
    answer: str
    usage: Optional[dict] = None


@runtime_checkable
class EmbeddingProvider(Protocol):
    def embed(self, texts: list[str], input_type: str = "passage") -> list[list[float]]:
        """Embed a batch of texts and return one vector per text."""
        ...


@runtime_checkable
class ChatProvider(Protocol):
    def create_completion(self, messages: list[dict], temperature: float, max_tokens: int) -> CompletionResult:
        """Generate a completion from the provided messages."""
        ...
