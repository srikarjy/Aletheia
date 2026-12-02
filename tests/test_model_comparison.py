"""Pure logic of scripts/run_model_comparison.py: spec parsing, percentiles, summaries,
prerequisite checks and the dry run. No network, no API keys, no database."""

import argparse

import pytest

from scripts import run_model_comparison as rmc


def test_bare_name_is_anthropic():
    assert rmc.parse_model_spec("claude-haiku-5-5") == rmc.ModelSpec("anthropic", "claude-haiku-5-5")


def test_openai_compatible_spec_keeps_colons_in_the_model_tag():
    spec = rmc.parse_model_spec("openai_compatible:qwen3:4b-instruct-2507-q4_K_M@http://localhost:11434/v1")
    assert spec == rmc.ModelSpec(
        "openai_compatible", "qwen3:4b-instruct-2507-q4_K_M", "http://localhost:11434/v1"
    )


def test_openai_compatible_requires_a_base_url():
    with pytest.raises(ValueError, match="base_url"):
        rmc.parse_model_spec("openai_compatible:some-model")


def test_percentile_interpolates():
    assert rmc.percentile([1, 2, 3, 4], 50) == 2.5
    assert rmc.percentile([10], 95) == 10
    assert rmc.percentile([1, 2, 3, 4, 5], 95) == pytest.approx(4.8)
    assert rmc.percentile([], 50) is None


def _row(claim_id, correct, cost=0.01, total=2.0, llm=1.0, error=None, in_evidence=True):
    row = {
        "model": "m", "claim_id": claim_id, "correct": correct, "cost_usd": cost,
        "latency_total_s": total, "latency_llm_s": llm, "citations_in_evidence": in_evidence,
        "input_tokens": 100, "output_tokens": 50,
    }
    if error:
        row["error"] = error
    return row


def test_summary_counts_errors_against_accuracy_and_reports_both_accuracies():
    rows = [
        _row("a", True), _row("b", False),
        _row("vitamin_d_covid", False),        # questioned label
        _row("omega3_cardiovascular", True),   # questioned label
        _row("c", False, error="boom"),
    ]
    s = rmc.summarize(rows)
    assert s["claims"] == 5 and s["completed"] == 4 and s["errors"] == 1
    assert s["accuracy"] == 0.4                                   # 2 of 5
    assert s["accuracy_excluding_questioned_labels"] == 0.333     # 1 of 3 (a, b, c)
    assert s["cost_usd_total"] == 0.05 and s["cost_usd_per_claim"] == 0.01
    assert s["tokens_in"] == 500 and s["tokens_out"] == 250
    assert s["latency_llm_s"] == {"p50": 1.0, "p95": 1.0}


def test_summary_of_nothing_is_empty_not_invented():
    s = rmc.summarize([])
    assert s["accuracy"] is None and s["latency_total_s"] == {"p50": None, "p95": None}


def test_anthropic_model_is_skipped_without_a_key(monkeypatch):
    monkeypatch.delenv("MOCK_LLM", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert "ANTHROPIC_API_KEY" in rmc.prerequisite_problem(rmc.ModelSpec("anthropic", "x"))
    monkeypatch.setenv("ANTHROPIC_API_KEY", "set")
    assert rmc.prerequisite_problem(rmc.ModelSpec("anthropic", "x")) is None


def test_unreachable_endpoint_is_skipped(monkeypatch):
    monkeypatch.delenv("MOCK_LLM", raising=False)
    spec = rmc.ModelSpec("openai_compatible", "m", "http://127.0.0.1:1/v1")
    assert "not reachable" in rmc.prerequisite_problem(spec)


def test_mock_retrieval_is_flagged_in_the_report(monkeypatch):
    monkeypatch.setenv("MOCK_RETRIEVAL", "true")
    assert rmc.retrieval_mode() == "mock"
    md = rmc.render_markdown({
        "run_id": "r", "retrieval": "mock", "claim_ids": ["a"], "summary": {}, "skipped": {},
        "caveats": rmc.CAVEATS,
    })
    assert "NOT meaningful" in md


async def test_dry_run_calls_nothing_and_needs_no_database(monkeypatch, capsys):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("DATABASE_URL", raising=False)
    args = argparse.Namespace(
        models="claude-sonnet-5-5", claims="aspirin_primary_prevention", out="/nonexistent",
        per_claim_usd=0.25, max_usd=1.0, dry_run=True,
    )
    assert await rmc.main_async(args) == 0
    out = capsys.readouterr().out
    assert "SKIP anthropic:claude-sonnet-5-5" in out and "dry run" in out


async def test_retrieval_is_shared_across_models(monkeypatch):
    from app.agents import single_call as sc

    calls = []

    async def fake_retrieve(claim):
        calls.append(claim)
        return ([{"pmid": "1", "abstract": "a"}], [], [])

    monkeypatch.setattr(sc, "_retrieve_all", fake_retrieve)
    monkeypatch.setattr(sc, "call_tool", lambda *a, **k: {})
    timings = {"llm": 0.0}
    rmc.install_instrumentation(timings)

    first = await sc._retrieve_all("claim x")
    first[0][0]["annotated"] = True            # callers mutate in place
    second = await sc._retrieve_all("claim x")
    assert calls == ["claim x"]                # fetched once
    assert "annotated" not in second[0][0]     # and the cache was not polluted
    sc.call_tool()
    assert timings["llm"] >= 0.0


def test_mock_llm_blocks_every_model(monkeypatch):
    monkeypatch.setenv("MOCK_LLM", "true")
    assert "MOCK_LLM" in rmc.prerequisite_problem(rmc.ModelSpec("anthropic", "x"))


def test_same_model_on_two_endpoints_has_distinct_labels():
    a = rmc.ModelSpec("openai_compatible", "m", "http://a/v1")
    b = rmc.ModelSpec("openai_compatible", "m", "http://b/v1")
    assert a.label != b.label
