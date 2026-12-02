import pytest

from app.eval_checks import cited_paper_ids, require_real_evidence


def test_row_ids_are_mapped_to_paper_ids():
    transcript = [{"id": 439, "source_paper_id": "111"}, {"id": 440, "source_paper_id": None}]
    assert cited_paper_ids("see PMID 222 and PMID: 111", [439, 440], transcript) == ["111", "222"]


def test_mock_papers_are_refused():
    with pytest.raises(ValueError, match="mock"):
        require_real_evidence(["38765432", "111"], {"38765432"})


def test_empty_evidence_is_refused():
    with pytest.raises(ValueError, match="no evidence"):
        require_real_evidence([], set())


def test_real_evidence_passes():
    require_real_evidence(["111"], {"38765432"})
