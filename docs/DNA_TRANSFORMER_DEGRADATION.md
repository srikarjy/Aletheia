# DNA-to-language degradation framework

## Scope

ATGC is a four-symbol discrete alphabet, not binary data. A transformer can
represent it as characters or k-mers, map those tokens to IDs and vectors, mix
them through attention, and decode a language output. Aletheia's first slice
audits this chain without claiming that a hidden vector or fluent sentence has
biological meaning.

```text
DNA sequence -> tokens -> token IDs -> embeddings -> hidden states/attention -> NLP tokens -> text
     exact          configurable        learned           contextual             probabilistic
```

## What the endpoint measures

`POST /genai/dna-degradation/analyze` returns a stage ledger:

- raw sequence: length, alphabet, base entropy;
- tokenization: k-mer size, stride, coverage, and truncation;
- embeddings: the distinction between exact token identity and learned geometry;
- transformer context: risks that require model hooks, such as attention dilution;
- language generation: semantic drift and unsupported biological claims.

The endpoint is deterministic and does not call an LLM. This is intentional:
the audit baseline must remain usable when a model is unavailable, and every
future measurement can be compared against the same input ledger.

## Degradation taxonomy

1. **Representation loss** — stride, truncation, ambiguous-base handling, or
   vocabulary design prevents exact recovery of the input.
2. **Geometric loss** — distinct k-mers can become close in embedding space;
   this must be measured with a model-specific probe, not inferred from text.
3. **Context loss** — finite windows and attention allocation can hide distal or
   rare motifs.
4. **Decoding drift** — a probability distribution over NLP tokens turns an
   uncertain biological representation into fluent prose.
5. **Claim drift** — generated statements can exceed what the sequence and
   validated evidence support. Fluency is not biological validation.

## Next adapter seam

Add a model adapter that records, for the same run ID:

- token IDs and offsets;
- hidden-state norms and cosine similarity for controlled mutations;
- attention entropy and motif attribution by layer/head;
- next-token entropy and top-k alternatives;
- exact sequence recovery and output grounding checks.

Those are empirical measurements. The current endpoint reports only what can be
known before loading a specific model.

## scGPT adaptation comparison

The second experiment is intentionally separate from raw-DNA tokenization.
scGPT is a single-cell gene-expression model, so it should not be described as
an ATGC model. The adaptation runner must:

1. keep an untouched small-model checkpoint as the baseline;
2. load the scGPT checkpoint and directly copy only compatible tensors into a
   small model (`copy_compatible_weights`);
3. record missing keys, shape mismatches, and before/after weight fingerprints;
4. fine-tune the adapted model on a fixed task and frozen train/validation/test
   split;
5. run the untouched and adapted models on exactly the same test examples;
6. compare task metrics, runtime, parameter count, and representation drift.

If the architecture is incompatible, the transfer must fail or report zero
copied weights. The correct fallback is a documented adapter/distillation layer,
not silently pretending that scGPT changed the DNA model's weights.

The initial recommended task is single-cell cell-type classification or
perturbation prediction, where scGPT's input domain matches the task. A raw DNA
task needs a DNA foundation model or an explicit gene-regulatory bridge first.

The benchmark utilities in `app/biological_benchmark.py` enforce grouped
holdouts and compare baseline/adapted perturbation predictions on identical
example IDs. The intended first split is donor-held-out or perturbation-held-out;
random row splits are not sufficient evidence because cells from the same donor
can leak into both train and test.
