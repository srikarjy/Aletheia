import pytest

from app.dna_degradation import analyze_sequence


def test_char_tokenization_is_reversible_in_preflight():
    result = analyze_sequence("ATGCAT", k=1)
    assert result["normalized_sequence"] == "ATGCAT"
    assert result["stages"][1]["information_status"] == "preserved"
    assert "tokenization" not in result["loss_points"]


def test_stride_and_budget_are_explicit_loss_points():
    result = analyze_sequence("ATGCATGC", k=3, stride=2, max_tokens=2)
    token_stage = result["stages"][1]
    assert token_stage["measurements"]["truncated"] is True
    assert "tokenization" in result["loss_points"]
    assert "sequence exceeds token budget and is truncated" in token_stage["degradation_risks"]


def test_invalid_symbols_are_rejected():
    with pytest.raises(ValueError, match="non-DNA"):
        analyze_sequence("ATGX")


def test_endpoint_returns_claim_boundary(client):
    response = client.post("/genai/dna-degradation/analyze", json={"sequence": "atgc", "k": 1})
    assert response.status_code == 200
    payload = response.json()
    assert payload["normalized_sequence"] == "ATGC"
    assert payload["stages"][-1]["name"] == "language_generation"
    assert "not evidence" in payload["claim_boundary"]
