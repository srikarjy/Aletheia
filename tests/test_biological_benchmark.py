import pytest

from app.biological_benchmark import compare_perturbation_models, grouped_holdout_split, perturbation_metrics


def test_grouped_split_prevents_group_leakage():
    records = [{"id": "a", "donor": "d1"}, {"id": "b", "donor": "d2"}, {"id": "c", "donor": "d1"}]
    split = grouped_holdout_split(records, group_key="donor", held_out_groups={"d2"})
    assert {row["donor"] for row in split["train"]} == {"d1"}
    assert {row["donor"] for row in split["test"]} == {"d2"}


def test_perturbation_metrics_are_explicit():
    result = perturbation_metrics([1.0, 0.5, 0.0], [1.0, 0.4, 0.1], top_k=2)
    assert result["pearson"] > 0.9
    assert result["rmse"] > 0
    assert result["top_k_recall"] == 1.0


def test_model_comparison_requires_identical_examples():
    with pytest.raises(ValueError, match="IDs must match"):
        compare_perturbation_models({"a": [1]}, {"b": [1]}, {"a": [1]})
