"""The OpenAI embeddings path pointed at another compatible service (e.g. Cloudflare)."""

import importlib
from types import SimpleNamespace

import pytest

from app import embeddings as emb


class FakeClient:
    def __init__(self, dim):
        self.dim, self.models = dim, []
        self.embeddings = SimpleNamespace(create=self.create)

    def create(self, model, input):
        self.models.append(model)
        return SimpleNamespace(data=[SimpleNamespace(embedding=[0.5] * self.dim)])


@pytest.fixture
def client(monkeypatch):
    fake = FakeClient(1024)
    monkeypatch.setattr(emb, "_client", fake)
    monkeypatch.setattr(emb, "_embedding_cache", {})
    monkeypatch.setattr(emb, "EMBEDDING_DIM", 1536)
    monkeypatch.setattr(emb, "HF_EMBEDDING_PAD", True)
    return fake


def test_smaller_vectors_are_padded_to_the_schema_size(client):
    vector = emb.embed("an abstract")
    assert len(vector) == 1536
    assert vector[1023] == 0.5 and vector[1024] == 0.0


def test_model_name_comes_from_the_environment(monkeypatch):
    monkeypatch.setenv("EMBEDDING_MODEL", "@cf/baai/bge-m3")
    monkeypatch.setenv("MOCK_EMBEDDINGS", "true")
    try:
        assert importlib.reload(emb).EMBEDDING_MODEL == "@cf/baai/bge-m3"
    finally:
        monkeypatch.undo()
        importlib.reload(emb)
