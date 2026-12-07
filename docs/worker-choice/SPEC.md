# Worker choice: pick who implements a spec at the start of each run

## Problem Statement

I pay for both a Claude Code plan and a Codex plan. Codex is a good implementer but a poor orchestrator. Claude Code orchestrates well, but a large spec run on Claude workers uses up my Claude usage. Today `/implement-spec` run from Claude Code can only launch Claude subagents: the routing skill keys how workers are launched to the harness that runs the orchestration, so my Codex plan sits idle while my Claude usage drains. Which plans I have, and how much of each is left, changes from week to week, so a fixed per-repo mapping would be wrong half the time.

## Solution

Claude Code always orchestrates. At the start of every `/implement-spec` run, before any worker launches, the orchestrator asks one question: who implements this spec's tickets. The options are only Claude Code, only Codex, a split (by tier or by percent), or a custom mapping. It offers only CLIs installed on the machine. Codex workers run headless through `codex exec` in the ticket's worktree, sandboxed to that worktree; Claude still pushes, merges, reviews and fixes the final review's findings. A ticket that fails on Codex escalates to Claude Opus, and a run that hits Codex's usage limit stops and asks before spending Claude usage.

## User Stories

1. As a developer with a Codex plan, I want `/implement-spec` in Claude Code to launch Codex implementers, so that my Codex plan does work my Claude plan would otherwise pay for.
2. As a developer, I want to be asked once at the start of each run who implements, so that the choice matches the plans and usage I have that day.
3. As a developer, I want the question asked before any worker launches, so that no ticket starts on a worker I did not choose.
4. As a developer, I want an "only Claude Code" option, so that I can run exactly as today when my Codex usage is out.
5. As a developer, I want an "only Codex" option, so that I can save the most Claude usage on a spec I trust Codex with.
6. As a developer choosing only Codex, I want strong tickets to go to Codex's strongest model, so that hard tickets still get the best Codex has.
7. As a developer choosing only Codex, I want the fixer of the final review's findings to stay on Claude, so that a second model looks over Codex's work.
8. As a developer choosing only Codex, I want a strong ticket that fails on Codex to stop and ask me whether to hand it to Claude Opus or move it to a follow-up, so that I decide when Claude usage is spent on it.
9. As a developer, I want a "split by tier" option that puts strong tickets on Claude Opus and medium and cheap tickets on Codex, so that Claude does the hard work and Codex the rest.
10. As a developer, I want the tier split to be one fixed mapping, so that the question stays a single choice.
11. As a developer, I want a "split by percent" option, so that I can hand Codex a share of the tickets that fits my usage.
12. As a developer choosing a percent split, I want a second question asking the share (25, 50, 75 or a number I type), so that I set it per run.
13. As a developer choosing a percent split, I want Codex's share filled easiest first (cheap, then medium, then strong) by ticket count, so that hard tickets stay on Claude until I push the share high.
14. As a developer, I want a custom option where I type a mapping such as "cheap agy, rest cc", so that any other split, including Antigravity or another installed CLI, is possible without a preset for each.
15. As a developer, I want a custom mapping naming a CLI that is not installed refused with the installed list, so that a typo does not start a run that fails at its first ticket.
16. As a developer, I want the options to list only installed CLIs, so that I am never offered a worker that cannot start.
17. As a developer, I want the orchestrator never to read my CLIs' login or credential files to guess my plans, so that my tokens stay private; I tell it which plans to use.
18. As a developer, I want the run's report to state the choice I made and the model each tier maps to, so that I can check the routing before tickets finish.
19. As a developer, I want Codex workers sandboxed to their own worktree, so that they cannot read or change files outside it.
20. As a developer, I want Codex workers never to push or use `gh`, so that every push and merge still goes through the Claude orchestrator's rules.
21. As a developer, I want Codex workers to have network access inside the sandbox, so that installing dependencies and fetching crates work.
22. As a developer, I want a ticket whose brief has a real-agent trial or a command I must run myself to get a Claude worker whatever I chose, so that a ticket that needs my approval mid-run can pause for it.
23. As a developer, I want a red check on a Codex worker to resume that same Codex session once with the failing tail, so that retries keep the worker's context, as with Claude workers.
24. As a developer, I want a ticket that still fails on its last Codex tier to escalate straight to Claude Opus, so that Claude is the safety net for anything Codex cannot finish.
25. As a developer, I want a Codex run that hits Codex's usage limit to stop the run and ask me, so that Claude usage is never spent without my say.
26. As a developer, I want a Codex worker that prints nothing for 15 minutes counted as a silent stop and escalated, so that a hung worker does not stall the run.
27. As a developer, I want each attempt's candidate written as `codex/<model>` or `claude/<model>` in its `Route outcome:` line, with `limit` and `silent` as results, so that the evidence for retuning routes shows which harness did what.
28. As a developer, I want `/implement` (one ticket in the current session) left as it is, so that the question appears only in runs that launch workers.
29. As a developer of another repo using dsh, I want the choice made per run with no settings file required, so that the feature works in any repo with Codex installed.
30. As a developer, I want the existing model defaults per harness used for each tier of the chosen worker, so that the question picks a harness, not a model.

## Implementation Decisions

- **One module changes: the `ticket-routing` skill** (its SKILL.md and README). `implement-spec` already defers launching and escalation to it; no script is added. This builds on the skill's uncommitted edits in the dsh working tree (the "Launching implementers" rename, harness defaults and the Antigravity section), which land first.
- **New concept, the worker harness.** The harness a worker runs on, which can differ from the orchestrating harness. The skill's per-harness sections today describe both at once; the new section is "On Claude Code, with Codex workers" and covers only the case where Claude Code orchestrates.
- **"Start of a run" gains the worker choice**, after the pre-run check: detect installed CLIs (`command -v` for `codex`, `agy`, `opencode`), then ask one question with the four presets; ask the percent only after "split by percent". Record the answer in the run's report.
- **Presets resolve to a tier → worker-harness map**; models then resolve per harness by the existing Models rules (repo settings, then the harness default table).
  - Only Claude Code: every tier on Claude.
  - Only Codex: every tier on Codex (strong on Codex's strong default).
  - Split by tier: strong on Claude; medium and cheap on Codex.
  - Split by percent: tickets sorted cheap, medium, strong (ties in ticket order); the first `ceil(n × share)` go to Codex at their tier's Codex model, the rest to Claude.
  - Custom: free text parsed to tier → harness; only `claude`, `codex` and `agy` accepted, each only when installed.
- **Fixed overrides, whatever the choice:** the final-review fixer runs on Claude at `strong · effort high`; a ticket whose brief names a real-agent trial or a command the user must run gets a Claude worker at its tier.
- **Launching a Codex worker:** a background shell task in the ticket's worktree: `codex exec -C <worktree> -m <model> -c model_reasoning_effort=<effort> -s workspace-write -c sandbox_workspace_write.network_access=true --json -o <last-message file> "<brief>"`. The brief is the same brief a Claude implementer gets, plus "do not push or run `gh`". Flag names are from `codex exec --help` 0.174.0; the network-access key is unverified until the first run.
- **Retry:** `codex exec resume <session id>` from the same worktree, with the failing check's tail; the session id comes from the JSON events.
- **Escalation across harnesses:** Codex cheap → Codex medium → Claude Opus; Codex medium → Claude Opus; Codex strong (only-Codex) → stop and ask the user (Opus or follow-up).
- **Results:** a usage-limit error in the JSON events or final message is `limit` and stops the run with a question to the user; 15 minutes with no output is `silent`, kills the worker and escalates like `error`. `Route outcome:` candidates are `<harness>/<model>`.
- **Privacy:** the skill text tells the orchestrator never to read any CLI's login or credential files to infer plans or quota.
- **Public text:** the skill names no repo, person or machine path.

## Testing Decisions

- The skill is instructions, so its test is behaviour in a real run, not unit tests. A good test checks what the user sees and what lands in git and the tracker: the question and its options, which harness ran each ticket, the `Route outcome:` lines, and that nothing was pushed by a Codex worker.
- **Seam 1, one trial run** (the highest seam): a throwaway spec of three tickets (one each of cheap, medium, strong) in a scratch repo, run with `/implement-spec` choosing "split by tier". Expected: one question before any launch; cheap and medium launched through `codex exec`, strong as a Claude subagent; three `Route outcome:` lines with the right candidates; no push from a Codex worktree.
- **Seam 2, a Codex launch smoke check** before the trial: one `codex exec` with the exact flags on a trivial brief in a scratch worktree, confirming the sandbox writes inside the worktree, refuses a write outside it, and reaches the network. This settles the one unverified flag.
- The repo's own check (`node test.js`) still passes; it does not cover skill text.
- Prior art: the Antigravity section's headless launch and conversation resume, and the earlier OpenCode worker's `silent` and `limit` results.

## Out of Scope

- Orchestrating from Codex, Antigravity or any harness other than Claude Code (decision Q10); a `claude -p` launch path.
- Reading plan status or quota from any CLI's credential or login files; quota-aware defaults.
- A preset for Antigravity (reachable through custom) or OpenCode.
- Remembering the last run's choice, or a per-repo default that skips the question.
- Changes to `/implement`, which works a ticket in the current session.
- Porting a scripted launcher's error handling; the skill stays instructions.

## Further Notes

- Decisions and their reasons come from a grilling, Q1–Q19.
- Made without the user (Q15–Q19): the `codex exec` launch flags, with network access on in the sandbox because dependency installs need it (set aside: bypassing the sandbox); only spawning runs ask (set aside: asking in `/implement`); `<harness>/<model>` candidates in `Route outcome:`; `limit` on a usage-limit error and `silent` after 15 minutes without output (set aside: porting a scripted launcher); public skill text with no repo, person or path. A percent share that does not divide evenly rounds up in Codex's favour.
- Codex model IDs are the skill's existing Codex defaults table; they change only there.
- Accepted deviation from story 19, found by the [launch smoke check](codex-smoke.md): `workspace-write` lets a Codex worker read any file and write `/tmp` and `$TMPDIR`; it refuses writes elsewhere outside the worktree. Its `.git` is read-only too, so the orchestrator checks the worktree's base, commits and merges the integration branch tip for it.
- OpenCode is left out of worker detection and custom mappings: the skill has no launch instructions for it.
