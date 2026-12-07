---
name: ticket-routing
description: Route each ticket to a model tier and effort, so easy tickets run on cheaper models. Use when drafting tickets from a spec (`to-tickets`), and when spawning an implementer for a ticket (`implement-spec`, `implement`).
---

# Ticket routing

Every ticket carries a **route**: a tier, an effort and a one-line reason. Drafting a breakdown writes the route; spawning an implementer obeys it. Where an installed ticket skill and this one differ on routing or risk isolation, follow this one.

Read repo settings in `AGENTS.md` or `CLAUDE.md` and in `docs/agents/ticket-routing.md` when it exists. Combine extra risk areas from both sources.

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

For the active harness and ticket tier, use the first model set in `AGENTS.md` or `CLAUDE.md`, then `docs/agents/ticket-routing.md`, then the harness default below. Resolve each tier independently so a partial repo mapping inherits defaults for other tiers.

If the tier has no model or the selected model is unavailable, ask the user once for a model for that harness and tier. Wait for their answer before starting the attempt, and suggest recording the choice in the repo settings. Only the user moves a model between tiers.

## Drafting a breakdown

1. Route every ticket by the tier and effort rules, with a reason that names what decided it (the risk area, the open choice, the file count).
2. **Risk isolation.** When a small part of a ticket carries all its risk (a stored type, the wire fields) and the rest is routine, cut that part into its own `strong` ticket that the rest is blocked by, so the rest routes lower. Cut only when the rest is about three source files or more and each ticket stays verifiable by its own tests; otherwise keep one ticket at the higher tier.
3. Show each ticket's route in the breakdown, so the user approves routes with the ticket list.

Done when every ticket has a well-formed route line the user has seen.

## Launching implementers

Launch a fresh worker with its own model and effort for each ticket, even for a linear chain.

1. **Start of a run.** Run the harness section's pre-run check, when it has one. When Claude Code orchestrates, then ask the [worker choice](#on-claude-code-with-codex-workers) before any worker launches.
2. **At spawn time.** Re-read the ticket and re-check its route by the rules above. When the ticket grew, raise its tier and say why in the run's report; only the user lowers a tier. Read a missing or malformed route as `strong · effort high`; a `human` route is well-formed.
3. **Launch** the implementer using the harness instructions below. Pass the tier's model and the route's effort on every call, including retries and escalations. The implementer that fixes a final code review's findings runs `strong · effort high`.
4. **Escalation.** On a red check, resume the same implementer once with the check's failing tail (or launch a fresh one on the same tier when the harness cannot resume). A second red check, or an implementer that ends with an error, escalates the ticket one tier up at the same effort. Resolve the next model before discarding the previous worktree and branch and launching a fresh worker. If a `strong` ticket fails, report it to the user. Under a worker choice, escalation can cross harnesses: see [Escalation across harnesses](#on-claude-code-with-codex-workers).
5. **Route outcome.** In each ticket's closing comment (or the PR body when no issue closes), add one line starting exactly `Route outcome:`: each attempt's tier·effort and candidate (`<harness>/<model>`), then its result (`pass`, `red`, `error`, or a Codex worker's `silent` or `limit`), joined by `→`. For example `Route outcome: cheap·medium codex/gpt-6-luna → red,red → medium·medium claude/sonnet → pass`. These lines are the evidence for retuning the rules.

## Working a ticket in the current session

When working a ticket in the current session (`implement`), state the ticket's route and the model and effort it maps to before starting. If they differ from the session settings, ask the user to switch (on Claude Code, `/model` and `/effort`) and wait. Keep any retries in this session and add the `Route outcome:` line with the session's model.

## On Claude Code

- **Default models** by tier:

  | Tier | Model |
  |------|-------|
  | `strong` | `opus` |
  | `medium` | `sonnet` |
  | `cheap` | `haiku` |

- **Pre-run check.** Run `printenv CLAUDE_CODE_EFFORT_LEVEL CLAUDE_CODE_SUBAGENT_MODEL_FORCE`. When it prints anything, stop and ask the user to unset it: the first beats every per-call effort, the second every per-call model.
- **Spawning.** Use an Agent call with `model` and `effort` set and without `subagent_type: "fork"`: a fork ignores a per-call model and effort.

## On Claude Code, with Codex workers

When Claude Code orchestrates, the user picks each run's worker harness, and a ticket whose worker is Codex runs headless with `codex exec`, its model from the [Codex table](#on-codex). `/implement` never asks: it works in the current session.

- **Worker choice.** Check which of `codex`, `agy` and `opencode` are installed with `command -v`. Ask one question, offering only the presets whose CLIs are installed (none, when only Claude Code is): only Claude Code, only Codex, split by tier, split by percent, custom. Resolve the answer to a tier → harness map, then each tier's model by [Models](#models) for its harness.
  - Only Claude Code: every tier on Claude.
  - Only Codex: every tier on Codex, `strong` on Codex's `strong` model.
  - Split by tier: `strong` on Claude, `medium` and `cheap` on Codex.
  - Split by percent: ask the share (25, 50, 75 or a typed number). Sort the tickets `cheap`, `medium`, `strong`, ties in ticket order. The first `ceil(tickets × share)` go to Codex, the rest to Claude.
  - Custom: take a typed tier → harness mapping, such as "cheap agy, rest cc". Refuse a harness that is not installed, naming the installed ones, and ask again.
  - Whatever the choice, Claude workers run the final-review fixer and any ticket whose brief names a real-agent trial or a command the user must run.
  - State the choice and each tier's model in the run's report.
- **Escalation across harnesses.** A ticket that fails on its last Codex tier goes to Claude `opus`. Under only Codex, a failed `strong` ticket stops: ask the user whether to hand it to Claude `opus` or move it to a follow-up.
- **Launch** a background shell task from the ticket's worktree, with the events and last-message files outside the worktree so they stay out of its diff:
  ```sh
  codex exec -C <worktree> -m <model> -c model_reasoning_effort=<effort> -s workspace-write -c sandbox_workspace_write.network_access=true --json -o <last-message file> "<brief>" > <events file>
  ```
  The worker can write only inside the worktree and the temp dirs (`/tmp`, `$TMPDIR`), read any file, and reach the network. `.git` stays read-only, so it cannot commit.
- **Brief.** The brief a Claude implementer gets, plus: "Leave your changes uncommitted. Do not push or run `gh`." The orchestrator does every commit, push and merge.
- **Result.** When the task exits, the worker's final reply is in the last-message file. Run the ticket's checks in the worktree; on green, review `git status` and commit the worker's changes. A non-zero exit or a `turn.failed` event is `error`, unless it is `limit`.
- **Retry.** The session id is the `thread_id` of the first event, `{"type":"thread.started","thread_id":"<session id>"}`. Resume it from the same worktree with every launch option repeated (options before `resume` set the resumed session's sandbox) and the failing check's tail in place of the brief:
  ```sh
  codex exec -C <worktree> -m <model> -c model_reasoning_effort=<effort> -s workspace-write -c sandbox_workspace_write.network_access=true --json -o <last-message file> resume <session id> "<failing tail>" > <events file>
  ```
- **`silent`.** The events file has not grown for 15 minutes. Kill the worker and escalate as for `error`.
- **`limit`.** A `turn.failed` or `error` event, or the last message, says Codex's usage limit is reached. Stop the run, launch no more workers, and ask the user how to go on before spending Claude usage on the ticket.
- **Credentials.** Learn which plans and quota the user has by asking. Never read any CLI's login or credential files.

## On Codex

- **Default models** by tier:

  | Tier | Model |
  |------|-------|
  | `strong` | `gpt-6.2-astra` |
  | `medium` | `gpt-6.2-sol` |
  | `cheap` | `gpt-6-luna` |
- **Spawning.** Use `spawn_agent`, passing `model` and `reasoning_effort` from the route. Pass `reasoning_effort` even when the tool schema does not list it: `spawn_agent` accepts it (openai/codex#26948).

## On Antigravity CLI (`agy`)

- **Default model.** `cheap` uses `gemini-4-hydrogen-medium`. Set `medium` and `strong` in the repo settings. Use `agy models` to check the available model IDs.
- **Launching.** From the ticket's worktree, run `agy --print "<ticket prompt>" --model "<model>" --effort "<effort>" --output-format json`. Save the `conversation_id` from the result. To retry the same worker, run from the same worktree with the failing check output and add `--conversation "<conversation_id>"`. [Antigravity CLI headless mode](https://antigravity.google/docs/cli/headless/)
