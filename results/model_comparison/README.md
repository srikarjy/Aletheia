# Model comparison, 2026-12-02

`20261202T074020Z.json` and `.md`: `scripts/run_model_comparison.py`, single_call pipeline,
the 10 curated claims, live PubMed retrieval (fetched once per claim and shared by all three
models), one run, no repeats. Total spend $0.19.

| Model | Verdict matches `expected_verdict` | Excluding the 2 questioned labels | $/claim | Model-only latency p50 / p95 |
|---|---|---|---|---|
| claude-sonnet-5-5 | 5/10 | 3/8 | $0.0176 | 5.2 s / 6.3 s |
| claude-haiku-5-5 | 3/10 | 2/8 | $0.0010 | 4.2 s / 4.8 s |
| qwen3 4B Q4 via Ollama | 4/10 (2 errors) | 3/8 | not priced | 102 s / 178 s |

How to read it:
- n=10 and one run per model. A difference of one or two claims is noise; this shows
  cost and latency ordering reliably and accuracy only roughly. It does not say haiku is
  worse than sonnet.
- Verdict agreement here is a different measure from the README's citation-accuracy numbers
  (0.86 vs 0.42) and must not be compared with them.
- Qwen's two errors are Ollama's default 4096-token context rejecting the longest evidence
  prompts, not wrong answers; they count as misses. Its latency is a laptop CPU/GPU running
  a 4B model, not a serving benchmark.
- Total latency in the JSON includes live retrieval, which waits out a 30 s Europe PMC
  timeout on the author's network, so compare the model-only columns.

Two things went wrong on the way and are recorded here for honesty:
1. A first run of the same command failed for every `claude-sonnet-5-5` claim because that
   model rejects forced `tool_choice`. The gateway now falls back to `tool_choice=auto`
   (PR #5); this run is the rerun after the fix. The first run's files are not kept.
2. The harness originally reported a `citations_in_evidence` column that was always empty,
   because single_call does not return the cited ids. It was removed from the harness and
   from this run's JSON after the run. Citation integrity is enforced in code inside
   single_call, and citation support is not judged here.
