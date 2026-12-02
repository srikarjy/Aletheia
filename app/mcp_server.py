"""Aletheia MCP server.

This surface exposes typed, read-only scientific reasoning primitives. It reuses
the same implementation as the HTTP API, so MCP results cannot silently drift
from the browser/API behavior.
"""

from typing import Any

from mcp.server.fastmcp import FastMCP
from pydantic import BaseModel, Field, ConfigDict

from app.biological_benchmark import compare_perturbation_models
from app.dna_degradation import analyze_sequence
from app.learning_auditor import audit_learning_response


class DNAAnalysisInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    sequence: str = Field(..., min_length=1, max_length=100_000, description="DNA sequence containing A, C, G, and T")
    k: int = Field(3, ge=1, le=64, description="K-mer size")
    stride: int = Field(1, ge=1, le=64, description="K-mer stride; values greater than one skip context")
    max_tokens: int = Field(2048, ge=1, le=100_000, description="Maximum visible tokens")


class PerturbationComparisonInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    actual_by_example: dict[str, list[float]] = Field(..., description="Ground-truth expression delta vectors")
    baseline_by_example: dict[str, list[float]] = Field(..., description="Predictions from the untouched small model")
    adapted_by_example: dict[str, list[float]] = Field(..., description="Predictions from the scGPT-adapted model")
    top_k: int = Field(20, ge=1, le=10_000)


class LearningAuditInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    question: str = Field(..., min_length=1, max_length=10_000)
    student_attempt: str = Field(..., min_length=1, max_length=20_000)
    course_context: str = Field(..., min_length=1, max_length=100_000)
    learning_objective: str = Field(..., min_length=1, max_length=5_000)
    reference_answer: str | None = Field(None, max_length=20_000)


def _success(result: dict[str, Any], summary: str, next_actions: list[str]) -> dict[str, Any]:
    return {
        "status": "success",
        "summary": summary,
        "next_actions": next_actions,
        "artifacts": [],
        "result": result,
    }


mcp = FastMCP(
    "aletheia_mcp",
    instructions=(
        "Aletheia exposes evidence-conscious scientific AI tools. Results are "
        "computational audits, not biological validation. Preserve status, summary, "
        "next_actions, and claim boundaries when presenting results."
    ),
)


@mcp.tool(
    name="aletheia_analyze_dna_degradation",
    annotations={"title": "Analyze DNA representation degradation", "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
)
async def aletheia_analyze_dna_degradation(params: DNAAnalysisInput) -> dict[str, Any]:
    """Audit possible information loss from ATGC input through transformer stages."""
    try:
        result = analyze_sequence(params.sequence, k=params.k, stride=params.stride, max_tokens=params.max_tokens)
    except ValueError as exc:
        return {"status": "error", "summary": str(exc), "next_actions": ["Correct the DNA sequence or configuration and retry."], "artifacts": []}
    return _success(result, "DNA representation audit completed.", ["Attach model hooks to measure hidden-state and attention degradation."])


@mcp.tool(
    name="aletheia_compare_perturbation_models",
    annotations={"title": "Compare baseline and adapted perturbation models", "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
)
async def aletheia_compare_perturbation_models(params: PerturbationComparisonInput) -> dict[str, Any]:
    """Compare untouched and scGPT-adapted predictions on identical examples."""
    try:
        result = compare_perturbation_models(
            params.actual_by_example,
            params.baseline_by_example,
            params.adapted_by_example,
            top_k=params.top_k,
        )
    except ValueError as exc:
        return {"status": "error", "summary": str(exc), "next_actions": ["Ensure all three model outputs use the same non-empty example IDs."], "artifacts": []}
    return _success(result, "Baseline and adapted perturbation predictions compared.", ["Check donor-held-out and perturbation-held-out results before claiming biological improvement."])


@mcp.tool(
    name="aletheia_audit_learning_response",
    annotations={"title": "Audit a learning-coach response", "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
)
async def aletheia_audit_learning_response(params: LearningAuditInput) -> dict[str, Any]:
    """Check grounding, learning-objective alignment, and answer-leakage signals."""
    try:
        result = audit_learning_response(**params.model_dump())
    except ValueError as exc:
        return {"status": "error", "summary": str(exc), "next_actions": ["Provide all required learning fields and retry."], "artifacts": []}
    return _success(result, "Learning response audit completed without assigning an automatic grade.", [result["next_action"]])


def run_stdio() -> None:
    """Run the local MCP transport; logs must stay off stdout."""
    mcp.run("stdio")


if __name__ == "__main__":
    run_stdio()
