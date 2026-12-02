# Phase 1 — Protocol foundation

## Objective

Make the Aletheia scientific functions usable through MCP and A2A while keeping
one implementation, one typed result contract, and one local verification path.

## Scope

- MCP stdio server with discoverable, read-only tools;
- public A2A Agent Card;
- authenticated A2A JSON-RPC `message/send` and owner-scoped `tasks/get`;
- shared `status`, `summary`, `next_actions`, and `artifacts` observation fields;
- protocol harness covering discovery, execution, completion, and invalid input;
- real MCP stdio client invocation, not only direct in-process function calls;
- HTTP-level A2A request through the FastAPI route.

## Exit criteria

```text
[x] FastMCP process starts over stdio
[x] External MCP client initializes, lists tools, and calls a tool
[x] Agent Card is served at /.well-known/agent-card.json
[x] Authenticated A2A message/send returns a completed task
[x] Invalid DNA input fails closed
[x] Full local regression suite passes
[ ] Independent external MCP client tested
[ ] Independent external A2A peer tested
[ ] Remote transport authentication and deployment verified
```

Run the phase check:

```bash
python scripts/run_phase1_protocol.py
```

The last three unchecked items are intentionally outside local Phase 1. A local
stdio client and FastAPI TestClient prove the protocol adapter works in this
workspace; they do not prove remote interoperability or deployment.
