"""The OpenAI-compatible branch of app.llm.call_tool (vLLM, Ollama, DeepSeek, Qwen).

The client is a real openai.OpenAI instance with its network method patched, so the
isinstance routing in call_tool is exercised without any server.
"""

import json
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from openai import OpenAI

from app import llm
from scripts.smoke_openai_compatible import TOOL_SCHEMA, validate

LOCAL_MODEL = "qwen3:4b-instruct-2507-q4_K_M"


def _client_returning(content, finish_reason="stop", prompt_tokens=80, completion_tokens=30):
    client = OpenAI(api_key="local", base_url="http://localhost:1/v1")
    client.chat.completions.create = MagicMock(
        return_value=SimpleNamespace(
            choices=[SimpleNamespace(
                message=SimpleNamespace(content=content), finish_reason=finish_reason,
            )],
            usage=SimpleNamespace(prompt_tokens=prompt_tokens, completion_tokens=completion_tokens),
            model=LOCAL_MODEL,
        )
    )
    return client


def _call(client):
    return llm.call_tool(
        client, LOCAL_MODEL, 256, tool_name="submit_stance", tool_schema=TOOL_SCHEMA, prompt="p"
    )


@pytest.fixture(autouse=True)
def _no_model_override(monkeypatch):
    monkeypatch.delenv("ALETHEIA_MODEL", raising=False)


def test_returns_the_parsed_json_object():
    reply = {"stance": "refutes", "confidence": 0.8, "rationale": "RR near 1"}
    assert _call(_client_returning(json.dumps(reply))) == reply


def test_request_asks_for_json_and_embeds_the_schema():
    client = _client_returning("{}")
    _call(client)
    kwargs = client.chat.completions.create.call_args.kwargs
    assert kwargs["model"] == LOCAL_MODEL
    assert kwargs["response_format"] == {"type": "json_object"}
    assert kwargs["max_tokens"] == 256
    prompt = kwargs["messages"][0]["content"]
    assert "submit_stance" in prompt and '"required":["stance","confidence","rationale"]' in prompt


def test_invalid_json_raises_a_clear_error():
    with pytest.raises(RuntimeError, match="invalid JSON for submit_stance"):
        _call(_client_returning('{"stance": "refutes", "confid'))  # truncated mid-object


def test_unpriced_local_model_costs_zero_but_tokens_are_counted():
    llm.reset_cost_tracker()
    _call(_client_returning("{}", prompt_tokens=80, completion_tokens=30))
    summary = llm.get_cost_summary()
    assert summary["input_tokens"] == 80 and summary["output_tokens"] == 30
    assert summary["cost_usd"] == 0.0
    llm.reset_cost_tracker()


def test_smoke_validator_accepts_and_rejects():
    assert validate({"stance": "supports", "confidence": 0.5, "rationale": "x"}) == []
    assert validate({"stance": "maybe", "confidence": 2, "rationale": "x"})
    assert validate({"stance": "supports"})
    assert validate("not an object")
