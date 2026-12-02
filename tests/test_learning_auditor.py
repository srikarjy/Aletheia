import pytest

from app.learning_auditor import audit_learning_response


def test_learning_audit_returns_hint_without_grading():
    result = audit_learning_response(
        question="Why does temperature affect reaction rate?",
        student_attempt="Higher temperature increases molecular motion and effective collisions.",
        course_context="Collision theory explains molecular motion, activation energy, and effective collisions.",
        learning_objective="Explain collision theory and activation energy.",
    )
    assert result["verdict"] == "needs_revision"
    assert result["hint"]
    assert result["signals"]["answer_leakage_measured"] is False
    assert "not a semantic grade" in result["claim_boundary"]


def test_learning_audit_requires_all_core_fields():
    with pytest.raises(ValueError, match="required"):
        audit_learning_response(question="", student_attempt="x", course_context="x", learning_objective="x")
