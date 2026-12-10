from types import SimpleNamespace

from backend.ai.nvidia import NVIDIAEmbeddingProvider


class _FakeEmbeddings:
    def __init__(self) -> None:
        self.kwargs: dict = {}

    def create(self, **kwargs):
        self.kwargs = kwargs
        return SimpleNamespace(
            data=[SimpleNamespace(embedding=[0.0] * 1536)],
            usage=SimpleNamespace(prompt_tokens=1, total_tokens=1),
        )


def test_embedding_provider_sends_input_type_as_extra_body() -> None:
    provider = NVIDIAEmbeddingProvider(api_key="test", dimensions=1536)
    fake = _FakeEmbeddings()
    provider.client = SimpleNamespace(embeddings=fake)

    vectors, usage = provider.embed_with_usage(["hello"], input_type="query")

    assert len(vectors) == 1
    assert fake.kwargs["model"] == "nvidia/nemotron-3.5-embed-1b"
    assert fake.kwargs["extra_body"] == {"input_type": "query"}
    assert usage == {"prompt_tokens": 1, "total_tokens": 1}
