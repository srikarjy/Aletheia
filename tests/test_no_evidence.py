from unittest.mock import MagicMock, patch
from uuid import uuid4

import pytest

from app.agents.single_call import single_call
from app.agents.synthesizer import synthesizer


def _conn(rows=()):
    conn = MagicMock()
    conn.cursor.return_value.__enter__.return_value.fetchall.return_value = list(rows)
    conn.cursor.return_value.__enter__.return_value.fetchone.return_value = (1,)
    return conn


@pytest.mark.asyncio
async def test_single_call_gives_no_verdict_without_evidence():
    async def nothing(claim):
        return [], [], []

    with patch("app.agents.single_call._retrieve_all", nothing), \
         patch("app.agents.single_call.call_tool") as model:
        result = await single_call(_conn(), "a claim", uuid4())

    model.assert_not_called()
    assert (result["verdict"], result["confidence"]) == ("unresolved", 0.0)
    assert result["driving_provenance_ids"] == []


@pytest.mark.asyncio
async def test_synthesizer_gives_no_verdict_without_evidence():
    rows = [(1, "advocate", "appraise", None, {"case": "from memory"})]
    with patch("app.agents.synthesizer.call_tool") as model:
        result = await synthesizer(_conn(rows), uuid4(), "a claim")

    model.assert_not_called()
    assert (result["verdict"], result["confidence"]) == ("unresolved", 0.0)
