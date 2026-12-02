"""Model-selection harness: run the single_call pipeline across several models.

One command, same claims, same retrieved evidence for every model, so the only thing that
varies is the model. For each model it records, per claim: verdict vs `expected_verdict`,
cost, token counts and latency; and per model: accuracy, cost, and p50/p95 latency.

    # models are `name` (Anthropic) or `provider:name[@base_url]`
    poetry run python scripts/run_model_comparison.py \
        --models claude-sonnet-5-5,claude-haiku-5-5,\
openai_compatible:qwen3:4b-instruct-2507-q4_K_M@http://localhost:11434/v1

    poetry run python scripts/run_model_comparison.py --dry-run     # show the plan, call nothing

Needs: DATABASE_URL (a Postgres with db/init.sql applied), live retrieval (BIOLAB_PROJECT_PATH
and BIOLAB_DB_PATH) and, per Anthropic model, ANTHROPIC_API_KEY in the environment. A model
whose prerequisites are missing is recorded as skipped with the reason; nothing is invented.

Caveats, also written into every output file:
  - "accuracy" is verdict agreement with `expected_verdict`. Two of those labels are
    questioned (README, "Label audit"), so accuracy is also reported without them.
  - n=10 claims: p95 latency over 10 values is essentially the slowest claim.
  - Citation quality is not judged by an LLM here (that would confound the model under test
    with the judge). `citations_in_evidence` is the mechanical check only.
"""

import argparse
import asyncio
import copy
import json
import os
import sys
import time
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).parent.parent))

DEFAULT_MODELS = "claude-sonnet-5-5,claude-haiku-5-5"
# Labels questioned in the README "Label audit"; accuracy is also reported without them.
QUESTIONED_LABELS = {"vitamin_d_covid", "omega3_cardiovascular"}
PROVIDERS = {"anthropic", "openai_compatible"}


@dataclass(frozen=True)
class ModelSpec:
    provider: str
    model: str
    base_url: str | None = None

    @property
    def label(self) -> str:
        return f"{self.provider}:{self.model}" + (f"@{self.base_url}" if self.base_url else "")


def parse_model_spec(spec: str) -> ModelSpec:
    """`name` -> Anthropic; `provider:name[@base_url]` otherwise. Model names may contain
    ':' (Ollama tags), so only a known provider prefix is split off."""
    spec = spec.strip()
    provider, rest = "anthropic", spec
    head, sep, tail = spec.partition(":")
    if sep and head in PROVIDERS:
        provider, rest = head, tail
    base_url = None
    if "@" in rest:
        rest, base_url = rest.rsplit("@", 1)
    if not rest:
        raise ValueError(f"empty model name in spec {spec!r}")
    if provider == "openai_compatible" and not base_url:
        raise ValueError(f"{spec!r}: openai_compatible needs @base_url, e.g. @http://localhost:11434/v1")
    return ModelSpec(provider, rest, base_url)


def percentile(values: list[float], q: float) -> float | None:
    """Linear-interpolated percentile, q in [0, 100]. None for an empty list."""
    if not values:
        return None
    ordered = sorted(values)
    pos = (len(ordered) - 1) * q / 100
    lo = int(pos)
    hi = min(lo + 1, len(ordered) - 1)
    return ordered[lo] + (ordered[hi] - ordered[lo]) * (pos - lo)


def _rate(num: int, den: int) -> float | None:
    return round(num / den, 3) if den else None


def summarize(rows: list[dict]) -> dict:
    """Per-model aggregates from per-claim rows. Errored claims count against accuracy
    (they produced no verdict) and are reported separately."""
    done = [r for r in rows if not r.get("error")]
    kept = [r for r in rows if r["claim_id"] not in QUESTIONED_LABELS]
    kept_correct = sum(1 for r in kept if r.get("correct"))
    total_lat = [r["latency_total_s"] for r in done]
    llm_lat = [r["latency_llm_s"] for r in done]
    cost = sum(r.get("cost_usd", 0.0) for r in rows)

    def r3(x):
        return None if x is None else round(x, 3)

    return {
        "claims": len(rows),
        "completed": len(done),
        "errors": len(rows) - len(done),
        "accuracy": _rate(sum(1 for r in rows if r.get("correct")), len(rows)),
        "accuracy_excluding_questioned_labels": _rate(kept_correct, len(kept)),
        "citations_in_evidence": _rate(
            sum(1 for r in done if r["citations_in_evidence"]), len(done)
        ),
        "cost_usd_total": round(cost, 4),
        "cost_usd_per_claim": round(cost / len(rows), 4) if rows else None,
        "latency_total_s": {"p50": r3(percentile(total_lat, 50)), "p95": r3(percentile(total_lat, 95))},
        "latency_llm_s": {"p50": r3(percentile(llm_lat, 50)), "p95": r3(percentile(llm_lat, 95))},
        "tokens_in": sum(r.get("input_tokens", 0) for r in rows),
        "tokens_out": sum(r.get("output_tokens", 0) for r in rows),
    }


def render_markdown(result: dict) -> str:
    lines = [
        f"# Model comparison {result['run_id']}",
        "",
        f"Pipeline: single_call. Retrieval: **{result['retrieval']}**. Claims: {len(result['claim_ids'])}.",
    ]
    if result["retrieval"] != "live":
        lines += ["", "**Mock retrieval: accuracy below is NOT meaningful.**"]
    lines += [
        "",
        "| Model | Accuracy | Acc. excl. questioned labels | Errors | $/claim | Latency p50 / p95 (s, total) | Model-only p50 / p95 (s) |",
        "|---|---|---|---|---|---|---|",
    ]
    for label, s in result["summary"].items():
        lines.append(
            f"| `{label}` | {s['accuracy']} | {s['accuracy_excluding_questioned_labels']} | {s['errors']} "
            f"| {s['cost_usd_per_claim']} | {s['latency_total_s']['p50']} / {s['latency_total_s']['p95']} "
            f"| {s['latency_llm_s']['p50']} / {s['latency_llm_s']['p95']} |"
        )
    for label, reason in result["skipped"].items():
        lines.append(f"| `{label}` | skipped: {reason} | | | | | |")
    lines += ["", "Caveats:"] + [f"- {c}" for c in result["caveats"]]
    return "\n".join(lines) + "\n"


CAVEATS = [
    "Accuracy is verdict agreement with expected_verdict. vitamin_d_covid and omega3_cardiovascular "
    "are questioned labels (README, Label audit); the second accuracy column drops them.",
    "n=10 claims. p95 over 10 values is essentially the slowest claim, and differences of one claim "
    "in accuracy are not significant.",
    "Every model sees the same retrieved evidence (retrieved once per claim). Total latency includes "
    "retrieval for the first model only; compare the model-only latency columns.",
    "Citation quality is not LLM-judged here; citations_in_evidence is the mechanical check only.",
]


# --- environment / prerequisites --------------------------------------------------------

def prerequisite_problem(spec: ModelSpec) -> str | None:
    """Why this model cannot run right now, or None."""
    if os.environ.get("MOCK_LLM", "").lower() == "true":
        return "MOCK_LLM=true would replace every model with canned output"
    if spec.provider == "anthropic":
        if not os.environ.get("ANTHROPIC_API_KEY"):
            return "ANTHROPIC_API_KEY is not set in the environment"
        return None
    if not spec.base_url.lower().startswith(("http://", "https://")):
        return f"base_url must be http(s): {spec.base_url}"
    try:
        urllib.request.urlopen(spec.base_url.rstrip("/") + "/models", timeout=5).read(1)
    except Exception as exc:
        return f"endpoint {spec.base_url} not reachable ({type(exc).__name__})"
    return None


def retrieval_mode() -> str:
    return "mock" if os.environ.get("MOCK_RETRIEVAL", "").lower() == "true" else "live"


def activate(spec: ModelSpec) -> None:
    """Point the gateway and single_call at `spec` for subsequent calls."""
    from app import llm
    from app.agents import single_call as sc

    os.environ["ALETHEIA_MODEL"] = spec.model
    llm.LLM_PROVIDER = spec.provider
    if spec.base_url:
        os.environ["LLM_BASE_URL"] = spec.base_url
        os.environ.setdefault("LLM_API_KEY", "local")
    llm._client = llm._build_client()
    sc.llm_client = llm._client
    sc.MODEL = spec.model


# --- one claim -------------------------------------------------------------------------

def describe_error(exc: BaseException) -> str:
    """Leaf exception of nested ExceptionGroups (asyncio TaskGroup / MCP client wrap the
    real cause), so a failed row says why instead of 'unhandled errors in a TaskGroup'."""
    while isinstance(exc, BaseExceptionGroup) and exc.exceptions:
        exc = exc.exceptions[0]
    return f"{type(exc).__name__}: {str(exc)[:300]}"


async def run_claim(spec: ModelSpec, claim, per_claim_usd: float, timings: dict) -> dict:
    from app import llm
    from app.agents import single_call as sc
    from app.budget import Budget, BudgetExceeded, budget_scope
    from app.db import connect

    row = {
        "model": spec.label, "claim_id": claim.id, "expected_verdict": claim.expected_verdict,
        "questioned_label": claim.id in QUESTIONED_LABELS,
    }
    timings["llm"] = 0.0
    llm.reset_cost_tracker()
    start = time.perf_counter()
    conn = connect()
    try:
        with budget_scope(Budget(max_usd=per_claim_usd, max_calls=6)):
            result = await sc.single_call(conn, claim.claim, uuid4())
        papers = {str(p["pmid"]) for p in result.get("papers", [])}
        cited = [str(c) for c in result.get("cited_pmids", [])]
        row.update(
            verdict=result["verdict"], confidence=result["confidence"],
            correct=result["verdict"] == claim.expected_verdict,
            cited_pmids=cited,
            citations_in_evidence=bool(cited) and all(c in papers for c in cited),
        )
    except BudgetExceeded as exc:
        row.update(error=f"budget: {exc}", correct=False)
    except Exception as exc:
        row.update(error=describe_error(exc), correct=False)
    finally:
        conn.close()
    usage = llm.reset_cost_tracker()
    row.update(
        latency_total_s=round(time.perf_counter() - start, 3),
        latency_llm_s=round(timings["llm"], 3),
        cost_usd=round(usage["cost_usd"], 6), input_tokens=usage["input_tokens"],
        output_tokens=usage["output_tokens"], llm_calls=usage["calls"],
    )
    return row


def install_instrumentation(timings: dict) -> None:
    """Share retrieval across models and time the model-only portion of each claim."""
    from app.agents import single_call as sc

    original_retrieve, original_call = sc._retrieve_all, sc.call_tool
    cache: dict[str, tuple] = {}

    async def cached_retrieve(claim: str):
        if claim not in cache:
            cache[claim] = await original_retrieve(claim)
        return copy.deepcopy(cache[claim])  # callers annotate paper dicts in place

    def timed_call(*args, **kwargs):
        t0 = time.perf_counter()
        try:
            return original_call(*args, **kwargs)
        finally:
            timings["llm"] += time.perf_counter() - t0

    sc._retrieve_all, sc.call_tool = cached_retrieve, timed_call


# --- main ------------------------------------------------------------------------------

async def main_async(args) -> int:
    from app.claims import get_all_claims

    specs = [parse_model_spec(s) for s in args.models.split(",") if s.strip()]
    claims = get_all_claims()
    if args.claims:
        wanted = set(args.claims.split(","))
        claims = [c for c in claims if c.id in wanted]
    if not claims:
        print("no claims selected", file=sys.stderr)
        return 2

    mode = retrieval_mode()
    runnable, skipped = [], {}
    for spec in specs:
        problem = prerequisite_problem(spec)
        (skipped.__setitem__(spec.label, problem) if problem else runnable.append(spec))

    print(f"retrieval={mode} claims={len(claims)} models={[s.label for s in specs]}")
    for label, reason in skipped.items():
        print(f"SKIP {label}: {reason}")
    if mode == "mock":
        print("WARNING: MOCK_RETRIEVAL=true; accuracy will not be meaningful.")
    if args.dry_run:
        print("dry run: nothing called.")
        return 0
    if not runnable:
        print("nothing to run.", file=sys.stderr)
        return 2
    if not os.environ.get("DATABASE_URL"):
        print("DATABASE_URL is not set (Postgres with db/init.sql applied is required).", file=sys.stderr)
        return 2

    timings = {"llm": 0.0}
    install_instrumentation(timings)
    all_rows, spent = [], 0.0
    for spec in runnable:
        activate(spec)
        print(f"\n=== {spec.label}")
        for claim in claims:
            if spent >= args.max_usd:
                all_rows.append({
                    "model": spec.label, "claim_id": claim.id, "expected_verdict": claim.expected_verdict,
                    "error": f"skipped: total spend cap ${args.max_usd} reached", "correct": False,
                    "latency_total_s": 0.0, "latency_llm_s": 0.0, "citations_in_evidence": False,
                })
                continue
            row = await run_claim(spec, claim, args.per_claim_usd, timings)
            spent += row.get("cost_usd", 0.0)
            all_rows.append(row)
            print(
                f"  {claim.id:<36} {row.get('verdict', 'ERROR'):<10} "
                f"{'ok ' if row.get('correct') else 'no '} ${row['cost_usd']:.4f} "
                f"{row['latency_llm_s']:.1f}s" + (f"  {row['error']}" if row.get("error") else "")
            )

    summary = {
        s.label: summarize([r for r in all_rows if r["model"] == s.label]) for s in runnable
    }
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    result = {
        "run_id": run_id, "pipeline": "single_call", "retrieval": mode,
        "claim_ids": [c.id for c in claims], "models": [s.label for s in specs],
        "skipped": skipped, "total_cost_usd": round(spent, 4),
        "caveats": CAVEATS, "summary": summary, "rows": all_rows,
    }
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / f"{run_id}.json").write_text(json.dumps(result, indent=2))
    (out_dir / f"{run_id}.md").write_text(render_markdown(result))
    print(f"\nwrote {out_dir / (run_id + '.json')} and .md; total cost ${spent:.4f}")
    print((out_dir / f"{run_id}.md").read_text())
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--models", default=DEFAULT_MODELS)
    parser.add_argument("--claims", default="", help="comma-separated claim ids (default: all)")
    parser.add_argument("--out", default=str(Path(__file__).parent.parent / "results" / "model_comparison"))
    parser.add_argument("--per-claim-usd", type=float, default=0.25, help="budget cap per claim")
    parser.add_argument("--max-usd", type=float, default=1.00, help="stop calling models after this total")
    parser.add_argument("--dry-run", action="store_true")
    return asyncio.run(main_async(parser.parse_args()))


if __name__ == "__main__":
    sys.exit(main())
