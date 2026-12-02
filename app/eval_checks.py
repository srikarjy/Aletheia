"""Input checks for the eval harness, so both arms are judged on the same footing."""

import re


def cited_paper_ids(conclusion: str, driving_row_ids: list[int], transcript: list[dict]) -> list[str]:
    """Paper ids a debate actually cites. The synthesizer returns provenance row ids,
    which a citation judge cannot match to evidence, so map them back to papers."""
    by_row = {t["id"]: t.get("source_paper_id") for t in transcript}
    ids = [by_row[i] for i in driving_row_ids if by_row.get(i)]
    ids += re.findall(r"PMID:?\s*(\d+)", conclusion)
    return list(dict.fromkeys(ids))


def require_real_evidence(paper_ids: list[str], mock_ids: set[str]) -> None:
    """Refuse to score a run with no evidence or with mock fixture papers."""
    if not paper_ids:
        raise ValueError("run has no evidence; it cannot be scored")
    mock = sorted(set(paper_ids) & mock_ids)
    if mock:
        raise ValueError(f"run contains mock fixture papers: {mock}")
