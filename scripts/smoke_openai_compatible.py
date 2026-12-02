"""Smoke test: Aletheia's LLM gateway against a self-hosted OpenAI-compatible endpoint.

Checks that LLM_PROVIDER=openai_compatible can drive `app.llm.call_tool` end to end: the
request is sent, the reply parses as JSON, and it matches the tool schema. It is a
connectivity and structured-output check, NOT an accuracy benchmark.

Ollama (default endpoint):
    ollama pull qwen3:4b-instruct-2507-q4_K_M
    poetry run python scripts/smoke_openai_compatible.py --model qwen3:4b-instruct-2507-q4_K_M

vLLM:
    vllm serve Qwen/Qwen3-4B-Instruct-2507 --port 8000
    poetry run python scripts/smoke_openai_compatible.py \
        --base-url http://localhost:8000/v1 --model Qwen/Qwen3-4B-Instruct-2507

Exit code 0 = every trial returned schema-valid output, 1 = at least one did not,
2 = the endpoint was unreachable or misconfigured.
"""

import argparse
import json
import os
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

TOOL_NAME = "submit_stance"
TOOL_SCHEMA = {
    "type": "object",
    "properties": {
        "stance": {"type": "string", "enum": ["supports", "refutes", "neutral"]},
        "confidence": {"type": "number", "minimum": 0, "maximum": 1},
        "rationale": {"type": "string"},
    },
    "required": ["stance", "confidence", "rationale"],
}
PROMPT = (
    "Claim: Vitamin C supplementation prevents the common cold.\n"
    "Evidence: A pooled analysis of 29 randomised trials (n=11,306) found regular vitamin C "
    "did not reduce the incidence of colds in the general population (RR 0.97, 95% CI "
    "0.94 to 1.00).\n"
    "State whether the evidence supports, refutes, or is neutral toward the claim."
)


def validate(output: object) -> list[str]:
    """Minimal check of `output` against TOOL_SCHEMA. Returns a list of problems."""
    if not isinstance(output, dict):
        return [f"expected an object, got {type(output).__name__}"]
    problems = [f"missing field: {k}" for k in TOOL_SCHEMA["required"] if k not in output]
    if "stance" in output and output["stance"] not in TOOL_SCHEMA["properties"]["stance"]["enum"]:
        problems.append(f"stance not in enum: {output['stance']!r}")
    conf = output.get("confidence")
    if "confidence" in output and not (
        isinstance(conf, (int, float)) and not isinstance(conf, bool) and 0 <= conf <= 1
    ):
        problems.append(f"confidence not a number in [0, 1]: {conf!r}")
    if "rationale" in output and not isinstance(output["rationale"], str):
        problems.append("rationale is not a string")
    return problems


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--base-url", default=os.environ.get("LLM_BASE_URL", "http://localhost:11434/v1"))
    parser.add_argument("--model", default=os.environ.get("ALETHEIA_MODEL"))
    parser.add_argument("--api-key", default=os.environ.get("LLM_API_KEY", "local"))
    parser.add_argument("--trials", type=int, default=3)
    parser.add_argument("--max-tokens", type=int, default=512)
    args = parser.parse_args()

    if not args.model:
        print("Pass --model (or set ALETHEIA_MODEL) to a model your endpoint serves.", file=sys.stderr)
        return 2

    # app.llm builds its client from the environment at import time.
    os.environ.update(
        LLM_PROVIDER="openai_compatible",
        LLM_BASE_URL=args.base_url,
        LLM_API_KEY=args.api_key,
        ALETHEIA_MODEL=args.model,
    )
    os.environ.pop("MOCK_LLM", None)
    from app import llm

    print(f"endpoint={args.base_url} model={args.model} trials={args.trials}")
    latencies, failures = [], 0
    for i in range(1, args.trials + 1):
        start = time.perf_counter()
        try:
            out = llm.call_tool(
                llm._client, args.model, args.max_tokens,
                tool_name=TOOL_NAME, tool_schema=TOOL_SCHEMA, prompt=PROMPT,
            )
        except Exception as exc:  # unreachable endpoint, bad model name, invalid JSON, ...
            print(f"trial {i}: ERROR {type(exc).__name__}: {str(exc)[:300]}")
            if "Connection" in type(exc).__name__ or "NotFound" in type(exc).__name__:
                return 2
            failures += 1
            continue
        elapsed = time.perf_counter() - start
        latencies.append(elapsed)
        problems = validate(out)
        failures += bool(problems)
        status = "ok" if not problems else "INVALID: " + "; ".join(problems)
        print(f"trial {i}: {elapsed:.1f}s {status}  -> {json.dumps(out)[:200]}")

    usage = llm.get_cost_summary()
    print(
        f"valid {args.trials - failures}/{args.trials}"
        + (f", median latency {statistics.median(latencies):.1f}s" if latencies else "")
        + f", tokens in/out {usage['input_tokens']}/{usage['output_tokens']}"
        + f", est. cost ${usage['cost_usd']:.4f} (0 for models missing from PRICING_PER_MILLION_TOKENS)"
    )
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
