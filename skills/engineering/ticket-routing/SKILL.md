---
name: ticket-routing
description: Route each ticket to a model tier and effort, so easy tickets run on cheaper models. Use when drafting tickets from a spec (`to-tickets`), and when spawning an implementer for a ticket (`implement-spec`, `implement`).
---

# Ticket routing

Every ticket carries a **route**: a tier, an effort and a one-line reason. Drafting a breakdown writes the route; spawning an implementer obeys it. Where an installed ticket skill and this one differ on routing, risk isolation or how many workers run at once, follow this one.

Read repo settings in `AGENTS.md` or `CLAUDE.md` and in `docs/agents/ticket-routing.md` when it exists. Combine extra risk areas from both sources.

## Terms

- **Route**: a line in a `## Route` section of the ticket body (or the body's last line when the template has no place for it):
  `- **Route:** <tier> · effort <medium|high> — <reason>`
  For example `- **Route:** cheap · effort medium — renames one field in three tests, no stored type`.
- **Tier**: `strong`, `medium` or `cheap`, named for the ticket's difficulty, never for a model.
- **Harness**: the agent CLI that runs an implementer: `claude`, `codex` or `agy`.
- **Family**: a line of models whose newer versions replace the older ones, such as `astra` or `neon`.
- **Model map**: for one harness, what each tier uses, as the repo settings record it: a family, which follows its newest version, or one fixed model.
- **Catalog**: the list of models a harness itself reports as available.
- **Candidate**: the harness and model of one attempt, written `<harness>/<model>`.
- **Risk area**: persistence (changing a stored shape, a lock or the write rules; saving through an existing store's interface is not), stored or wire types, queues, concurrency, a trust boundary, risky UI (how the page redraws, layout switching, event-handler lifetimes), and any area the repo settings add.
- **Presentational UI**: every other UI change: copy, CSS, labels, placement, a new control over existing state.

## Tier

A ticket is `cheap` only when all five hold:

1. The spec or ticket settles every choice.
2. Its acceptance criteria are checkable by existing tests, or by new tests whose shape the ticket states.
3. It touches no risk area and no UI.
4. It changes no architecture: no new module boundary, no public interface other code depends on.
5. It edits about three source files at most, not counting tests and docs.

A well-specified ticket outside the risk areas that misses another rule is `medium`; presentational UI is `medium`. A ticket in a risk area, or with any design left open, is `strong`. File count and a new module can lift `cheap` to `medium`, never to `strong`, and never raise the effort. Complexity, centrality and edge cases alone never make a ticket `strong`: a well-specified ticket outside the risk areas is `medium`, with `effort high` only when its stated tests cannot catch an edge case.

A ticket only the user can do (a hand check, labelling) routes `- **Route:** human — <reason>`. Label it with the tracker's label for human work (such as `ready-for-human`) in place of `ready-for-agent`. No implementer is spawned for it: hand it to the user, and its dependents wait until the user reports it done.

## Effort

Effort is `medium` on every tier. It is `high` only when the reason names a risk area or an edge case the stated tests cannot check, so a `cheap` route is always `effort medium`. Effort is never `low`: every worker must still read the repo's `AGENTS.md`/`CLAUDE.md` rules.

## Models

Read each tier's entry from the first source that sets it: `AGENTS.md` or `CLAUDE.md`, then `docs/agents/ticket-routing.md`. Resolve each tier on its own, so a partial model map leaves the other tiers unset.

- **Claude Code** passes its entries as written. An unset tier uses the alias in [On Claude Code](#on-claude-code).
- **Codex and `agy`** keep no defaults. The entry's form decides what it is, with no catalog needed: an entry with no hyphen is a family, any other entry is a fixed model.

A fixed model counts as in the catalog at any `visibility`. The `list` and `upgrade` filters below apply only to resolving families.

### Resolving a family

Both catalogs come from a command run outside the sandbox: `codex debug models` (JSON) and `agy models` (one `<id>` and display name per line, tab-separated; `agy` needs a local port and writes logs under `~/.gemini`). A family resolves to its newest match, found on the ID's own parts, never by substring:

- **Codex.** Matches are the models with `visibility` `list` and `upgrade` null whose `slug` ends in `-<family>`, so `<family>` matches `gpt-<version>-<family>` and `gpt-<family>`, not `gpt-<version>-<family>-<suffix>`.
- **`agy`.** Matches are the IDs `gemini-<family>-<effort>` and `gemini-<version>-<family>-<effort>`, with `<effort>` the route's effort and `<version>` a number. `<family>` never matches an ID that does not end in the effort.
- **Newest.** Compare versions as dot-separated numbers: `6` equals `6.0`, `6.10` is newer than `6.2`. A family whose IDs carry no version has one match.
- No match, a tie for newest, or matches that mix versioned and unversioned IDs: ask.

A fixed `agy` entry may contain `<effort>`, filled in from the route before the lookup, so one entry follows each ticket's effort. An entry without it is used as written, with `--effort` set to the effort its ID ends in, so the ID and the flag agree.

### Checking the model map

Once per run, before the first launch, resolve every Codex and `agy` entry the run needs. Run it after the [worker choice](#worker-choice) in `implement-spec`, before starting in `implement`, and before the first `spawn_agent` when Codex spawns the implementers. Check each harness the run uses, and on it only the tiers its tickets are assigned or can escalate to and, for `agy`, only the efforts those tickets route to. Read each catalog once; that read serves the whole run, including routes changed at spawn time. Done when every checked entry resolved to a model ID or was answered by the user.

For each checked tier:

- **No entry.** Codex: ask, suggesting a family. `agy`: run the tier on Claude Code at that tier, with no question, including a tier an `agy` ticket escalates to.
- **Fixed model in the catalog:** use it. On Codex with `upgrade` set, ask whether to keep it or use `upgrade.model`, giving `retirement_at` when it is set.
- **Fixed model not in the catalog:** ask.
- **Family:** resolve it, or ask when it has no match or a tie.
- **Catalog command fails:** use fixed models as saved, and treat a refused launch by the rule below. Ask about each family entry, for a concrete model ID.

### Asking

Ask one question per harness and tier, and use the answer for this run only. When the catalog was read, suggest a family (Codex: `astra` for `strong`, `sol` for `medium`, `luna` for `cheap`; `agy`, only for an existing entry that failed: `neon`, `carbon`, `helium`), resolve a family answer against that catalog, and print the line to add to the model map so the user can save it. When the catalog could not be read, ask for a concrete model ID, suggest no family and print no line. Never edit the settings mid-run. Only the user moves a model between tiers.

When a launch is refused because the model is unavailable, ask once for a model for that harness and tier before the next attempt, by the same rules.

## Drafting a breakdown

1. Route every ticket by the tier and effort rules, with a reason that names what decided it (the risk area, the open choice, the file count). Before showing the breakdown, check every `strong` reason: it must name a risk area the ticket really touches (verify a claimed stored shape against the code) or the design choice it leaves open. If it names neither, route the ticket `medium`.
2. **Risk isolation.** When a small part of a ticket carries all its risk (a stored type, the wire fields) and the rest is routine, cut that part into its own `strong` ticket that the rest is blocked by, so the rest routes lower. Cut only when the rest is about three source files or more and each ticket stays verifiable by its own tests; otherwise keep one ticket at the higher tier.
3. Show each ticket's route in the breakdown, so the user approves routes with the ticket list.

Done when every ticket has a well-formed route line the user has seen.

## Launching implementers

Launch a fresh worker with its own model and effort for each ticket, even for a linear chain.

1. **Start of a run.** Run the harness section's pre-run check, when it has one, and the [heavy gates](#heavy-gates) check. When Claude Code orchestrates, then make the [worker choice](#worker-choice). Then [check the model map](#checking-the-model-map). Then state in the run's report the worker choice (`only Claude Code` when no worker harness can run) and each harness's resolved model ID per tier (for `agy`, one per effort used). Note the run's start time. Only then launch the first worker. Keep at most **2** workers active at once; launch the next eligible ticket when one finishes.
2. **At spawn time.** Re-read the ticket and re-check its route by the rules above. When the ticket grew, raise its tier and say why in the run's report; only the user lowers a tier. Read a missing or malformed route as `strong · effort high`; a `human` route is well-formed.
3. **Launch** the implementer using the harness instructions below. Pass the tier's model and the route's effort on every call, including retries and escalations. The implementer that fixes a final code review's findings runs `strong · effort high`.
4. **Escalation.** On a red check, resume the same implementer once with the check's failing tail (or launch a fresh one on the same tier when the harness cannot resume). A second red check, or an implementer that ends with an error, escalates the ticket one tier up at the same effort. Resolve the next model by [Models](#models) before discarding the previous worktree and branch and launching a fresh worker. If a `strong` ticket fails, report it to the user. A ticket on Codex or `agy` escalates by [Escalation across harnesses](#escalation-across-harnesses).
5. **Route outcome.** In each ticket's closing comment (or the PR body when no issue closes), add one line starting exactly `Route outcome:`: each attempt's tier·effort and candidate (`<harness>/<resolved model ID>`, never the family), then its result (`pass`, `red`, `error`, or a Codex worker's `silent` or `limit`), joined by `→`. For example `Route outcome: cheap·medium codex/gpt-<version>-luna → red,red → medium·medium codex/gpt-<version>-sol → pass`. These lines are the evidence for retuning the rules.
6. **Gate log.** At the end of a run in a repo with [heavy gates](#heavy-gates) that had two workers active at once, add its row to the gate log.

## Heavy gates

A repo can send its heavy checks (a full build and test, a browser suite) through [Muzzle](https://github.com/mu-crew/muzzle)'s queue, which every repo and session on the machine shares: its gate scripts queue themselves when `muzzle` is on `PATH` (`setup-dsh` section G), and its `AGENTS.md` says so. The rest of this section applies only when `command -v muzzle` prints a path and `AGENTS.md` names `muzzle`.

- **Check.** A gate can wait 600 s in the queue and then run 900 s. On Claude Code, run `printenv BASH_MAX_TIMEOUT_MS`; when it prints nothing or less than `1800000`, ask the user to set `BASH_MAX_TIMEOUT_MS` to `1800000` in their Claude Code settings' `env`, and launch no worker until it is set or the user says to go on.
- **Brief.** Tell every worker: run a gate as a background task and wait for it to exit, or in the foreground with a 1,800,000 ms timeout; never wrap it in `timeout`. A muzzle exit 75 means the queue was full for 600 s and nothing ran: retry once, then report it.
- **Sandbox.** On Claude Code, the orchestrator and every worker run gates with the Bash sandbox disabled (`dangerouslyDisableSandbox: true`); say so in the brief. That sandbox hides other processes, so a sandboxed `muzzle run` takes the other waiters for dead and deletes their tickets. Codex's sandbox does not, so Codex workers keep running gates through Muzzle. A gate that stops with `state.lock: Operation not permitted` (also exit 125) was run inside the sandbox and changed nothing: rerun it with the sandbox disabled, and never add Muzzle's folder to `sandbox.filesystem.allowWrite`.
- **Vanished tickets.** `muzzle: ticket <n> vanished from the queue` (exit 125) means nothing ran and a sandboxed Claude Code gate is probably in the queue. Find that gate and rerun it outside the sandbox, retry the vanished one once, then report it. Never answer by taking workers out of Muzzle: their builds then run on top of its slots.
- **Codex.** Muzzle keeps its queue in `$XDG_STATE_HOME/muzzle`, else `~/.local/state/muzzle`. Add `--add-dir <that folder, absolute>` to both [Codex worker](#codex-workers) commands, before `resume`; without it every gate fails on the state lock. A gate writes no events while it waits or runs, so a Codex worker is `silent` only after 30 minutes, not 15.
- **Gate log.** Run `muzzle report --since <run start, ISO 8601 UTC> --by repo`. Add one row to `docs/worker-scheduling/runs.md` in the dsh checkout this skill is linked from (resolve this file's real path; that checkout's root is three folders up), or, when there is none, give the row in the run's report. The row holds the date, the most workers active at once, each rule's run count, wait p50/p90 and run p50/p90, any muzzle exit 75 or 125, any `muzzle is not on PATH` line or gate run outside the queue, and a note when the machine felt slow. `muzzle report` never shows exits 75 and 125: count them from the workers' output. dsh is public: write no repo name, path, ticket number or title.

## Working a ticket in the current session

When working a ticket in the current session (`implement`), [check the model map](#checking-the-model-map) for the session's harness, then state the ticket's route and the model ID and effort it maps to before starting. If they differ from the session settings, ask the user to switch (on Claude Code, `/model` and `/effort`) and wait. Keep any retries in this session and add the `Route outcome:` line with the session's resolved model ID.

## On Claude Code

- **Default models** by tier:

  | Tier | Model |
  |------|-------|
  | `strong` | `opus` |
  | `medium` | `sonnet` |
  | `cheap` | `haiku` |

- **Pre-run check.** Run `printenv CLAUDE_CODE_EFFORT_LEVEL CLAUDE_CODE_SUBAGENT_MODEL_FORCE`. When it prints anything, stop and ask the user to unset it: the first beats every per-call effort, the second every per-call model.
- **Spawning.** Use an Agent call with `model` and `effort` set and without `subagent_type: "fork"`: a fork ignores a per-call model and effort.

## On Claude Code, with Codex or agy workers

### Worker choice

Check which of `codex` and `agy` are installed with `command -v`. `agy` **covers** a tier when its model map has an entry for it. When neither is installed, or Codex is not installed and `agy` covers no tier, run every ticket on Claude Code without asking. Otherwise ask one question, offering only the choices that can run: Only Claude Code always, the Codex presets when Codex is installed, and Custom when Codex is installed or `agy` covers a tier.

- Only Claude Code: every tier on Claude Code.
- Only Codex: every tier on Codex.
- Split by tier: `strong` on Claude Code, `medium` and `cheap` on Codex.
- Split by percent: ask the share (25, 50, 75 or a typed number). Sort the tickets `cheap`, `medium`, `strong`, ties in ticket order. The first `ceil(tickets × share)` go to Codex, the rest to Claude Code.
- Custom: take a typed tier → harness mapping, such as "cheap agy, rest claude". Accept only `claude`, `codex` when installed, and `agy` for the tiers it covers; refuse any other mapping, naming the accepted ones, and ask again.

Whatever the choice, Claude Code runs the final-review fixer, and runs at its tier any ticket whose brief names a real-agent trial or a command the user must run. Launch Codex workers by [Codex workers](#codex-workers) and `agy` workers by [On Antigravity CLI](#on-antigravity-cli-agy). Learn which plans and quota the user has by asking. Never read any CLI's login or credential files.

### Escalation across harnesses

A failed attempt on Codex or `agy` moves the ticket by its own tier: `cheap` → `medium` on the same harness (an `agy` tier with no entry follows [Checking the model map](#checking-the-model-map)); `medium` or `strong` → Claude Code `opus`. Under only Codex, a failed `strong` ticket instead stops: ask the user whether to hand it to Claude Code `opus` or move it to a follow-up.

### Codex workers

- **Launch.** Confirm the ticket's worktree is on the integration branch tip. Write the brief to a file, then launch a background shell task from the worktree, with the brief, events and last-message files outside the worktree so they stay out of its diff:
  ```sh
  codex exec -C <worktree> -m <model> -c model_reasoning_effort=<effort> -s workspace-write -c sandbox_workspace_write.network_access=true --json -o <last-message file> - < <brief file> > <events file>
  ```
  The worker can write only inside the worktree and the temp dirs (`/tmp`, `$TMPDIR`), read any file, and reach the network. `.git` stays read-only, so it cannot commit.
- **Brief.** The brief a Claude Code implementer gets, with the ticket's body, acceptance criteria and spec path written in, since the worker cannot read the tracker. Drop its git steps (checking the worktree's base, merging the integration branch tip), and replace calling the Skill tool with `tdd` by reading and following the installed `tdd` skill's `SKILL.md`. Add: "Leave your changes uncommitted. Do not push or run `gh`."
- **Result.** When the task exits, classify it first: `silent` or `limit` by the bullets below; a launch refused because the model is unavailable follows [Models](#models), not escalation; any other non-zero exit or `turn.failed` event is `error`. Only after a successful turn, read the worker's final reply in the last-message file and run the ticket's checks in the worktree; on green, review `git status`, commit the worker's changes and merge the integration branch tip in.
- **Retry.** The session id is the `thread_id` of the first event, `{"type":"thread.started","thread_id":"<session id>"}`. Resume it from the same worktree with every launch option repeated (options before `resume` set the resumed session's sandbox) and the failing check's tail in place of the brief:
  ```sh
  codex exec -C <worktree> -m <model> -c model_reasoning_effort=<effort> -s workspace-write -c sandbox_workspace_write.network_access=true --json -o <last-message file> resume <session id> - < <tail file> > <events file>
  ```
- **`silent`.** The events file has not grown for 15 minutes (30 in a repo with [heavy gates](#heavy-gates)). Kill the worker and escalate as for `error`.
- **`limit`.** A `turn.failed` or `error` event, or the last message, says Codex's usage limit is reached. Launch no more workers, let running ones finish and take their results, then ask the user how to go on before spending Claude Code usage on the ticket.

## On Codex

- **Models.** Before the first `spawn_agent`, [check the model map](#checking-the-model-map).
- **Spawning.** Use `spawn_agent`, passing `model` and `reasoning_effort` from the route. Pass `reasoning_effort` even when the tool schema does not list it: `spawn_agent` accepts it (openai/codex#26948).

## On Antigravity CLI (`agy`)

- **Models.** A tier with no entry follows [Checking the model map](#checking-the-model-map). The `--model` and `--effort` values come from [Models](#models): an ID's effort and `--effort` always agree.
- **Launching.** From the ticket's worktree, run `agy --print "<ticket prompt>" --model "<model>" --effort "<effort>" --output-format json`. Save the `conversation_id` from the result. To retry the same worker, run from the same worktree with the failing check output and add `--conversation "<conversation_id>"`. [Antigravity CLI headless mode](https://antigravity.google/docs/cli/headless/)
