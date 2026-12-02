"""EMBEDDINGS_PROVIDER=hf behind embed(), with a stub sentence-transformers model.

No model download and no torch: sentence_transformers is replaced by a small fake.
"""

import math
import subprocess
import sys
from types import SimpleNamespace

import pytest

from app import embeddings as emb


class FakeSentenceTransformer:
    dim = 768
    instances: list = []

    def __init__(self, name):
        self.name = name
        self.calls = []
        FakeSentenceTransformer.instances.append(self)

    def encode(self, text, normalize_embeddings=False):
        self.calls.append((text, normalize_embeddings))
        base = [((i * 7 + len(text)) % 13 + 1) / 13 for i in range(self.dim)]
        norm = math.sqrt(sum(x * x for x in base))
        return [x / norm for x in base] if normalize_embeddings else base


def _cosine(a, b):
    n = min(len(a), len(b))
    dot = sum(x * y for x, y in zip(a[:n], b[:n]))
    return dot / (math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b)))


@pytest.fixture
def hf(monkeypatch):
    FakeSentenceTransformer.dim = 768
    FakeSentenceTransformer.instances = []
    monkeypatch.setitem(
        sys.modules, "sentence_transformers",
        SimpleNamespace(SentenceTransformer=FakeSentenceTransformer),
    )
    monkeypatch.setattr(emb, "EMBEDDINGS_PROVIDER", "hf")
    monkeypatch.setattr(emb, "_MOCK", False)
    monkeypatch.setattr(emb, "_client", None)
    monkeypatch.setattr(emb, "_hf_model", None)
    monkeypatch.setattr(emb, "EMBEDDING_DIM", 1536)
    monkeypatch.setattr(emb, "HF_EMBEDDING_PAD", True)
    emb.clear_embedding_cache()
    yield FakeSentenceTransformer
    emb.clear_embedding_cache()


def test_default_provider_is_openai():
    # Guards the "do not break the OpenAI default" requirement.
    assert emb.EMBEDDINGS_PROVIDER == "openai"
    assert emb.EMBEDDING_DIM == 1536


def test_hf_vector_is_padded_to_the_schema_dimension(hf):
    vector = emb.embed("BRCA1 and pancreatic cancer")
    assert len(vector) == 1536
    assert all(isinstance(x, float) for x in vector)
    assert vector[768:] == [0.0] * 768


def test_padding_does_not_change_cosine_similarity(hf):
    native_a = hf("m").encode("alpha", normalize_embeddings=True)
    native_b = hf("m").encode("a longer second text", normalize_embeddings=True)
    padded_a, padded_b = emb.embed("alpha"), emb.embed("a longer second text")
    assert _cosine(padded_a, padded_b) == pytest.approx(_cosine(native_a, native_b))


def test_model_is_loaded_once_with_the_configured_name(hf):
    emb.embed("one")
    emb.embed("two")
    assert len(hf.instances) == 1
    assert hf.instances[0].name == emb.HF_EMBEDDING_MODEL == "NeuML/pubmedbert-base-embeddings"
    assert all(normalize for _, normalize in hf.instances[0].calls)


def test_native_dimension_when_configured(hf, monkeypatch):
    monkeypatch.setattr(emb, "EMBEDDING_DIM", 768)
    monkeypatch.setattr(emb, "HF_EMBEDDING_PAD", False)
    assert len(emb.embed("native")) == 768


def test_size_mismatch_without_padding_raises(hf, monkeypatch):
    monkeypatch.setattr(emb, "HF_EMBEDDING_PAD", False)
    with pytest.raises(ValueError, match="embedding_dim_768.sql"):
        emb.embed("mismatch")


def test_model_wider_than_schema_raises(hf):
    hf.dim = 2048
    with pytest.raises(ValueError, match="EMBEDDING_DIM=1536"):
        emb.embed("too wide")


def test_results_are_cached(hf):
    emb.embed("cached")
    emb.embed("cached")
    assert len(hf.instances[0].calls) == 1


def test_missing_sentence_transformers_gives_an_actionable_error(hf, monkeypatch):
    monkeypatch.setitem(sys.modules, "sentence_transformers", None)
    with pytest.raises(RuntimeError, match="pip install sentence-transformers"):
        emb.embed("no package")


def test_mock_embeddings_still_win_over_hf(hf, monkeypatch):
    monkeypatch.setattr(emb, "_MOCK", True)
    assert len(emb.embed("mock mode")) == 1536
    assert hf.instances == []


def test_unknown_provider_fails_at_import():
    result = subprocess.run(
        [sys.executable, "-c", "import app.embeddings"],
        env={"EMBEDDINGS_PROVIDER": "bogus", "MOCK_EMBEDDINGS": "true", "PATH": "/usr/bin"},
        capture_output=True, text=True,
    )
    assert result.returncode != 0
    assert "Unsupported EMBEDDINGS_PROVIDER" in result.stderr
