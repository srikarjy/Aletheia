"""Models that reject a forced tool_choice (observed live with claude-sonnet-5-5) fall back to auto."""

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from app import llm

SCHEMA = {"type": "object", "properties": {"x": {"type": "integer"}}, "required": ["x"]}


class Rejected(Exception):
    status_code = 400

    def __str__(self):
        return 'tool_choice: type "tool" and "any" are not supported for this model.'


def _reply(blocks):
    return SimpleNamespace(
        content=blocks, stop_reason="tool_use", model="m",
        usage=SimpleNamespace(input_tokens=10, output_tokens=5),
    )


TOOL_USE = SimpleNamespace(type="tool_use", input={"x": 1})


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    monkeypatch.delenv("ALETHEIA_MODEL", raising=False)
    monkeypatch.setattr(llm, "LLM_PROVIDER", "anthropic")
    llm._NO_FORCED_TOOL_CHOICE.clear()
    yield
    llm._NO_FORCED_TOOL_CHOICE.clear()


def _call(client, model="claude-test-model"):
    return llm.call_tool(client, model, 256, tool_name="t", tool_schema=SCHEMA, prompt="p")


def test_forced_tool_choice_is_used_when_the_model_accepts_it():
    client = MagicMock()
    client.messages.create.return_value = _reply([TOOL_USE])
    assert _call(client) == {"x": 1}
    assert client.messages.create.call_args.kwargs["tool_choice"] == {"type": "tool", "name": "t"}


def test_rejected_force_falls_back_to_auto_and_is_remembered():
    client = MagicMock()
    client.messages.create.side_effect = [Rejected(), _reply([TOOL_USE]), _reply([TOOL_USE])]
    assert _call(client) == {"x": 1}
    first, second = client.messages.create.call_args_list
    assert first.kwargs["tool_choice"]["type"] == "tool"
    assert second.kwargs["tool_choice"] == {"type": "auto"}
    assert "calling the t tool" in second.kwargs["messages"][0]["content"]
    assert _call(client) == {"x": 1}                       # second call skips the doomed request
    assert client.messages.create.call_count == 3


def test_unrelated_errors_are_not_swallowed():
    client = MagicMock()
    client.messages.create.side_effect = RuntimeError("boom")
    with pytest.raises(RuntimeError, match="boom"):
        _call(client)


def test_reply_without_a_tool_call_is_a_clear_error():
    client = MagicMock()
    client.messages.create.return_value = _reply([SimpleNamespace(type="text", text="hi")])
    with pytest.raises(RuntimeError, match="without calling the t tool"):
        _call(client)
