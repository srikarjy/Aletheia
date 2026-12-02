"""Small, dependency-light metrics for the scGPT adaptation benchmark."""

from __future__ import annotations

from math import sqrt
from typing import Any, Iterable, Sequence


def grouped_holdout_split(
    records: Iterable[dict[str, Any]],
    *,
    group_key: str,
    held_out_groups: set[str],
) -> dict[str, list[dict[str, Any]]]:
    """Split records by donor/perturbation group without row leakage."""
    if not held_out_groups:
        raise ValueError("held_out_groups cannot be empty")
    train: list[dict[str, Any]] = []
    test: list[dict[str, Any]] = []
    for record in records:
        if group_key not in record:
            raise ValueError(f"record is missing split key: {group_key}")
        (test if str(record[group_key]) in held_out_groups else train).append(record)
    if not train or not test:
        raise ValueError("grouped split must contain both train and test records")
    return {"train": train, "test": test}


def _pearson(actual: Sequence[float], predicted: Sequence[float]) -> float:
    if len(actual) != len(predicted) or not actual:
        raise ValueError("actual and predicted must have the same non-zero length")
    actual_mean = sum(actual) / len(actual)
    predicted_mean = sum(predicted) / len(predicted)
    numerator = sum((a - actual_mean) * (p - predicted_mean) for a, p in zip(actual, predicted))
    actual_norm = sqrt(sum((a - actual_mean) ** 2 for a in actual))
    predicted_norm = sqrt(sum((p - predicted_mean) ** 2 for p in predicted))
    if actual_norm == 0 or predicted_norm == 0:
        return 0.0
    return numerator / (actual_norm * predicted_norm)


def perturbation_metrics(actual: Sequence[float], predicted: Sequence[float], *, top_k: int = 20) -> dict[str, float]:
    """Compute transparent regression metrics for one perturbation output vector."""
    if len(actual) != len(predicted) or not actual:
        raise ValueError("actual and predicted must have the same non-zero length")
    squared_error = sum((a - p) ** 2 for a, p in zip(actual, predicted)) / len(actual)
    k = min(max(top_k, 1), len(actual))
    actual_top = {i for i, _ in sorted(enumerate(actual), key=lambda item: item[1], reverse=True)[:k]}
    predicted_top = {i for i, _ in sorted(enumerate(predicted), key=lambda item: item[1], reverse=True)[:k]}
    return {
        "pearson": round(_pearson(actual, predicted), 6),
        "rmse": round(sqrt(squared_error), 6),
        "top_k_recall": round(len(actual_top & predicted_top) / k, 6),
    }


def compare_perturbation_models(
    actual_by_example: dict[str, Sequence[float]],
    baseline_by_example: dict[str, Sequence[float]],
    adapted_by_example: dict[str, Sequence[float]],
    *,
    top_k: int = 20,
) -> dict[str, Any]:
    """Score both models on exactly the same examples and return deltas."""
    ids = set(actual_by_example)
    if ids != set(baseline_by_example) or ids != set(adapted_by_example):
        raise ValueError("actual, baseline, and adapted example IDs must match exactly")
    if not ids:
        raise ValueError("benchmark requires at least one example")

    baseline = [perturbation_metrics(actual_by_example[i], baseline_by_example[i], top_k=top_k) for i in sorted(ids)]
    adapted = [perturbation_metrics(actual_by_example[i], adapted_by_example[i], top_k=top_k) for i in sorted(ids)]

    def mean(metric: str, rows: list[dict[str, float]]) -> float:
        return round(sum(row[metric] for row in rows) / len(rows), 6)

    metrics = {}
    for metric in ("pearson", "rmse", "top_k_recall"):
        base = mean(metric, baseline)
        new = mean(metric, adapted)
        metrics[metric] = {"baseline": base, "adapted": new, "delta": round(new - base, 6)}
    return {"task": "perturbation_prediction", "n_examples": len(ids), "metrics": metrics}
