import json
from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from app import ledger

RESULT = {
    "papers": [{"pmid": "111", "retrieval_id": "r1"}, {"pmid": "222", "retrieval_id": "r2"}],
    "trials": [{"nct_id": "NCT1", "retrieval_id": "r3"}],
    "cited_ids": ["111"],
}


class FakeSession:
    def __init__(self, fail=None):
        self.calls, self.fail = [], fail

    async def call_tool(self, name, args):
        self.calls.append((name, args))
        if name == self.fail:
            return SimpleNamespace(isError=True, content=[SimpleNamespace(text="boom")])
        body = {"create_project": {"project_id": "p1"}, "create_claim": {"claim_id": "c1"}}.get(name, {})
        return SimpleNamespace(isError=False, content=[SimpleNamespace(text=json.dumps(body))])


def fake(session):
    @asynccontextmanager
    async def open_session():
        yield session

    return patch("app.ledger.biolab_session", open_session)


@pytest.fixture
def enabled(monkeypatch):
    monkeypatch.setenv("BIOLAB_LEDGER", "true")
    monkeypatch.setenv("MOCK_RETRIEVAL", "false")


@pytest.mark.asyncio
async def test_links_every_source_and_marks_only_cited_or_retrieved(enabled):
    session = FakeSession()
    with fake(session):
        entry = await ledger.record_evidence("a claim", "d1", RESULT)

    assert entry == {"biolab_claim_id": "c1", "linked": 3}
    links = [a for n, a in session.calls if n == "link_claim_evidence"]
    assert [(a["retrieval_id"], a["stance"], a["note"]) for a in links] == [
        ("r1", "context", "cited by Aletheia"),
        ("r2", "context", "retrieved, not cited"),
        ("r3", "context", "retrieved, not cited"),
    ]


@pytest.mark.asyncio
async def test_failure_is_reported_not_raised(enabled):
    with fake(FakeSession(fail="create_claim")):
        entry = await ledger.record_evidence("a claim", "d1", RESULT)
    assert "boom" in entry["warning"]


@pytest.mark.asyncio
@pytest.mark.parametrize("flag,mock", [("false", "false"), ("true", "true")])
async def test_off_by_default_and_in_demo_retrieval(monkeypatch, flag, mock):
    monkeypatch.setenv("BIOLAB_LEDGER", flag)
    monkeypatch.setenv("MOCK_RETRIEVAL", mock)
    assert await ledger.record_evidence("a claim", "d1", RESULT) is None


@pytest.mark.asyncio
async def test_nothing_recorded_without_evidence(enabled):
    assert await ledger.record_evidence("a claim", "d1", {"papers": [], "trials": [], "cited_ids": []}) is None


def fake_wrapping(session):
    """Like the real stdio client: errors leave the session wrapped in an ExceptionGroup."""
    @asynccontextmanager
    async def open_session():
        try:
            yield session
        except Exception as exc:
            raise ExceptionGroup("unhandled errors in a TaskGroup", [exc]) from None

    return patch("app.ledger.biolab_session", open_session)


@pytest.mark.asyncio
async def test_warning_names_the_real_cause_and_the_partial_record(enabled):
    with fake_wrapping(FakeSession(fail="link_claim_evidence")):
        entry = await ledger.record_evidence("a claim", "d1", RESULT)
    assert "boom" in entry["warning"]
    assert entry["partial"] == {"project_id": "p1", "biolab_claim_id": "c1", "linked": 0}
    assert "biolab_claim_id" not in entry


@pytest.mark.asyncio
async def test_timeout_is_named(enabled, monkeypatch):
    import asyncio

    class Slow(FakeSession):
        async def call_tool(self, name, args):
            await asyncio.sleep(1)

    monkeypatch.setattr(ledger, "TIMEOUT_SECONDS", 0.01)
    with fake(Slow()):
        entry = await ledger.record_evidence("a claim", "d1", RESULT)
    assert "TimeoutError" in entry["warning"]
