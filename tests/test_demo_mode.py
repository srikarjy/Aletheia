from app.llm import _mock_tool_response


def test_demo_resolution_cites_only_retrieved_papers():
    response = _mock_tool_response("resolve_claim", "PMID 38765432: a title")
    assert response["cited_pmids"] == ["38765432"]
    assert response["conclusion"].startswith("[Demo mode")
