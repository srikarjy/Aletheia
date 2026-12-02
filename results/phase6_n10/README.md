# Phase 6, n=10 run (2026-08-10): WITHDRAWN

**Do not cite these figures.** The debate arm included mock fixture papers in 7 of 10 claims, reused
transcripts from earlier runs, and passed database row ids to the citation judge.

Raw output of `scripts/run_phase6.py` for the run reported in the top-level README
("Results & Limitations"). Copied unmodified from the gitignored `eval_results/` directory.

File: `phase6_results_1786391038.json` (the number is the Unix timestamp of the run,
2026-08-10 15:43 local).

## Format

```
timestamp          float, Unix seconds
claims_evaluated   int, 10
comparisons[]      one entry per claim
  claim_id, claim, category, expected_verdict
  baseline         { confidence, mechanical_unsupported, citation_accuracy, verdict }
  debate           { verdict, confidence, confidence_rationale,
                     mechanical_unsupported, citation_accuracy }
aggregate          baseline_/debate_ unsupported_rate and citation_accuracy,
                   baseline_/debate_/judging_ cost_usd (totals over the 10 claims)
```

`baseline.verdict` is always `"N/A"`: the single-shot baseline produced an answer and a
confidence, not a verdict, so the "verdict matched expected" metric applies to the debate
arm only. `citation_accuracy` is LLM-judged.

## Reproduction check

The README figures recompute from this file: citation accuracy 0.862 vs 0.415,
unsupported-claim rate 0% vs 10%, cost per claim $0.0143 vs $0.1065 (7.4x), debate verdict
matched `expected_verdict` on 4 of 10 claims.

## Caveats

- Model was `claude-sonnet-4-5`, retired on the Claude API on 2026-11-30. This run cannot be
  reproduced with that model ID.
- `expected_verdict` values here are the original labels. See "Label audit" in the top-level
  README: some of the 4/10 mismatches may be label noise.
- Not included: a later local rerun (2026-08-14) that produced different aggregates
  (citation accuracy 0.713 vs 0.503). The README reports the run in this directory.
