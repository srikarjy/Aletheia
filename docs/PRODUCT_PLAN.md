# Product plan

## Who it is for (a guess until users confirm it)
A graduate student or biotech analyst who needs to know whether a claim is backed by published
literature, and to see which paper backs each point.

## The one job
Paste a claim. Get a verdict, or "not enough evidence", with citations you can open.

Not for clinical or medical decisions.

## Milestones
Each one ends with something you can check.

| # | Milestone | Done when | Status |
|---|---|---|---|
| 1 | Safe to expose | Daily limits, no verdict without evidence, role checks on every paid route | Built in this branch |
| 2 | One clean workflow | Web app: sign in, claim, answer, clickable PubMed links, clear limit and error messages | Next |
| 3 | Real sign-in | Invited users sign in without the development login | Not started |
| 4 | Hosted | Public URL, database, secrets set, spend limit set with the model provider, backups | Not started |
| 5 | Know when it breaks | Error tracking and an uptime check | Not started |
| 6 | Five users | Five people check their own claims; notes in USER_FEEDBACK.md | Not started |
| 7 | Evidence it works | Citation support measured on labelled claims, repeated runs | Needs API credit |

Then decide from what users said: full text, saved history, export, or something else.

## Not doing until a user asks
More agent frameworks, new side modules, a knowledge graph.

## Money
Model calls cost money on every run, and hosting may too. Check current pricing before
choosing a host. Set a spend limit with the model provider before inviting anyone.

## Limits (milestone 1)
`DAILY_RUNS_PER_USER` (default 20) and `DAILY_RUNS_TOTAL` (default 100), reset at 00:00 UTC.
Set 0 to stop new runs. They count runs, not dollars. Admin batch routes are not limited.
