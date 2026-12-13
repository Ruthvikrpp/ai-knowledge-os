import os
import time
from typing import Optional

from openai import APIConnectionError, APIError, OpenAI, RateLimitError

from backend.ai.provider import ChatProvider, CompletionResult, EmbeddingProvider


def _env(*names: str, default: str = "") -> str:
    """Return the first non-empty environment variable among ``names``."""
    for name in names:
        value = os.getenv(name)
        if value is not None and value.strip():
            return value.strip()
    return default


def _flag(name: str, default: bool = True) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


class NVIDIAEmbeddingProvider:
    """OpenAI-compatible embedding adapter. Defaults target the NVIDIA NIM API."""

    def __init__(
        self,
        base_url: str = "https://integrate.api.nvidia.com/v1",
        api_key: Optional[str] = None,
        model: str = "nvidia/nemotron-3.5-embed-1b",
        dimensions: int = 1536,
        max_retries: int = 3,
        batch_size: int = 32,
        send_dimensions: bool = True,
        send_input_type: bool = True,
    ) -> None:
        self.base_url = base_url
        self.api_key = api_key
        self.model = model
        self.dimensions = dimensions
        self.max_retries = max_retries
        self.batch_size = batch_size
        self.send_dimensions = send_dimensions
        self.send_input_type = send_input_type
        self.client = OpenAI(base_url=base_url, api_key=api_key or "missing")

    def _embed_batch(self, batch: list[str], input_type: str) -> tuple[list[list[float]], Optional[dict]]:
        last_error: Exception | None = None
        for attempt in range(self.max_retries):
            try:
                kwargs: dict = {"model": self.model, "input": batch}
                if self.send_dimensions:
                    kwargs["dimensions"] = self.dimensions
                if self.send_input_type:
                    kwargs["extra_body"] = {"input_type": input_type}
                response = self.client.embeddings.create(**kwargs)
                vectors = [list(item.embedding) for item in response.data]
                if len(vectors) != len(batch):
                    raise ValueError("embedding provider returned an unexpected number of vectors")
                for vector in vectors:
                    if len(vector) != self.dimensions:
                        raise ValueError(
                            f"embedding dimension mismatch: expected {self.dimensions}, got {len(vector)}"
                        )
                usage = (
                    {
                        "prompt_tokens": int(getattr(response.usage, "prompt_tokens", 0) or 0),
                        "completion_tokens": int(getattr(response.usage, "completion_tokens", 0) or 0),
                        "total_tokens": int(getattr(response.usage, "total_tokens", 0) or 0),
                    }
                    if response.usage is not None
                    else None
                )
                return vectors, usage
            except (RateLimitError, APIConnectionError, APIError) as error:
                last_error = error
                if attempt < self.max_retries - 1:
                    time.sleep(2**attempt)
        raise RuntimeError(f"embedding provider failed after {self.max_retries} attempts") from last_error

    def embed_with_usage(self, texts: list[str], input_type: str = "passage") -> tuple[list[list[float]], Optional[dict]]:
        if not texts:
            return [], None
        vectors: list[list[float]] = []
        totals = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}
        for start in range(0, len(texts), self.batch_size):
            batch = texts[start : start + self.batch_size]
            batch_vectors, batch_usage = self._embed_batch(batch, input_type)
            vectors.extend(batch_vectors)
            if batch_usage is not None:
                for key in totals:
                    totals[key] += int(batch_usage.get(key) or 0)
        usage = {key: value for key, value in totals.items() if value > 0} or None
        return vectors, usage


class NVIDIAChatProvider:
    """OpenAI-compatible chat adapter for the NVIDIA NIM API."""

    def __init__(
        self,
        base_url: str = "https://integrate.api.nvidia.com/v1",
        api_key: Optional[str] = None,
        model: str = "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning",
        temperature: float = 0.2,
        max_tokens: int = 1024,
        max_retries: int = 3,
    ) -> None:
        self.base_url = base_url
        self.api_key = api_key
        self.model = model
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.max_retries = max_retries
        self.client = OpenAI(base_url=base_url, api_key=api_key or "missing")

    def create_completion(self, messages: list[dict], temperature: float, max_tokens: int) -> CompletionResult:
        last_error: Exception | None = None
        for attempt in range(self.max_retries):
            try:
                response = self.client.chat.completions.create(
                    model=self.model,
                    messages=messages,
                    temperature=temperature,
                    max_tokens=max_tokens,
                )
                content = response.choices[0].message.content or ""
                usage = (
                    {
                        "prompt_tokens": int(getattr(response.usage, "prompt_tokens", 0) or 0),
                        "completion_tokens": int(getattr(response.usage, "completion_tokens", 0) or 0),
                        "total_tokens": int(getattr(response.usage, "total_tokens", 0) or 0),
                    }
                    if response.usage is not None
                    else None
                )
                return CompletionResult(answer=content, usage=usage)
            except (RateLimitError, APIConnectionError, APIError) as error:
                last_error = error
                if attempt < self.max_retries - 1:
                    time.sleep(2**attempt)
        raise RuntimeError(f"chat provider failed after {self.max_retries} attempts") from last_error


def create_embedding_provider() -> EmbeddingProvider:
    api_key = _env("LLM_API_KEY", "NVIDIA_API_KEY")
    if not api_key:
        raise RuntimeError("LLM_API_KEY (or NVIDIA_API_KEY) is not set")
    return NVIDIAEmbeddingProvider(
        base_url=_env("LLM_BASE_URL", "NVIDIA_BASE_URL", default="https://integrate.api.nvidia.com/v1"),
        api_key=api_key,
        model=_env("EMBEDDING_MODEL", "NVIDIA_EMBEDDING_MODEL", default="nvidia/nemotron-3.5-embed-1b"),
        dimensions=int(_env("EMBEDDING_DIMENSIONS", "NVIDIA_EMBEDDING_DIMENSIONS", default="1536")),
        send_dimensions=_flag("EMBEDDING_SEND_DIMENSIONS"),
        send_input_type=_flag("EMBEDDING_SEND_INPUT_TYPE"),
    )


def create_chat_provider() -> ChatProvider:
    api_key = _env("LLM_API_KEY", "NVIDIA_API_KEY")
    if not api_key:
        raise RuntimeError("LLM_API_KEY (or NVIDIA_API_KEY) is not set")
    return NVIDIAChatProvider(
        base_url=_env("LLM_BASE_URL", "NVIDIA_BASE_URL", default="https://integrate.api.nvidia.com/v1"),
        api_key=api_key,
        model=_env("CHAT_MODEL", "NVIDIA_CHAT_MODEL", default="nvidia/nemotron-3-nano-omni-30b-a3b-reasoning"),
        temperature=float(_env("CHAT_TEMPERATURE", default="0.2")),
        max_tokens=int(_env("CHAT_MAX_TOKENS", default="1024")),
    )
