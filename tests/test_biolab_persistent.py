import asyncio
from contextlib import asynccontextmanager

import pytest

from app import mcp_client


@pytest.fixture
def starts(monkeypatch):
    """Count Biolab process starts, with the transport faked out."""
    count = []

    @asynccontextmanager
    async def fake_process():
        count.append(1)
        await asyncio.sleep(0.01)
        yield f"session-{len(count)}"

    monkeypatch.setattr(mcp_client, "_biolab_process", fake_process)
    monkeypatch.setattr(mcp_client, "_shared", None)
    return count


async def use(fail: Exception | None = None):
    async with mcp_client.biolab_session() as session:
        if fail:
            raise fail
        return session


@pytest.mark.asyncio
async def test_off_by_default_starts_one_process_per_use(starts, monkeypatch):
    monkeypatch.delenv("BIOLAB_PERSISTENT", raising=False)
    await use()
    await use()
    assert len(starts) == 2


@pytest.mark.asyncio
async def test_persistent_shares_one_process_even_when_calls_overlap(starts, monkeypatch):
    monkeypatch.setenv("BIOLAB_PERSISTENT", "true")
    assert await asyncio.gather(use(), use(), use()) == ["session-1"] * 3
    assert len(starts) == 1


@pytest.mark.asyncio
async def test_restarts_after_a_broken_connection_but_not_after_a_tool_error(starts, monkeypatch):
    monkeypatch.setenv("BIOLAB_PERSISTENT", "true")
    with pytest.raises(RuntimeError):
        await use(RuntimeError("tool said no"))
    assert await use() == "session-1"
    with pytest.raises(ConnectionError):
        await use(ConnectionError("pipe closed"))
    assert await use() == "session-2"


@pytest.mark.asyncio
async def test_start_failure_is_raised_and_retried(monkeypatch):
    attempts = []

    @asynccontextmanager
    async def broken():
        attempts.append(1)
        raise OSError("no such interpreter")
        yield

    monkeypatch.setenv("BIOLAB_PERSISTENT", "true")
    monkeypatch.setattr(mcp_client, "_biolab_process", broken)
    monkeypatch.setattr(mcp_client, "_shared", None)
    for _ in range(2):
        with pytest.raises(OSError):
            await use()
    assert len(attempts) == 2
