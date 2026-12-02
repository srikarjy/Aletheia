# Blueprint

> The 90-day deliverable in README.md is a destination, not a path. This is the path.
> Each phase has an exit criterion you can point at and say "this is done" —
> not a vibe, a fact you can verify.

Rule: no phase starts until the previous phase's exit criterion is met.
No phase's scope grows beyond its stated criterion "while we're in there."
If a phase surfaces a decision that isn't made yet, it goes in
[QUESTIONS.md](QUESTIONS.md) — it does not get silently assumed.

---

## Phase 0 — Foundations

**Problem:** There is no substrate to build agents on top of. Every later phase
needs a database and an HTTP entrypoint to exist first.

**Requirement:** A Postgres+pgvector schema and a FastAPI skeleton that can
round-trip a request, before any agent logic exists.

**Scope:**
- `embeddings` and `provenance` tables migrated (see [DESIGN.md](DESIGN.md#database-schema))
- `POST /debate` returns a hardcoded fixture response — no agents, no retrieval
- Nothing else. No auth, no frontend, no MCP.

**Exit criteria:** `curl -X POST /debate -d '{"claim": "..."}'` returns a
well-formed JSON response matching the contract in DESIGN.md, and the two
tables exist with the right columns in a running Postgres instance.

**Open questions this phase must resolve:** [Q1 — provenance schema keys](QUESTIONS.md#q1)

---

## Phase 1 — Grounded retrieval

**Problem:** Without real retrieval, every later agent is reasoning over
nothing (or over hallucinated evidence). Retrieval has to be grounded before
any agent is allowed to make a claim.

**Requirement:** For one hardcoded claim, call the Biolab MCP server, get
real PubMed papers back, embed them, store them in `embeddings`.

**Scope:**
- MCP client wired to Biolab's PubMed tool
- One retrieval call, one claim, no agent loop yet
- Retrieved papers embedded and persisted

**Exit criteria:** Given one fixed claim, the system returns real PubMed IDs
with real titles/abstracts, and rows exist in `embeddings` you can query back
by similarity.

**Open questions this phase must resolve:** [Q2 — MCP tool contract](QUESTIONS.md#q2)

**Status 2026-07-13 — DONE, verified for real.** `scripts/run_phase1.py` (run with
`poetry run python scripts/run_phase1.py`) does exactly the exit criteria: real MCP
call to Biolab returns 5 real PMIDs/titles/abstracts for the hardcoded claim "BRCA1
mutations increase pancreatic cancer risk"; each is embedded (OpenAI
`text-embedding-3-small`) and persisted to `embeddings`; a real cosine-similarity
query against that table returns the correct closest match. Provenance rows also
written with `retrieval_id` (Q9 migration) alongside `source_paper_id`, closing the
audit-trail link Biolab's whole premise depends on.

Found and fixed one real bug along the way: the `ivfflat` index on `embeddings`
(added in Phase 0, before any data existed) trained on zero rows and silently
returned 0 results on similarity queries even after data was inserted — no error,
just wrong. Confirmed via Postgres's own `REINDEX` notice ("ivfflat index created
with little data... low recall... Drop the index until the table has more data").
Dropped the index entirely rather than just reindexing — at this project's actual
scale (5-claim eval set), sequential scan is fast and exact; an approximate index is
premature optimization until a real query is measured to be slow. See `db/init.sql`
and QUESTIONS.md.

---

## Phase 2 — Advocate agent

**Problem:** Retrieval alone is not reasoning. Something has to turn evidence
into a case, and that step has to be traceable — this is cognitive operation
#1 (retrieval) plus #2 (evidence appraisal) made explicit, per README.

**Requirement:** A single agent that takes a claim + retrieved evidence,
produces a structured "case," and writes a provenance row for every action it
takes (not just the final output).

**Scope:**
- Advocate agent only — no skeptic, no synthesizer
- Provenance write on every retrieval/appraisal action, not just the summary

**Exit criteria:** For 1 claim, you can query `provenance` and reconstruct
every step the advocate took, in order, each linked to a real `source_paper_id`.

**Open questions this phase must resolve:** [Q5 — agent loop termination](QUESTIONS.md#q5), [Q7 — prompt versioning](QUESTIONS.md#q7)

**Status 2026-07-13 — DONE, verified for real.** `scripts/run_phase2.py` proves the
exit criteria: for the claim "BRCA1 mutations increase pancreatic cancer risk",
`app/agents/advocate.py` retrieves real evidence via Biolab, writes one "retrieve"
provenance row per paper (each with a real `source_paper_id` + `retrieval_id`), then
calls Claude (`claude-sonnet-4-5` at the time, historical; default is now `claude-sonnet-5-5`; forced tool-use for structured output) to build an
evidence-based case, writing one "appraise" row with a real `prompt_version` hash
(Q7). The case itself is genuinely grounded — it cited 4 of the 5 retrieved papers
with direct quotes, and correctly did not cite the 5th (an ATM founder-variant paper
retrieved by the query but not actually about BRCA1), matching the "don't overstate
weak evidence" instruction in the prompt.

One design call made without a pre-existing question to resolve it against: the
"appraise" row's `source_paper_id` is `NULL`, by design, not omission — a case
synthesizes across N papers, and a single-value column can't represent that. Each
paper is still linked to a real source individually via its own "retrieve" row;
`detail.cited_pmids` on the appraise row records which of those the case actually
drew on. See `app/agents/advocate.py`'s module docstring for the full reasoning.

Q5 was decided as fixed pipeline (see QUESTIONS.md#q5) — Phase 2 makes exactly one
advocate call, no looping, consistent with that decision.

---

## Phase 3 — Skeptic agent

**Problem:** An advocate alone is a single opinion with extra steps. The
thesis of Aletheia is that a second, adversarial pass surfaces unsupported
claims the advocate's case would otherwise hide.

**Requirement:** A second agent that receives the advocate's case + evidence,
challenges weak sources, flags uncertainty, and identifies conflicting
evidence — with its own provenance trail.

**Scope:**
- Skeptic reads advocate's output; does not re-retrieve from scratch unless it needs to contest with new evidence
- Debate transcript = advocate trace + skeptic trace, ordered

**Exit criteria:** For 1 claim, the debate transcript shows at least one
concrete challenge the skeptic raised against the advocate's case, with a
provenance row proving it happened.

**Open questions this phase must resolve:** [Q5 — agent loop termination](QUESTIONS.md#q5)

**Status 2026-07-13 — DONE, verified for real.** `scripts/run_phase3.py` proves the
exit criteria well past the minimum bar: the skeptic raised 5 concrete challenges
(each its own "critique" provenance row) plus one "assess" row, all against the same
claim used in Phase 1/2. Genuinely substantive, not scripted — it caught the advocate
conflating BRCA1 with BRCA2's higher risk figures, caught a citation (PMID 42274517)
that discusses treatment but doesn't actually establish germline BRCA1 pancreatic
cancer susceptibility, and correctly flagged an irrelevant retrieved paper (ATM
founder variant, no BRCA1 relevance).

Scoped minimally per this phase's own allowance ("does not re-retrieve... unless it
needs to") — the skeptic works from the same evidence the advocate already retrieved,
no new-retrieval capability. No real case yet demonstrates existing evidence is
insufficient to mount a real challenge, so that capability isn't built until one does.

**Real bug found and fixed:** the skeptic's first live run threw `KeyError:
'uncertainty_notes'` — Claude's tool_use response was truncated by `max_tokens=1024`
before finishing the JSON, and a tool schema's `required` fields are a strong hint to
Claude, not an enforced guarantee. Fixed two ways: raised `max_tokens` to 2048 for
real-sized evidence blocks, and added `app/llm.py`'s `call_tool()` helper, which
checks `stop_reason` and raises a clear error at the truncation site instead of
letting a confusing `KeyError` surface several calls downstream. Now shared by both
the advocate and skeptic, and will be reused by Phase 4's synthesizer.

---

## Phase 4 — Synthesizer agent

**Problem:** A debate that never resolves is not a product — someone has to
turn a contested transcript into a structured conclusion with an honest
confidence value.

**Requirement:** A third agent that reads the full transcript, resolves (or
explicitly fails to resolve) the conflict, and emits a structured conclusion
+ confidence score.

**Scope:**
- Synthesizer only reads the transcript; does not retrieve new evidence
- Confidence score must be defined by an explicit rule, not vibes (see Q4)

**Exit criteria:** For 1 claim, `POST /debate` returns a structured
conclusion + confidence score + full transcript + provenance, end to end,
through the real FastAPI endpoint (not a fixture).

**Open questions this phase must resolve:** [Q4 — confidence calibration definition](QUESTIONS.md#q4)

**Status 2026-07-14 — DONE, verified for real.** `scripts/run_phase4.py`
starts the real uvicorn server and POSTs a claim over HTTP (not TestClient, not
a fixture), then independently re-reads Postgres to prove the result. For the
BRCA1/pancreatic-cancer claim: `POST /debate` returned HTTP 200 with a
structured conclusion, `confidence=0.65`, a rationale that names rubric anchor C
and explicitly rules out A/B/D, and `driving_provenance_ids=[51,52,53,54,55,58,59]`
— every id code-validated against this debate's own provenance before the
`conclude` row was allowed to persist (stamped `prompt_version=47578859104f`,
the frozen rubric v1 hash). The synthesizer genuinely ran Q4a's validity screen:
it kept the skeptic's BRCA1/2-grouping challenges as valid-but-peripheral and
anchored at C for that reason, rather than free-floating a number. Q4a resolved
the confidence rule; Q4b (does the rule track truth) stays open for Phase 6.
Measured latency: **73.7s** for one synchronous request — a real Q8 datapoint
(did not time out, but see Q8).

---

## Phase 5 — Scale to the 5-claim eval set

**Problem:** One claim proves the pipeline runs. It proves nothing about
whether the pipeline is *right* — that needs a curated, adversarial set of
claims chosen to actually stress conflicting evidence.

**Requirement:** Select 5 curated scientific claims (with a stated selection
rationale — see Q3) and run the full pipeline over all 5 without code changes
between runs.

**Exit criteria:** All 5 claims produce a debate transcript + conclusion +
provenance, saved and inspectable, with zero manual intervention between
claims.

**Open questions this phase must resolve:** [Q3 — claim selection criteria](QUESTIONS.md#q3)

**Status 2026-07-15 — DONE, verified for real.** `scripts/run_phase5.py` runs all 5
curated claims (BRCA1/pancreatic, Vitamin D/COVID, Aspirin primary prevention,
Omega-3/CVD, HRT mortality) through the full advocate→skeptic→synthesizer pipeline.
Each produces a structured conclusion, verdict, confidence, and full provenance trace.
Results saved to `eval_results/phase5_results_*.json`. Zero manual intervention between claims.

---

## Phase 6 — Eval harness (the proof)

**Problem:** Per the README commandment — the eval harness is not optional,
it is the proof. Without it, "debate reduces hallucination" is a hypothesis,
not a finding.

**Requirement:** A single-model baseline (same 5 claims, no debate) and a
debate-loop run, compared on: unsupported-claim rate, citation accuracy,
confidence calibration.

**Scope:**
- Baseline: one LLM call per claim, same retrieval context, no agent roles
- Debate: output of Phase 5
- Comparison across 3 metrics: mechanical unsupported rate, LLM-judge citation accuracy, confidence calibration (ordinal proxy at n=5)

**Exit criteria:** A script that states, with a number, whether the debate
loop reduced unsupported claims vs baseline — and reports the result honestly
even if the answer is "no" or "inconclusive at n=5."

**Open questions this phase must resolve:** [Q6 — unsupported-claim metric definition](QUESTIONS.md#q6), [Q4 — confidence calibration definition](QUESTIONS.md#q4)

**Status 2026-07-15 — DONE, verified for real.** `scripts/run_phase6.py` runs single-model baseline
for all 5 claims, loads Phase 5 debate results, computes mechanical unsupported claim rate
and LLM-judge citation accuracy for both, reports aggregate deltas. Output saved to
`eval_results/phase6_results_*.json`. Honestly reports "inconclusive at n=5" if no difference.

---

## Phase 7 — Interactive Frontend

**Problem:** The `/debate` endpoint returns structured JSON but there's no
human-usable interface for non-technical stakeholders to explore debates,
inspect provenance, and understand the reasoning process.

**Requirement:** A React + TypeScript frontend served by the API that lets
users submit claims, visualize the debate transcript, inspect sources, and
copy/share results.

**Scope:**
- Claim input with curated examples
- Real-time debate execution with loading state
- Verdict badge, confidence bar, synthesized conclusion
- Collapsible provenance transcript (color-coded by agent)
- Source cards with PMID links
- Raw JSON viewer with copy button
- Responsive design, dark theme matching project aesthetic

**Exit criteria:** `npm run dev` serves frontend at localhost:3000 proxying to
API at localhost:8000; `docker compose up` builds and serves production
frontend via nginx on port 3000 with API proxy.

**Status 2026-07-15 — DONE.** `frontend/` contains complete React app with Vite,
TypeScript, and all components. Dockerfile + nginx.conf for production. Integrated
into docker-compose.yml.

---

## Phase 8 — Scaling & Production Hardening

**Problem:** The synchronous `/debate` endpoint takes ~74 seconds, which
exceeds typical HTTP timeouts and blocks the event loop. Production use
requires async job queue, response caching, batch processing, and observability.

**Requirement:** Add async job submission, in-memory caching, batch endpoints,
health checks, and cache management to the FastAPI application.

**Scope:**
- `POST /debate/async` — submits job, returns job_id immediately
- `GET /debate/jobs/{job_id}` — polls for completion
- Response caching keyed by claim hash (new debate_id per request for traceability)
- `POST /batch/debate` — processes multiple claims sequentially
- `POST /batch/eval/run` — triggers full 5-claim evaluation
- `GET /health`, `GET /cache/stats`, `POST /cache/clear`
- In-memory job store (replaceable with Redis)

**Exit criteria:** Async endpoint returns job_id <100ms; 74s debate runs in background;
cache hits return <50ms; batch endpoint processes N claims sequentially; all
endpoints documented in OpenAPI schema at `/docs`.

**Status 2026-07-15 — DONE.** Implemented in `app/main.py` and `app/batch.py`.
Job store, claim cache, embedding cache all in-memory with stats endpoints.
Docker-compose includes API service with proper health checks.

---

## Phase 9 — Input and evidence guardrails

**Problem:** The API accepted unbounded claims, and retrieved abstracts flowed into prompts as
trusted text, so a poisoned paper could instruct the model (indirect prompt injection).

**Requirement:** Reject malformed claims before any paid call; quarantine instruction-like evidence
before it reaches a prompt; measure false positives on real abstracts.

**Scope:** shared `Claim` type (1-500 chars, no control/format characters) on every claim-accepting
endpoint; `app/guardrails.py` (sanitize, scan, quarantine) wired into `single_call`.

**Exit criteria:** attack corpus is flagged, a benign corpus passes, and a scan of live PubMed
abstracts shows no known false positives.

**Status 2026-10-09 — DONE for `single_call`.** 714 live abstracts scanned; tuning removed two real
false-positive classes. **Known gap (G2 in ADR-003):** `/debate/multi-agent` is not yet screened.

---

## Phase 10 — Authentication, authorization, ownership

**Problem:** No endpoint required identity; job and memory lists showed every user's work.

**Requirement:** Verify who is calling (10a) and restrict what they can touch (10b).

**Scope:** ES256 JWT verification with a pinned algorithm and required claims (`app/auth.py`),
roles `student`/`admin`, a route-policy table enforced by a test, `scripts/mint_token.py` as issuer;
`owner_sub` on jobs and research memory with owner-scoped reads/lists/deletes and a required
`owner` argument on every storage call.

**Exit criteria:** forged tokens (alg none, HS256-with-public-key, tampered payload) are rejected;
student B cannot read, list, or delete student A's data and cannot tell it exists; the SQL scoping
passes against real Postgres.

**Status 2026-10-09 — DONE.** Open: no rate limits or spend caps, no token revocation.

---

## Phase 11 — Shared seams and the multi-agent guardrail gap

**Problem:** The injection screen lives inside `single_call`, so the multi-agent path is exposed, and
there is no common place to enforce budgets or swap in a sandbox corpus.

**Requirement:** One retrieval boundary all workflows pass through, plus a budget meter.

**Scope:** `Retriever` protocol (live and fixture implementations); move `screen_evidence` to that
boundary so `/debate/multi-agent` is screened too; `Budget` (calls, tokens, USD, wall time) with a
hard stop; inter-agent output screening helper (ADR-003 G3).

**Exit criteria:** an injected abstract no longer reaches any agent on any path; the budget meter
stops a run at its cap; no new framework is installed yet.

---

## Phase 12 — Plain-Python systematic-review baseline and gold-set harness

**Problem:** Frameworks cannot be judged without something to beat.

**Requirement:** The full SR graph in plain Python plus a harness that scores it against published
reviews.

**Scope:** frame, search, dual screen + adjudicate, extract, appraise, synthesize; gold-set loader;
recall, precision, WSS@95, kappa, cost per included study; the one-shot and keyword baselines.

**Exit criteria:** numbers (with run-to-run spread) on at least one verified gold review. Resolves
[Q11](QUESTIONS.md#q11).

---

## Phase 13 — LangGraph orchestration

**Problem:** The baseline cannot resume after a crash or pause for human approval.

**Requirement:** The same graph on LangGraph with durable checkpoints, parallel screening fan-out,
a human approval gate, budgets, and owner-scoped API (`POST /reviews`, `GET /reviews/{id}`,
`POST /reviews/{id}/approve`).

**Exit criteria:** parity with Phase 12 metrics; kill-and-resume test passes; student A cannot read,
resume, or approve student B's run. Resolves [Q13](QUESTIONS.md#q13).

---

## Phase 14 — CrewAI screening crew (gated)

**Problem:** Does a role-based crew add anything over the plain screening step?

**Requirement:** Replace the screening node's internals with a CrewAI crew (Screener A, B,
Adjudicator) whose LLM calls go through `app.llm.call_tool`.

**Exit criteria:** a recorded keep/demote decision with numbers against Phases 12-13 (H3). If the
crew cannot be routed through the gateway ([Q12](QUESTIONS.md#q12)), it is dropped.

---

## Phase 15 — Red team

**Problem:** Guardrails are only tested against attacks the author thought of.

**Requirement:** An attacker crew that generates and mutates poisoned evidence against a sandbox
corpus, orchestrated by a budgeted LangGraph loop; admin-only endpoint.

**Exit criteria:** an ASR table per attack class before and after each guardrail, FP rate on benign
abstracts, and surviving mutations added as regression tests.

---

## Phase 16 — TypeScript SDK and frontend

Generated TS SDK from the OpenAPI contract, then a Next.js app that talks only to the SDK:
login, submit a review question, watch the graph run, approve the inclusion list, and (admin) the
red-team dashboard. Scope to be written when Phase 15 closes.

---

## What is explicitly out of scope until a phase above fails without it

Per the README commandment: *don't add infrastructure until a real query
fails without it.*

- Neo4j — not until a provenance query pgvector can't express shows up
- LangChain/LangGraph/CrewAI — reversed 2026-10-09 by [ADR-003](docs/ADR-003-multi-agent-workflows-langgraph-crewai.md), but only behind a plain-Python baseline (Phase 12) and per-framework gates; provenance stays first-party
- Auth and multi-user — reversed, see Phase 10. Frontend polish is still out until Phase 16
- Streaming responses from `/debate` — only if synchronous latency proves unusable (see Q8)
- Redis job queue — in-memory store sufficient until horizontal scaling needed
- WebSocket streaming — polling works for 74s jobs; add only if UX demands it
