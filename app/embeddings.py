"""Embeddings with caching, behind one interface: embed(text) -> list[float].

Providers (EMBEDDINGS_PROVIDER):
  openai (default)  text-embedding-3-small, 1536-dim. Matches the pgvector schema as
                    shipped (QUESTIONS.md): no local inference infra needed.
  hf                a Hugging Face sentence-transformers model, default
                    NeuML/pubmedbert-base-embeddings (PubMedBERT, 768-dim, runs locally).
                    Needs `pip install sentence-transformers`; not a declared dependency.

Vector dimension. The schema column is VECTOR(1536) (db/init.sql) and EMBEDDING_DIM
(default 1536) must equal it. A smaller HF model is handled one of two explicit ways:
  - default: zero-pad up to EMBEDDING_DIM. Padding with zeros leaves cosine similarity and
    dot products unchanged, so ranking is identical to the native vectors. The cost is
    storage (1536 floats for 768 of signal).
  - native: set EMBEDDING_DIM=768, HF_EMBEDDING_PAD=false and apply
    db/migrations/embedding_dim_768.sql.
A model with more dimensions than EMBEDDING_DIM, or an unpadded size mismatch, raises
instead of letting pgvector reject the insert later.

Vectors from different providers live in different spaces and must never be compared.
After changing provider or model, clear the `embeddings` table and re-embed.

Supports MOCK_EMBEDDINGS=true for demo/deployment without any embedding backend.
"""

import hashlib
import os
import random

from openai import OpenAI

EMBEDDINGS_PROVIDER = os.environ.get("EMBEDDINGS_PROVIDER", "openai").lower()
if EMBEDDINGS_PROVIDER not in {"openai", "hf"}:
    raise ValueError(f"Unsupported EMBEDDINGS_PROVIDER: {EMBEDDINGS_PROVIDER} (use openai or hf)")

# With OPENAI_BASE_URL set, the same path serves any OpenAI-compatible embeddings API.
EMBEDDING_MODEL = os.environ.get("EMBEDDING_MODEL", "text-embedding-3-small")
HF_EMBEDDING_MODEL = os.environ.get("HF_EMBEDDING_MODEL", "NeuML/pubmedbert-base-embeddings")
HF_EMBEDDING_PAD = os.environ.get("HF_EMBEDDING_PAD", "true").lower() != "false"
EMBEDDING_DIM = int(os.environ.get("EMBEDDING_DIM", "1536"))

_MOCK = os.environ.get("MOCK_EMBEDDINGS", "").lower() == "true"

_client: OpenAI | None = None
if not _MOCK and EMBEDDINGS_PROVIDER == "openai":
    _client = OpenAI(api_key=os.environ.get("OPENAI_API_KEY"))

_hf_model = None
_embedding_cache: dict[str, list[float]] = {}


def _cache_key(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:32]


def _mock_embedding(text: str) -> list[float]:
    """Generate deterministic mock embedding based on text hash."""
    random.seed(hashlib.md5(text.encode()).hexdigest(), version=2)
    return [random.uniform(-1, 1) for _ in range(EMBEDDING_DIM)]


def _load_hf_model():
    global _hf_model
    if _hf_model is None:
        try:
            from sentence_transformers import SentenceTransformer
        except ImportError as exc:
            raise RuntimeError(
                "EMBEDDINGS_PROVIDER=hf needs sentence-transformers: "
                "pip install sentence-transformers"
            ) from exc
        _hf_model = SentenceTransformer(HF_EMBEDDING_MODEL)
    return _hf_model


def fit_dimension(vector: list[float]) -> list[float]:
    """Make a native-dimension vector match the schema, or fail loudly."""
    n = len(vector)
    if n == EMBEDDING_DIM:
        return vector
    if n > EMBEDDING_DIM:
        raise ValueError(
            f"The embedding model produces {n}-dim vectors but EMBEDDING_DIM={EMBEDDING_DIM}. "
            f"Raise EMBEDDING_DIM and migrate the schema, or choose a smaller model."
        )
    if not HF_EMBEDDING_PAD:
        raise ValueError(
            f"The embedding model produces {n}-dim vectors but EMBEDDING_DIM={EMBEDDING_DIM} "
            f"and HF_EMBEDDING_PAD=false. Set EMBEDDING_DIM={n} and apply the migration "
            f"(db/migrations/embedding_dim_768.sql for 768), or allow zero-padding."
        )
    return vector + [0.0] * (EMBEDDING_DIM - n)


def _embed_hf(text: str) -> list[float]:
    vector = _load_hf_model().encode(text, normalize_embeddings=True)
    vector = vector.tolist() if hasattr(vector, "tolist") else list(vector)
    return fit_dimension([float(x) for x in vector])


def embed(text: str) -> list[float]:
    key = _cache_key(text)
    if key in _embedding_cache:
        return _embedding_cache[key]

    if _client is not None:
        response = _client.embeddings.create(model=EMBEDDING_MODEL, input=text)
        embedding = fit_dimension(response.data[0].embedding)
    elif not _MOCK and EMBEDDINGS_PROVIDER == "hf":
        embedding = _embed_hf(text)
    else:
        embedding = _mock_embedding(text)

    _embedding_cache[key] = embedding
    return embedding


def clear_embedding_cache() -> int:
    count = len(_embedding_cache)
    _embedding_cache.clear()
    return count


def get_embedding_cache_stats() -> dict:
    return {"size": len(_embedding_cache)}
