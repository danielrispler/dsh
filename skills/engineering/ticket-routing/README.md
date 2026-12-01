# ticket-routing

An add-on for ticket workflows: it gives every ticket a **route** (a difficulty tier and a reasoning effort) when the breakdown is drafted, and makes the implementer for each ticket run on the model that tier maps to. Easy tickets run on cheaper models; risky ones stay on the strongest.

It was built to sit beside [Matt Pocock's skills](https://github.com/mattpocock/skills) (`to-tickets`, `implement-spec`, `implement`) without replacing them. Keep those installed; this skill adds the route line to the tickets `to-tickets` drafts, tells `implement-spec` which model and effort to spawn each implementer with, and has `implement` check that your session's model and effort match the ticket's route before it starts. It works with any ticket skill that drafts a breakdown and spawns implementers.

On one repo over six days, **80 of 186 tickets passed on the first try on a model cheaper than Opus**, and no ticket failed a test. Details and limits are in [Status and evidence](#status-and-evidence).

## Install

```sh
npx skills add danielrispler/dsh --skill ticket-routing
```

## How it routes

- **`cheap`**: every choice settled, checkable by tests, no risk area or UI, no architecture change, about three source files at most.
- **`medium`**: well specified and outside the risk areas, but misses a `cheap` rule; or presentational UI.
- **`strong`**: touches a risk area (persistence, stored or wire types, queues, concurrency, a trust boundary, risky UI) or leaves design open.
- **`human`**: only you can do it; no implementer is spawned.

Effort is `medium`, raised to `high` only for a named risk area or an untested edge case. A failed test check is retried once, then escalated one tier up; an implementer that errors escalates at once. Each ticket closes with a `Route outcome:` line recording every attempt, so you can check how the routing performs in your repo.

The routes appear in the breakdown you approve, so you can change any of them before work starts.

## Setup

Put your tier-to-model mapping (and any extra risk areas) in your repo's `AGENTS.md` or `CLAUDE.md`.

**Claude Code** needs nothing: with no mapping it uses `opus` / `sonnet` / `haiku`. Make sure `CLAUDE_CODE_EFFORT_LEVEL` and `CLAUDE_CODE_SUBAGENT_MODEL_FORCE` are unset, since either overrides the per-ticket choice; the skill checks this at the start of a run.

**Codex** and other harnesses need the mapping. A Codex example for `AGENTS.md`:

```md
## Ticket routing

Spawn each ticket's implementer with `spawn_agent`, passing `model` from this table
and `reasoning_effort` from the ticket's route (`medium` or `high`).

| Tier   | model                       |
|--------|-----------------------------|
| strong | <YOUR-STRONGEST-CODEX-MODEL> |
| medium | <YOUR-MID-TIER-CODEX-MODEL>  |
| cheap  | <YOUR-FASTEST-CODEX-MODEL>   |

`spawn_agent` accepts `reasoning_effort` even where its tool schema does not list it
(openai/codex#26948): pass it anyway.
```

Replace the placeholders with model names your Codex install offers.

**Routing needs subagents.** The model can only change between tickets when each ticket runs in its own spawned subagent (`implement-spec` does this; in Codex, `spawn_agent` per ticket). With `implement`, one ticket runs in your own session, so switch its model and effort to the route's before starting. A run that works through tickets one after another in a single session stays on one model, and the routes are then only labels.

## Status and evidence

From one repo over six days (186 routed tickets; `strong` and `medium` on Claude Code, `cheap` on OpenCode):

| First tier | Tickets | Passed first try | Escalated |
|---|---|---|---|
| `strong` (opus) | 92 | 92 | 0 |
| `medium` (sonnet) | 73 | 73 | 0 |
| `cheap` (free OpenCode models) | 21 | 7 | 14, all passed after escalating to `medium` |

No attempt failed a test; every `cheap` failure was a tool error or a silent worker, mostly from free-tier limits.

`cheap` on Haiku, a later trial: 9 of those `cheap` tickets re-run on Haiku at effort `medium`, each from the commit its original implementer started from, then graded with the original fix's tests:

| Tickets | Passed | Failed |
|---|---|---|
| 6 that failed on free models, 3 that passed | 8 | 1 |

The failure passed its own check but missed a case its ticket stated, so escalation could not catch it. It had been routed `cheap · effort high` for exactly that kind of subtle case; under today's rules, a route that needs effort `high` is not `cheap`, so it would run on `medium`.

Limits, plainly:

- **`cheap` on Haiku rests on 9 re-run tickets**, not a live run. Escalation catches a `cheap` worker that errors or fails a test, not one that passes its tests while missing a criterion; that is the final review's job.
- **`strong` was never tried on a cheaper model**, so this does not show that every `strong` route needed one.
- **No cost comparison.** This shows the routed models handled their tickets, not how much routing saves against running everything on one model.
