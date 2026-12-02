"""Explain information loss between a DNA sequence and generated language.

This module deliberately does not pretend that a model's hidden vectors have a
biological meaning.  It reports observable representation changes and flags the
places where information can be lost.  A future model adapter can attach real
hidden-state/attention/logit measurements to the same stage names.
"""

from dataclasses import dataclass
from math import log2
from typing import Any

DNA_ALPHABET = frozenset("ACGT")


@dataclass(frozen=True)
class Stage:
    name: str
    representation: str
    information_status: str
    degradation_risks: tuple[str, ...]
    measurements: dict[str, Any]

    def as_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "representation": self.representation,
            "information_status": self.information_status,
            "degradation_risks": list(self.degradation_risks),
            "measurements": self.measurements,
        }


def _entropy(sequence: str) -> float:
    counts = {base: sequence.count(base) for base in DNA_ALPHABET}
    n = len(sequence)
    return round(-sum((c / n) * log2(c / n) for c in counts.values() if c), 4) if n else 0.0


def _kmers(sequence: str, k: int, stride: int) -> list[str]:
    return [sequence[i : i + k] for i in range(0, max(0, len(sequence) - k + 1), stride)]


def analyze_sequence(sequence: str, *, k: int = 3, stride: int = 1, max_tokens: int = 2048) -> dict[str, Any]:
    """Return a deterministic, model-independent degradation preflight.

    The output distinguishes reversible representation changes from likely loss.
    It is not a biological interpretation and does not run an LLM.
    """
    normalized = sequence.upper().replace(" ", "")
    invalid = sorted(set(normalized) - DNA_ALPHABET)
    if invalid:
        raise ValueError(f"sequence contains non-DNA symbols: {', '.join(invalid)}")
    if not 1 <= k <= 64:
        raise ValueError("k must be between 1 and 64")
    if not 1 <= stride <= k:
        raise ValueError("stride must be between 1 and k")
    if not normalized:
        raise ValueError("sequence cannot be empty")

    tokens = _kmers(normalized, k, stride)
    truncated = len(tokens) > max_tokens
    visible_tokens = tokens[:max_tokens]
    coverage = min(len(normalized), max_tokens * stride + max(0, k - stride))
    stages = [
        Stage(
            "raw_sequence", "ATGC symbols", "preserved",
            ("ambiguous bases are rejected in this MVP",),
            {"length": len(normalized), "alphabet": sorted(set(normalized)), "base_entropy_bits": _entropy(normalized)},
        ),
        Stage(
            "tokenization", f"{k}-mer tokens, stride={stride}",
            "partially_preserved" if stride > 1 or truncated else "preserved",
            tuple(filter(None, (
                "stride > 1 skips overlapping context" if stride > 1 else "",
                "sequence exceeds token budget and is truncated" if truncated else "",
                "k-mers bind local context to one token" if k > 1 else "",
            ))),
            {"token_count": len(tokens), "visible_token_count": len(visible_tokens), "coverage_bases": coverage, "truncated": truncated},
        ),
        Stage(
            "embedding", "integer token IDs -> dense vectors", "not directly interpretable",
            ("many-to-one similarity can make distinct k-mers close in vector space", "embedding geometry is model-dependent"),
            {"token_vocabulary_size_lower_bound": len(set(tokens)), "measurable_with_model_hook": True},
        ),
        Stage(
            "transformer_context", "layer hidden states + attention", "potentially lossy",
            ("finite context mixes distant bases", "attention may underweight rare or distal motifs", "layer representations may discard exact identity"),
            {"layer_measurements_available": False, "requires_hooks": True},
        ),
        Stage(
            "language_generation", "hidden state -> NLP token probabilities -> text", "semantic drift risk",
            ("DNA evidence can be paraphrased into unsupported biological language", "decoding choices can omit uncertainty", "text fluency is not biological validation"),
            {"generated_text_measurements_available": False, "requires_output_and_reference": True},
        ),
    ]
    loss_points = [stage.name for stage in stages if stage.information_status in {"partially_preserved", "potentially lossy", "semantic drift risk"}]
    return {
        "sequence_length": len(normalized),
        "normalized_sequence": normalized,
        "configuration": {"k": k, "stride": stride, "max_tokens": max_tokens},
        "stages": [stage.as_dict() for stage in stages],
        "loss_points": loss_points,
        "claim_boundary": "This is a representation audit, not evidence that generated text is biologically correct.",
    }
