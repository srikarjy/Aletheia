# Self-hosted and open models

The LLM gateway (`app/llm.py`) can drive any OpenAI-compatible server through
`LLM_PROVIDER=openai_compatible`: Ollama, vLLM, llama.cpp server, LM Studio, or a hosted
open-model API. Agent code does not change; only the environment does.

## Configuration

```bash
LLM_PROVIDER=openai_compatible
LLM_BASE_URL=http://localhost:11434/v1      # Ollama. vLLM: http://localhost:8000/v1
LLM_API_KEY=local                            # any non-empty string unless the server checks it
ALETHEIA_MODEL=qwen3:4b-instruct-2507-q4_K_M # the name your server uses for the model
```

Ollama:

```bash
ollama pull qwen3:4b-instruct-2507-q4_K_M
poetry run python scripts/smoke_openai_compatible.py --model qwen3:4b-instruct-2507-q4_K_M
```

vLLM:

```bash
vllm serve Qwen/Qwen3-4B-Instruct-2507 --port 8000
poetry run python scripts/smoke_openai_compatible.py \
    --base-url http://localhost:8000/v1 --model Qwen/Qwen3-4B-Instruct-2507
```

`scripts/smoke_openai_compatible.py` sends one structured request per trial and checks that
the reply parses as JSON and matches the tool schema. Exit code 0 means every trial was
valid, 1 means at least one was not, 2 means the endpoint was unreachable.

## How structured output differs from the Anthropic path

| | Anthropic | OpenAI-compatible |
|---|---|---|
| Output shape enforced by | forced tool use (`tool_choice`) | JSON mode (`response_format=json_object`) plus the JSON Schema written into the prompt |
| Schema validated by the server | yes | no. The model is asked to follow the schema; nothing enforces it |
| Truncation (`max_tokens`) | detected via `stop_reason`, retried with a higher cap | not detected; a cut-off reply fails JSON parsing and raises `RuntimeError` |
| Cost estimate | from `PRICING_PER_MILLION_TOKENS` | `$0` for any model missing from that table. Token counts are still recorded and the call/token/time caps in `app/budget.py` still apply; the dollar cap does not |

Because nothing enforces the schema server-side, downstream code that indexes fields can
fail on a model that omits or renames one. The code-enforced citation checks in
`app/agents/single_call.py` still run on whatever comes back.

## What has been run

- **Unit tests** (`tests/test_openai_compatible_gateway.py`): the request shape, JSON
  parsing, the invalid-JSON error and token accounting, with a patched client. These run in CI.
- **Smoke run, 2026-12-02**, `scripts/smoke_openai_compatible.py` against Ollama with
  `qwen3:4b-instruct-2507-q4_K_M` on the author's machine: 3 of 3 trials returned
  schema-valid output with the expected `refutes` stance, median latency 28.8 s per call,
  504 input / 305 output tokens in total. One rationale contained a stray non-English token,
  which is the kind of defect a 4B model produces and a reason not to treat these outputs
  as equivalent to the Claude path.
- **Not run:** vLLM, any GPU, any model above 4B, and the full Aletheia pipeline
  (retrieval, single_call, eval) on a local model. The smoke run is a connectivity and
  format check on n=3; it says nothing about the accuracy of the model on the eval claims.
  `scripts/run_model_comparison.py` is the way to measure that.
