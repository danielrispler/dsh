---
name: ticket-routing
description: Route each ticket to a model tier and effort, so easy tickets run on cheaper models. Use when drafting tickets from a spec (`to-tickets`), and when spawning an implementer for a ticket (`implement-spec`, `implement`).
---

# Ticket routing

Every ticket carries a **route**: a tier, an effort and a one-line reason. Drafting a breakdown writes the route; spawning an implementer obeys it. Where an installed ticket skill and this one differ on routing or risk isolation, follow this one.

Repo settings (the tier-to-model mapping, extra risk areas) live in the repo's `AGENTS.md` or `CLAUDE.md`; also read `docs/agents/ticket-routing.md` when it exists. When both set a mapping, `AGENTS.md`/`CLAUDE.md` wins; risk areas from both apply.

## Terms

- **Route**: a line in a `## Route` section of the ticket body (or the body's last line when the template has no place for it):
  `- **Route:** <tier> · effort <medium|high> — <reason>`
  For example `- **Route:** cheap · effort medium — renames one field in three tests, no stored type`.
- **Tier**: `strong`, `medium` or `cheap`, named for the ticket's difficulty, never for a model.
- **Risk area**: persistence (changing a stored shape, a lock or the write rules; saving through an existing store's interface is not), stored or wire types, queues, concurrency, a trust boundary, risky UI (how the page redraws, layout switching, event-handler lifetimes), and any area the repo settings add.
- **Presentational UI**: every other UI change: copy, CSS, labels, placement, a new control over existing state.

## Tier

A ticket is `cheap` only when all five hold:

1. The spec or ticket settles every choice.
2. Its acceptance criteria are checkable by existing tests, or by new tests whose shape the ticket states.
3. It touches no risk area and no UI.
4. It changes no architecture: no new module boundary, no public interface other code depends on.
5. It edits about three source files at most, not counting tests and docs.

A well-specified ticket outside the risk areas that misses another rule is `medium`; presentational UI is `medium`. A ticket in a risk area, or with any design left open, is `strong`. File count and a new module raise the tier, never the effort.

A ticket only the user can do (a hand check, labelling) routes `- **Route:** human — <reason>`. Label it with the tracker's label for human work (such as `ready-for-human`) in place of `ready-for-agent`. No implementer is spawned for it: hand it to the user, and its dependents wait until the user reports it done.

## Effort

Effort is `medium` on every tier. It is `high` only when the reason names a risk area or an edge case the stated tests cannot check, so a `cheap` route is always `effort medium`. Effort is never `low`: every worker must still read the repo's `AGENTS.md`/`CLAUDE.md` rules.

## Models

Each tier maps to one model, set in the repo settings. With no mapping there, use the harness section below when it covers your harness; otherwise ask the user once for the mapping and suggest they add it to `AGENTS.md`. Only the user moves a model between tiers.

## Drafting a breakdown

1. Route every ticket by the tier and effort rules, with a reason that names what decided it (the risk area, the open choice, the file count).
2. **Risk isolation.** When a small part of a ticket carries all its risk (a stored type, the wire fields) and the rest is routine, cut that part into its own `strong` ticket that the rest is blocked by, so the rest routes lower. Cut only when the rest is about three source files or more and each ticket stays verifiable by its own tests; otherwise keep one ticket at the higher tier.
3. Show each ticket's route in the breakdown, so the user approves routes with the ticket list.

Done when every ticket has a well-formed route line the user has seen.

## Spawning implementers

Routing works only when each ticket gets its own implementer subagent, spawned with its own model and effort: a run that works tickets one after another in its own session keeps one model throughout. Spawn per ticket, even for a linear chain.

1. **Start of a run.** Run the harness section's pre-run check, when it has one.
2. **At spawn time.** Re-read the ticket and re-check its route by the rules above. When the ticket grew, raise its tier and say why in the run's report; only the user lowers a tier. Read a missing or malformed route as `strong · effort high`; a `human` route is well-formed.
3. **Spawn** every implementer as a fresh subagent by the harness section's spawning rule, passing the tier's model and the route's effort on every call, retries and escalations included. The implementer that fixes a final code review's findings runs `strong · effort high`.
4. **Escalation.** On a red check, resume the same implementer once with the check's failing tail (or spawn a fresh one on the same tier when the harness cannot resume). A second red check, or an implementer that ends with an error, escalates the ticket one tier up at the same effort: discard its worktree and branch, and spawn the next tier's implementer fresh. A `strong` ticket has no tier above it: report it to the user.
5. **Route outcome.** In each ticket's closing comment (or the PR body when no issue closes), add one line starting exactly `Route outcome:`: each attempt's tier·effort and model, then its result (`pass`, `red`, `error`), joined by `→`. For example `Route outcome: cheap·medium haiku → red,red → medium·medium sonnet → pass`. These lines are the evidence for retuning the rules.

## Working a ticket in the current session

When a ticket is worked in this session rather than by a spawned implementer (`implement`), the session cannot change its own model or effort. Before starting, state the ticket's route and the model and effort it maps to. When the session's differ, ask the user to switch (on Claude Code, `/model` and `/effort`) and wait. There is no escalation; still add the `Route outcome:` line with the session's model.

## On Claude Code

- **Default models**, when the repo settings set none:

  | Tier | Model |
  |------|-------|
  | `strong` | `opus` |
  | `medium` | `sonnet` |
  | `cheap` | `haiku` |

- **Pre-run check.** Run `printenv CLAUDE_CODE_EFFORT_LEVEL CLAUDE_CODE_SUBAGENT_MODEL_FORCE`. When it prints anything, stop and ask the user to unset it: the first beats every per-call effort, the second every per-call model.
- **Spawning.** Use an Agent call with `model` and `effort` set and without `subagent_type: "fork"`: a fork ignores a per-call model and effort.

## On Codex

- **Default models** by tier:

  | Tier | Model |
  |------|-------|
  | `strong` | `gpt-6.2-astra` |
  | `medium` | `gpt-6.2-sol` |
  | `cheap` | `gpt-6-luna` |
- **Spawning.** Use `spawn_agent`, passing `model` and `reasoning_effort` from the route. Pass `reasoning_effort` even when the tool schema does not list it: `spawn_agent` accepts it (openai/codex#26948).
