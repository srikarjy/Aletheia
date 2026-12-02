"""Auditable scGPT -> small-model adaptation primitives.

scGPT and an arbitrary small DNA model are usually not shape-compatible. This
module therefore refuses silent partial loading: it copies only explicitly
compatible tensors and returns a report that makes every skipped tensor visible.
The caller can then fine-tune the adapted model on a fixed downstream task and
compare it with an untouched baseline.

PyTorch is optional for the Aletheia API. Importing this module does not require
scGPT; the installed scGPT checkpoint/model is supplied by an experiment runner.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Any, Iterable


@dataclass(frozen=True)
class WeightTransferReport:
    source_model: str
    target_model: str
    copied: tuple[str, ...]
    skipped_missing: tuple[str, ...]
    skipped_shape: tuple[str, ...]
    before_fingerprint: str
    after_fingerprint: str

    @property
    def changed(self) -> bool:
        return self.before_fingerprint != self.after_fingerprint

    @property
    def copied_count(self) -> int:
        return len(self.copied)

    def as_dict(self) -> dict[str, Any]:
        return {
            "source_model": self.source_model,
            "target_model": self.target_model,
            "copied_count": len(self.copied),
            "copied": list(self.copied),
            "skipped_missing": list(self.skipped_missing),
            "skipped_shape": list(self.skipped_shape),
            "weights_changed": self.changed,
            "before_fingerprint": self.before_fingerprint,
            "after_fingerprint": self.after_fingerprint,
        }


def _torch():
    try:
        import torch
    except ImportError as exc:  # pragma: no cover - depends on deployment extras
        raise RuntimeError("scGPT weight transfer requires the optional torch dependency") from exc
    return torch


def _fingerprint(state: dict[str, Any]) -> str:
    digest = hashlib.sha256()
    for name in sorted(state):
        value = state[name]
        digest.update(name.encode())
        digest.update(str(tuple(value.shape)).encode())
        digest.update(value.detach().cpu().contiguous().numpy().tobytes())
    return digest.hexdigest()[:16]


def copy_compatible_weights(
    source_model: Any,
    target_model: Any,
    *,
    source_model_name: str = "scGPT",
    target_model_name: str = "small-model",
    prefixes: Iterable[str] = (),
) -> WeightTransferReport:
    """Directly copy compatible source tensors into a target model.

    ``prefixes`` optionally restricts the transfer to named modules, such as
    ``("transformer_encoder",)``. No key is renamed implicitly and no shape
    mismatch is coerced, preventing accidental transplantation of unrelated
    scGPT parameters.
    """
    _torch()  # fail early with a useful error when optional deps are absent
    source = source_model.state_dict()
    target = target_model.state_dict()
    before = _fingerprint(target)
    allowed = tuple(prefixes)
    copied: list[str] = []
    missing: list[str] = []
    shape_mismatch: list[str] = []
    for name, value in source.items():
        if allowed and not any(name == prefix or name.startswith(prefix + ".") for prefix in allowed):
            continue
        if name not in target:
            missing.append(name)
            continue
        if tuple(value.shape) != tuple(target[name].shape):
            shape_mismatch.append(name)
            continue
        target[name].copy_(value.detach().to(device=target[name].device, dtype=target[name].dtype))
        copied.append(name)
    target_model.load_state_dict(target, strict=False)
    after = _fingerprint(target_model.state_dict())
    return WeightTransferReport(
        source_model_name,
        target_model_name,
        tuple(copied),
        tuple(missing),
        tuple(shape_mismatch),
        before,
        after,
    )


def compare_classification_predictions(
    labels: Iterable[int], baseline_predictions: Iterable[int], adapted_predictions: Iterable[int]
) -> dict[str, Any]:
    """Compare both models on identical labels without inventing calibration."""
    labels = list(labels)
    baseline = list(baseline_predictions)
    adapted = list(adapted_predictions)
    if not labels or len(labels) != len(baseline) or len(labels) != len(adapted):
        raise ValueError("labels and both prediction arrays must have the same non-zero length")

    def accuracy(predictions: list[int]) -> float:
        return sum(label == prediction for label, prediction in zip(labels, predictions)) / len(labels)

    baseline_accuracy = accuracy(baseline)
    adapted_accuracy = accuracy(adapted)
    return {
        "task": "classification",
        "n": len(labels),
        "baseline_accuracy": round(baseline_accuracy, 6),
        "adapted_accuracy": round(adapted_accuracy, 6),
        "delta": round(adapted_accuracy - baseline_accuracy, 6),
        "improved": adapted_accuracy > baseline_accuracy,
    }
