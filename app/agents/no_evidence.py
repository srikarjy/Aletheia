"""The answer when retrieval finds nothing: decided in code, never by the model."""

NO_EVIDENCE_CONCLUSION = (
    "Not enough evidence: no sources were retrieved for this claim, so it has not been assessed."
)
NO_EVIDENCE_RATIONALE = "No anchor applied: there is no retrieved evidence to score."
