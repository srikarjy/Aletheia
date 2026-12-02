"""OpenTelemetry tracing using the GenAI semantic conventions.

A no-op unless both are true: the `opentelemetry-api` package is installed, and a
tracer provider with an exporter is active. Either the host process installs one, or this
module builds one from the environment on first use:

    OTEL_EXPORTER_OTLP_ENDPOINT=http://localhost:4318   # OTLP/HTTP (needs
                                                        # opentelemetry-exporter-otlp-proto-http)
    ALETHEIA_TRACE_CONSOLE=true                         # print spans to stdout

Spans follow https://opentelemetry.io/docs/specs/semconv/gen-ai/ :
  - `chat {model}`           one per model request (a truncation retry is its own span)
  - `execute_tool {name}`    one per retrieval/tool call (PubMed, Europe PMC, ...)

Prompt and completion text are deliberately NOT recorded: claims and retrieved abstracts
can be sensitive, and the semantic conventions make content capture opt-in.
"""

import functools
import os
import threading
from contextlib import contextmanager
from contextvars import ContextVar

try:
    from opentelemetry import trace
    from opentelemetry.trace import SpanKind

    _OTEL = True
except ImportError:  # tracing is optional
    _OTEL = False

_lock = threading.Lock()
_initialised = False
_tracer = None
_last_trace_id: ContextVar[str | None] = ContextVar("aletheia_last_trace_id", default=None)


class _NoopSpan:
    def set(self, key: str, value) -> None:
        pass


class _Span:
    def __init__(self, span):
        self._span = span

    def set(self, key: str, value) -> None:
        # Only OTel-legal attribute types; anything else (e.g. a test double) is dropped
        # rather than raising inside the request path.
        if isinstance(value, (str, bool, int, float)):
            self._span.set_attribute(key, value)
        elif isinstance(value, list) and all(isinstance(v, str) for v in value):
            self._span.set_attribute(key, value)


def _exporter_requested() -> bool:
    return bool(
        os.environ.get("OTEL_EXPORTER_OTLP_ENDPOINT")
        or os.environ.get("OTEL_EXPORTER_OTLP_TRACES_ENDPOINT")
        or os.environ.get("ALETHEIA_TRACE_CONSOLE", "").lower() == "true"
    )


def _build_provider():
    """Build a TracerProvider from the environment, or None if not requested/possible."""
    if not _exporter_requested():
        return None
    try:
        from opentelemetry.sdk.resources import Resource
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.export import BatchSpanProcessor, ConsoleSpanExporter
    except ImportError:
        return None
    if os.environ.get("OTEL_EXPORTER_OTLP_ENDPOINT") or os.environ.get(
        "OTEL_EXPORTER_OTLP_TRACES_ENDPOINT"
    ):
        try:
            from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
        except ImportError:
            return None
        exporter = OTLPSpanExporter()
    else:
        exporter = ConsoleSpanExporter()
    provider = TracerProvider(
        resource=Resource.create({"service.name": os.environ.get("OTEL_SERVICE_NAME", "aletheia")})
    )
    provider.add_span_processor(BatchSpanProcessor(exporter))
    return provider


def _get_tracer():
    global _initialised, _tracer
    if not _OTEL:
        return None
    if not _initialised:
        with _lock:
            if not _initialised:
                provider = _build_provider()
                if provider is not None:
                    _tracer = provider.get_tracer("aletheia")
                _initialised = True
    # Without our own provider this is the global tracer: a no-op proxy unless the host
    # application installed an SDK provider.
    return _tracer or trace.get_tracer("aletheia")


def use_tracer_provider(provider) -> None:
    """Route spans to `provider` (tests, or a host that owns its own provider)."""
    global _initialised, _tracer
    with _lock:
        _tracer = provider.get_tracer("aletheia") if provider is not None else None
        _initialised = provider is not None
    _last_trace_id.set(None)


def reset() -> None:
    """Forget any provider and re-read the environment on next use."""
    global _initialised, _tracer
    with _lock:
        _tracer = None
        _initialised = False
    _last_trace_id.set(None)


@contextmanager
def _start(name: str, attributes: dict):
    tracer = _get_tracer()
    if tracer is None:
        yield _NoopSpan()
        return
    attrs = {k: v for k, v in attributes.items() if v is not None}
    with tracer.start_as_current_span(name, kind=SpanKind.CLIENT, attributes=attrs) as span:
        ctx = span.get_span_context()
        if ctx.is_valid:
            _last_trace_id.set(format(ctx.trace_id, "032x"))
        try:
            yield _Span(span)
        except BaseException as exc:
            span.set_attribute("error.type", type(exc).__name__)
            raise


def llm_span(provider: str, model: str, max_tokens: int | None = None, tool_name: str | None = None):
    """One model request: `chat {model}`."""
    return _start(
        f"chat {model}",
        {
            "gen_ai.operation.name": "chat",
            "gen_ai.provider.name": provider,
            "gen_ai.request.model": model,
            "gen_ai.request.max_tokens": max_tokens,
            "aletheia.tool_name": tool_name,
        },
    )


def record_llm_response(
    span, input_tokens: int | None, output_tokens: int | None,
    finish_reason: str | None, response_model: str | None = None,
) -> None:
    span.set("gen_ai.usage.input_tokens", input_tokens)
    span.set("gen_ai.usage.output_tokens", output_tokens)
    span.set("gen_ai.response.model", response_model)
    if finish_reason:
        span.set("gen_ai.response.finish_reasons", [finish_reason])


def tool_span(name: str, tool_type: str = "datastore"):
    """One tool execution: `execute_tool {name}`."""
    return _start(
        f"execute_tool {name}",
        {
            "gen_ai.operation.name": "execute_tool",
            "gen_ai.tool.name": name,
            "gen_ai.tool.type": tool_type,
        },
    )


def traced_tool(name: str, tool_type: str = "datastore"):
    """Decorator: wrap an async retrieval function in an `execute_tool` span."""

    def decorator(fn):
        @functools.wraps(fn)
        async def wrapper(*args, **kwargs):
            with tool_span(name, tool_type) as span:
                mock = os.environ.get("MOCK_RETRIEVAL", "").lower() == "true"
                span.set("aletheia.retrieval.mock", mock)
                result = await fn(*args, **kwargs)
                if isinstance(result, dict):
                    for key in ("papers", "articles", "studies", "statuses"):
                        if isinstance(result.get(key), list):
                            span.set("aletheia.retrieval.result_count", len(result[key]))
                            break
                return result

        return wrapper

    return decorator


def current_trace_id() -> str | None:
    """Hex trace id of the active span, else of the most recent span this context
    opened (provenance is written right after the model call's span has closed).
    None when tracing is off."""
    if not _OTEL:
        return None
    ctx = trace.get_current_span().get_span_context()
    if ctx.is_valid:
        return format(ctx.trace_id, "032x")
    return _last_trace_id.get()
