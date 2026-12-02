"""Deterministic first-pass auditor for AI learning-coach responses.

This is a quality gate, not an automatic grader. It measures lexical grounding,
objective overlap, and answer leakage signals; semantic correctness still needs
an authored rubric, retrieval, or human review.
"""

from __future__ import annotations

import re
from typing import Any

WORD_RE = re.compile(r"[A-Za-z][A-Za-z0-9'-]{2,}")
STOPWORDS = frozenset("the and for with that this from into about what when where how does are was were its their your you student explain give why".split())


def _words(text: str) -> set[str]:
    return {word.lower() for word in WORD_RE.findall(text) if word.lower() not in STOPWORDS}


def _overlap(left: set[str], right: set[str]) -> float:
    return round(len(left & right) / len(left), 6) if left else 0.0


def audit_learning_response(
    *,
    question: str,
    student_attempt: str,
    course_context: str,
    learning_objective: str,
    reference_answer: str | None = None,
) -> dict[str, Any]:
    """Audit a response and recommend the next learning action."""
    fields = {"question": question, "student_attempt": student_attempt, "course_context": course_context, "learning_objective": learning_objective}
    if any(not value.strip() for value in fields.values()):
        raise ValueError("question, student_attempt, course_context, and learning_objective are required")

    attempt_words = _words(student_attempt)
    context_words = _words(course_context)
    objective_words = _words(learning_objective)
    grounding = _overlap(attempt_words, context_words)
    alignment = _overlap(objective_words, attempt_words)
    reference_overlap = None
    leakage = 0.0
    if reference_answer:
        reference_words = _words(reference_answer)
        reference_overlap = _overlap(reference_words, attempt_words)
        leakage = reference_overlap

    if alignment < 0.25:
        verdict = "needs_revision"
        feedback = "Your response does not yet address enough of the learning objective."
        hint = "Restate the key concept from the objective, then connect it to the question."
    elif grounding < 0.25:
        verdict = "needs_evidence"
        feedback = "Your response may be relevant, but it is weakly grounded in the assigned course context."
        hint = "Which term or mechanism from the assigned reading supports your explanation?"
    else:
        verdict = "promising"
        feedback = "Your response addresses the objective and overlaps with the assigned course context."
        hint = "Add one specific mechanism or example from the course material."

    if leakage >= 0.75:
        next_action = "Ask the student to explain the idea in their own words before showing a solution."
    else:
        next_action = "Ask the student to revise using the hint, then reassess."

    return {
        "verdict": verdict,
        "feedback": feedback,
        "hint": hint,
        "next_action": next_action,
        "signals": {
            "content_grounding": grounding,
            "learning_objective_alignment": alignment,
            "answer_leakage": round(leakage, 6),
            "answer_leakage_measured": reference_answer is not None,
            "attempt_word_count": len(attempt_words),
        },
        "claim_boundary": "This is a deterministic learning-response audit, not a semantic grade or evidence of learning gain.",
    }
