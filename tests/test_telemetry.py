"""GenAI-convention spans from app.llm.call_tool and the retrieval calls.

Uses an in-memory exporter: no network, no collector. Skipped only where the OpenTelemetry
SDK is not installed (CI installs it).
"""

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

pytest.importorskip("opentelemetry.sdk.trace")

from opentelemetry.sdk.trace import TracerProvider  # noqa: E402
from opentelemetry.sdk.trace.export import SimpleSpanProcessor  # noqa: E402
from opentelemetry.sdk.trace.export.in_memory_span_exporter import (  # noqa: E402
    InMemorySpanExporter,
)

from app import llm, telemetry  # noqa: E402
from app.mcp_client import search_pubmed  # noqa: E402

TOOL = {"type": "object", "properties": {"answer": {"type": "string"}}}


@pytest.fixture
def exporter(monkeypatch):
    monkeypatch.delenv("ALETHEIA_MODEL", raising=False)
    exp = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exp))
    telemetry.use_tracer_provider(provider)
    yield exp
    telemetry.reset()


def _response(stop_reason="tool_use", input_tokens=120, output_tokens=45):
    block = SimpleNamespace(type="tool_use", input={"answer": "ok"})
    return SimpleNamespace(
        content=[block],
        stop_reason=stop_reason,
        usage=SimpleNamespace(input_tokens=input_tokens, output_tokens=output_tokens),
        model="claude-sonnet-5-5",
    )


def _client(*responses):
    client = MagicMock()
    client.messages.create.side_effect = list(responses)
    return client


def test_chat_span_uses_genai_attributes(exporter):
    out = llm.call_tool(
        _client(_response()), "claude-sonnet-5-5", tool_name="submit", tool_schema=TOOL, prompt="p"
    )
    assert out == {"answer": "ok"}

    (span,) = exporter.get_finished_spans()
    attrs = span.attributes
    assert span.name == "chat claude-sonnet-5-5"
    assert attrs["gen_ai.operation.name"] == "chat"
    assert attrs["gen_ai.provider.name"] == llm.LLM_PROVIDER
    assert attrs["gen_ai.request.model"] == "claude-sonnet-5-5"
    assert attrs["gen_ai.request.max_tokens"] == llm.DEFAULT_MAX_TOKENS
    assert attrs["gen_ai.usage.input_tokens"] == 120
    assert attrs["gen_ai.usage.output_tokens"] == 45
    assert tuple(attrs["gen_ai.response.finish_reasons"]) == ("tool_use",)


def test_prompt_text_is_not_recorded(exporter):
    llm.call_tool(
        _client(_response()), "claude-sonnet-5-5", tool_name="submit", tool_schema=TOOL,
        prompt="SECRET-CLAIM-TEXT",
    )
    (span,) = exporter.get_finished_spans()
    assert "SECRET-CLAIM-TEXT" not in repr(dict(span.attributes))
    assert not span.events


def test_truncation_retry_is_its_own_span(exporter):
    llm.call_tool(
        _client(_response("max_tokens"), _response("tool_use")),
        "claude-sonnet-5-5", tool_name="submit", tool_schema=TOOL, prompt="p",
    )
    spans = exporter.get_finished_spans()
    assert [tuple(s.attributes["gen_ai.response.finish_reasons"]) for s in spans] == [
        ("max_tokens",), ("tool_use",),
    ]
    assert (
        spans[1].attributes["gen_ai.request.max_tokens"]
        > spans[0].attributes["gen_ai.request.max_tokens"]
    )


def test_provider_error_marks_span(exporter):
    client = MagicMock()
    client.messages.create.side_effect = ConnectionError("boom")
    with pytest.raises(ConnectionError):
        llm.call_tool(client, "claude-sonnet-5-5", tool_name="submit", tool_schema=TOOL, prompt="p")
    (span,) = exporter.get_finished_spans()
    assert span.attributes["error.type"] == "ConnectionError"
    assert not span.status.is_ok


async def test_retrieval_emits_execute_tool_span(exporter, monkeypatch):
    monkeypatch.setenv("MOCK_RETRIEVAL", "true")
    result = await search_pubmed("brca1 pancreatic", agent_id="test")
    (span,) = exporter.get_finished_spans()
    assert span.name == "execute_tool search_pubmed"
    assert span.attributes["gen_ai.operation.name"] == "execute_tool"
    assert span.attributes["gen_ai.tool.name"] == "search_pubmed"
    assert span.attributes["aletheia.retrieval.result_count"] == len(result["papers"])
    assert span.attributes["aletheia.retrieval.mock"] is True


def test_provenance_artifact_carries_the_trace_id(exporter):
    llm.call_tool(
        _client(_response()), "claude-sonnet-5-5", tool_name="submit", tool_schema=TOOL, prompt="p"
    )
    (span,) = exporter.get_finished_spans()
    runtime = llm.provenance_payload({"x": 1}, "claude-sonnet-5-5")["_runtime"]
    assert runtime["trace_id"] == format(span.context.trace_id, "032x")


def test_noop_without_a_provider():
    telemetry.reset()
    out = llm.call_tool(
        _client(_response()), "claude-sonnet-5-5", tool_name="submit", tool_schema=TOOL, prompt="p"
    )
    assert out == {"answer": "ok"}
    assert "trace_id" not in llm.provenance_payload({}, "m")["_runtime"]
