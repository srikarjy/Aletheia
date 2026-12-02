import pytest

torch = pytest.importorskip("torch")
nn = torch.nn

from app.scgpt_comparison import compare_classification_predictions, copy_compatible_weights  # noqa: E402


class Source(nn.Module):
    def __init__(self):
        super().__init__()
        self.encoder = nn.Linear(2, 2)


class Target(nn.Module):
    def __init__(self):
        super().__init__()
        self.encoder = nn.Linear(2, 2)
        self.head = nn.Linear(2, 2)


def test_compatible_weights_change_small_model_and_are_fingerprinted():
    torch.manual_seed(1)
    source = Source()
    target = Target()
    before = target.encoder.weight.detach().clone()
    report = copy_compatible_weights(source, target)
    assert report.changed is True
    assert report.copied_count == 2
    assert not torch.equal(before, target.encoder.weight)


def test_comparison_requires_same_examples():
    result = compare_classification_predictions([0, 1, 1], [0, 0, 1], [0, 1, 1])
    assert result["baseline_accuracy"] == pytest.approx(2 / 3, abs=1e-6)
    assert result["adapted_accuracy"] == 1.0
    assert result["improved"] is True
