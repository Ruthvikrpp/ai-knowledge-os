from types import SimpleNamespace

from backend.ai.nvidia import NVIDIAEmbeddingProvider, create_chat_provider, create_embedding_provider


class _FakeEmbeddings:
    def __init__(self, dims: int = 1536) -> None:
        self.kwargs: dict = {}
        self.dims = dims

    def create(self, **kwargs):
        self.kwargs = kwargs
        return SimpleNamespace(
            data=[SimpleNamespace(embedding=[0.0] * self.dims)],
            usage=SimpleNamespace(prompt_tokens=1, total_tokens=1),
        )


def _provider(**kwargs) -> tuple[NVIDIAEmbeddingProvider, _FakeEmbeddings]:
    provider = NVIDIAEmbeddingProvider(api_key="test", dimensions=1536, **kwargs)
    fake = _FakeEmbeddings()
    provider.client = SimpleNamespace(embeddings=fake)
    return provider, fake


def test_embedding_provider_sends_nvidia_defaults() -> None:
    provider, fake = _provider()
    vectors, usage = provider.embed_with_usage(["hello"], input_type="query")

    assert len(vectors) == 1
    assert fake.kwargs["model"] == "nvidia/nemotron-3.5-embed-1b"
    assert fake.kwargs["dimensions"] == 1536
    assert fake.kwargs["extra_body"] == {"input_type": "query"}
    assert usage == {"prompt_tokens": 1, "total_tokens": 1}


def test_embedding_provider_can_omit_input_type_and_dimensions() -> None:
    provider, fake = _provider(send_input_type=False, send_dimensions=False)
    provider.embed_with_usage(["hello"], input_type="query")

    assert "extra_body" not in fake.kwargs
    assert "dimensions" not in fake.kwargs


def test_factories_accept_generic_openai_compatible_env(monkeypatch) -> None:
    monkeypatch.setenv("LLM_API_KEY", "generic-key")
    monkeypatch.setenv("LLM_BASE_URL", "http://localhost:11434/v1")
    monkeypatch.setenv("EMBEDDING_MODEL", "nomic-embed-text")
    monkeypatch.setenv("EMBEDDING_DIMENSIONS", "768")
    monkeypatch.setenv("CHAT_MODEL", "llama3.2")
    monkeypatch.delenv("NVIDIA_API_KEY", raising=False)

    embedding = create_embedding_provider()
    chat = create_chat_provider()

    assert embedding.model == "nomic-embed-text"
    assert embedding.dimensions == 768
    assert embedding.base_url == "http://localhost:11434/v1"
    assert chat.model == "llama3.2"
    assert chat.base_url == "http://localhost:11434/v1"
