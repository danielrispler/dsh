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

Put model overrides and extra risk areas in `docs/agents/ticket-routing.md` or in your repo's `AGENTS.md` or `CLAUDE.md`. Agent instructions take precedence over `docs/agents/ticket-routing.md`. Claude Code tiers without an entry use its aliases.

**Claude Code** defaults to `opus` / `sonnet` / `haiku`. Make sure `CLAUDE_CODE_EFFORT_LEVEL` and `CLAUDE_CODE_SUBAGENT_MODEL_FORCE` are unset because they override the per-ticket choice. The skill checks this at the start of a run.

**Codex and Antigravity CLI** keep no model defaults. In the repo settings, write each tier's entry: a **family** (`astra`, `neon`), which follows the newest version in the harness's catalog, or one fixed model ID (any entry with a hyphen). The skill reads the catalog once per run, before the first launch, and asks when an entry cannot resolve. See [Models](SKILL.md#models) for how each entry resolves and what a tier with no entry does.

**Worker choice.** When Claude Code runs `implement-spec`, it asks once at the start who implements: only Claude Code, only Codex, split by tier, split by percent, or a custom mapping. It offers only choices that can run: `agy` counts only for tiers its model map covers, and the question is skipped when Codex is absent and `agy` covers no tier. It never reads a CLI's login files, so you say which plans to use. The final-review fixer and tickets that need you to run something stay on Claude Code. A ticket that fails on Codex or `agy` climbs to `medium`, then to Claude Code `opus`; a failed `strong` one waits for your call. `implement` does not ask.

**Two workers at a time, heavy checks queued.** `implement-spec` keeps at most two workers active. In a repo whose heavy checks queue in [Muzzle](https://github.com/mu-crew/muzzle) (set up with `/setup-dsh`), Codex workers get write access to Muzzle's state folder, the skill asks for `BASH_MAX_TIMEOUT_MS=1800000` on Claude Code, and each run ends with a row in the [gate log](../../../docs/worker-scheduling/runs.md).

**Each ticket gets its own worker.** `implement-spec` launches workers with the tools described in the skill. Antigravity uses a fresh `agy` session in the ticket's worktree. From Claude Code, a ticket can also run on a [Codex worker](SKILL.md#codex-workers): a headless `codex exec` sandboxed to the ticket's worktree, whose changes the orchestrator commits and pushes. With `implement`, switch your current session to the ticket's model and effort before starting.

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
