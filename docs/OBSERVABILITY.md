# Observability

Model calls and retrieval calls emit OpenTelemetry spans that follow the
[GenAI semantic conventions](https://opentelemetry.io/docs/specs/semconv/gen-ai/).
Tracing is off by default and costs nothing when off.

Code: `app/telemetry.py`. Instrumented: `app.llm.call_tool` and the four retrieval functions
in `app/mcp_client.py`. Test: `tests/test_telemetry.py` (in-memory exporter).

## Turning it on

Tracing needs `opentelemetry-api` plus an exporter. These are optional and not in
`pyproject.toml`; install them where you want traces:

```bash
pip install opentelemetry-api opentelemetry-sdk opentelemetry-exporter-otlp-proto-http

# send to an OTLP/HTTP collector (Jaeger, Tempo, Honeycomb, Langfuse, ...)
export OTEL_EXPORTER_OTLP_ENDPOINT=http://localhost:4318
export OTEL_SERVICE_NAME=aletheia          # optional, default "aletheia"

# or just print spans to stdout
export ALETHEIA_TRACE_CONSOLE=true
```

If the host process already installs its own tracer provider, Aletheia uses that and
ignores the variables above. With no API package, or no exporter, every call is a no-op.

## What is emitted

| Span | Created by | Attributes |
|---|---|---|
| `chat {model}` | each model request in `call_tool`. A truncation retry is its own span. | `gen_ai.operation.name=chat`, `gen_ai.provider.name`, `gen_ai.request.model`, `gen_ai.request.max_tokens`, `gen_ai.usage.input_tokens`, `gen_ai.usage.output_tokens`, `gen_ai.response.finish_reasons`, `gen_ai.response.model`, `aletheia.tool_name` |
| `execute_tool {name}` | `search_pubmed`, `search_europepmc`, `search_clinicaltrials`, `check_retractions` | `gen_ai.operation.name=execute_tool`, `gen_ai.tool.name`, `gen_ai.tool.type=datastore`, `aletheia.retrieval.result_count`, `aletheia.retrieval.mock` |

Errors set `error.type` and the span's error status.

`finish_reasons` carries the provider's own value: `tool_use` or `max_tokens` on the
Anthropic path, `stop` or `length` on the OpenAI-compatible path. `max_tokens` on a span
followed by a second `chat` span with a larger `gen_ai.request.max_tokens` is the
truncation retry described in `app/llm.py`.

Prompt and completion text are not recorded. Claims and retrieved abstracts can be
sensitive, and the conventions make content capture opt-in.

## Linking provenance to a trace

`provenance_payload()` adds `_runtime.trace_id` (32-char hex) to every persisted agent
artifact when tracing is on. It is stored in `provenance.detail`, so a provenance row maps
straight to its trace:

```sql
SELECT id, agent, action, detail->'_runtime'->>'trace_id' AS trace_id
FROM provenance WHERE debate_id = '<uuid>';
```

The id is the trace of the most recent model call in the same context, which is the call
that produced the artifact. Without a parent span, each model call starts its own trace.
To group a whole run into one trace, open a span around it in the caller; every span below
it then shares the trace id.

## Limits

- No metrics, only traces. Cost is tracked by `app.llm.get_cost_summary()` and
  `app/budget.py`, not exported.
- The Biolab MCP subprocess is not instrumented; the `execute_tool` span covers the whole
  call from Aletheia's side.
- No trace screenshot is included because none has been produced from a real run against
  a collector.
