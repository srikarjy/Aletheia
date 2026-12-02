"""Record an answer's evidence in Biolab: one claim, linked to every retrieval behind it.

Off unless BIOLAB_LEDGER=true. The records live in the local Biolab database
(BIOLAB_DB_PATH), the same one the retrievals were written to. A failure here never
fails the answer; it is returned as a warning for the audit trail.
"""

import asyncio
import logging
import os

from app.mcp_client import biolab_session, call_session_tool

logger = logging.getLogger(__name__)

TIMEOUT_SECONDS = 30.0


def _cause(exc: BaseException) -> str:
    # The stdio client wraps errors in an ExceptionGroup, whose own message says nothing.
    while isinstance(exc, BaseExceptionGroup):
        exc = exc.exceptions[0]
    return f"{type(exc).__name__}: {exc}"


async def _record(
    claim: str, debate_id: str, sources: list[tuple[str, str]], cited: set[str], progress: dict
) -> None:
    """Fills `progress` as records are created, so a failure part-way can say what exists."""
    async with biolab_session() as session:
        # One project per run, so one user's claims are never grouped with another's.
        project = await call_session_tool(session, "create_project", {"name": f"aletheia-{debate_id}"})
        progress["project_id"] = project["project_id"]
        record = await call_session_tool(
            session, "create_claim", {"project_id": project["project_id"], "claim": claim}
        )
        progress.update(biolab_claim_id=record["claim_id"], linked=0)
        for source_id, retrieval_id in sources:
            # Aletheia does not judge each paper as supporting or conflicting, so neither do we.
            await call_session_tool(session, "link_claim_evidence", {
                "claim_id": record["claim_id"],
                "retrieval_id": retrieval_id,
                "stance": "context",
                "note": "cited by Aletheia" if source_id in cited else "retrieved, not cited",
            })
            progress["linked"] += 1


async def record_evidence(claim: str, debate_id: str, result: dict) -> dict | None:
    """Returns the ledger entry, a warning, or None when there is nothing to record."""
    if os.environ.get("BIOLAB_LEDGER", "").lower() != "true":
        return None
    if os.environ.get("MOCK_RETRIEVAL", "").lower() == "true":
        return None  # demo retrievals do not exist in Biolab
    sources = [(str(p["pmid"]), p["retrieval_id"]) for p in result.get("papers", []) if p.get("retrieval_id")]
    sources += [(t["nct_id"], t["retrieval_id"]) for t in result.get("trials", []) if t.get("retrieval_id")]
    if not sources:
        return None
    progress: dict = {}
    try:
        await asyncio.wait_for(
            _record(claim, debate_id, sources, set(result.get("cited_ids", [])), progress), TIMEOUT_SECONDS
        )
    except Exception as exc:
        logger.warning("biolab ledger write failed: %s", _cause(exc), exc_info=True)
        return {"warning": f"biolab ledger write failed: {_cause(exc)}", "partial": progress}
    return {"biolab_claim_id": progress["biolab_claim_id"], "linked": progress["linked"]}
