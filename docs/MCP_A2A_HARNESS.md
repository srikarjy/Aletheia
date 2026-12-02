# Aletheia MCP, A2A, and harness surfaces

## What is implemented

```text
MCP client -> aletheia_mcp -> typed Aletheia functions
A2A client -> Agent Card -> JSON-RPC message/send -> typed Aletheia functions
Harness    -> MCP discovery/execution + A2A task lifecycle + invalid-input check
```

The two protocol surfaces reuse the same Python implementations as the FastAPI
API. They are not separate copies of the scientific logic.

## MCP

Run the local stdio server:

```bash
python -m app.mcp_server
```

Tools:

- `aletheia_analyze_dna_degradation`
- `aletheia_compare_perturbation_models`
- `aletheia_audit_learning_response`

Tool results use a harness-friendly envelope with `status`, `summary`,
`next_actions`, `artifacts`, and `result`. The tools are read-only and
deterministic in this first slice.

## A2A

The FastAPI service exposes:

- `GET /.well-known/agent-card.json` — public discovery metadata;
- `POST /a2a` — authenticated JSON-RPC endpoint;
- `message/send` — starts a completed deterministic DNA-audit task;
- `tasks/get` — retrieves an owner-scoped task.

The A2A message metadata can also set `operation` to
`learning_coach_audit` with `question`, `student_attempt`, `course_context`,
and `learning_objective` fields. This returns a hint and audit signals without
automatically grading the student.

Example message metadata:

```json
{
  "jsonrpc": "2.0",
  "id": 1,
  "method": "message/send",
  "params": {
    "message": {
      "metadata": {"sequence": "ATGCATGC"},
      "parts": []
    }
  }
}
```

This is a minimal first A2A slice, not a claim of complete protocol coverage.
Streaming, push notifications, and long-running model jobs remain future work.

## Harness

Run the local protocol harness:

```bash
python scripts/run_agent_harness.py
```

The harness currently verifies tool discovery, MCP execution, A2A task
completion, and fail-closed invalid input. A real release gate should add a
real MCP client, a real A2A peer, authenticated HTTP tests, latency/cost
measurements, and model-backed biological benchmark cases.

Phase 1 adds a real MCP stdio client and HTTP-level A2A check:

```bash
python scripts/run_phase1_protocol.py
```

See [PHASE1_PROTOCOL_FOUNDATION.md](PHASE1_PROTOCOL_FOUNDATION.md) for the
exit criteria and the remaining external-interoperability boundary.

## Security boundary

The Agent Card is public for discovery. A2A task submission and retrieval are
authenticated and owner-scoped. MCP stdio is intended for a local trusted
client; expose a remote MCP transport only after adding token verification and
origin/DNS-rebinding protections.
