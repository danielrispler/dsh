# Worker scheduling v1: Muzzle gates and two workers

For [#68](https://github.com/danielrispler/dsh/issues/68). The [decision record](../adr/0001-separate-worker-launches-from-heavy-gates.md) covers the split. This page records the v1 scope, the measurements behind it, and what is deferred.

## v1

- **Two workers.** `implement-spec` keeps at most two implementers active at once ([ticket-routing](../../skills/engineering/ticket-routing/SKILL.md#launching-implementers)). Raise it to three or four only after the [gate log](runs.md) shows short waits.
- **Gates queue in Muzzle.** A repo opts in through `setup-dsh` section G: its gate scripts follow Muzzle's D20 recipe (an `IN_MUZZLE` guard, `command -v muzzle`, the plain command when Muzzle is absent, Muzzle's error when it fails). They pass `--rule`, never `--slots`, so the weights stay in `~/.config/muzzle/config.toml`. They set the tools' own parallelism only after admission, and use `--timeout 600 --run-timeout 900`, never an outer `timeout`. An existing lock stays as the fallback and is skipped under `MUZZLE_HOLD`.
- **No hooks, no allow rules.** No `muzzle hook` for Claude Code or Codex, and no allow rule for `muzzle run`: a matched hook approves whole compound commands.
- **Shared state.** Every caller writes the same `~/.local/state/muzzle`: Claude Code by running gates outside its sandbox, Codex through `--add-dir` (the grant carries over on resume). The folder stays out of Claude Code's `sandbox.filesystem.allowWrite` ([why](#claude-codes-sandbox-hides-other-callers)).
- **Timeouts.** A gate can wait 600 s and run 900 s, so Claude Code needs `BASH_MAX_TIMEOUT_MS=1800000` and a Codex worker is `silent` only after 30 minutes.
- **Tracking.** A multi-worker run ends with `muzzle report --since <start> --by repo` and one sanitized row in the [gate log](runs.md).

## Settings on 10 cores and 32 GB

```toml
slots = 6
orphan_ttl = 1200

[[rule]]  # full build, lint and tests
name = "rust-full"
slots = 3
# set after admission: CARGO_BUILD_JOBS=5, NEXTEST_TEST_THREADS=4

[[rule]]  # one browser fixture
name = "snap-focused"
slots = 2
# SNAP_JOBS=1

[[rule]]  # the whole browser suite, alone
name = "snap-all"
slots = 6
# SNAP_JOBS=2
```

`orphan_ttl = 1200` keeps the Seatbelt finding below from releasing a live gate before 20 minutes; the default is 600 s.

## Measurements

From 2026-12-20 on one 10-core, 32 GB Mac, with a Rust workspace whose full check builds, lints and runs about 1,200 node tests and its nextest suite, and a browser suite of 452 fixtures. Each check started from an empty `target/` in its own worktree.

| Run | Wait | Run | Cores (avg) | Peak memory | Peak load 1m | `git status` p50 / max |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Two checks, weight 5 (serialized) | 0 / 170 s | 172 / 176 s | 2.6 | 1.2 GB | 6.8 | 23 / 45 ms |
| Two checks, weight 3 (together) | 0 / 0 s | 250 / 245 s | 2.3 | 1.2 GB | 10.8 | 29 / 64 ms |
| One warm check | 0 s | 136 s | 1.9 | 0.4 GB | 5.6 | 22 / 25 ms |
| Browser suite, `SNAP_JOBS=2` | 0 s | 274 s | 2.4 | 0.3 GB | 17.2 | 29 / 199 ms |

- Memory never mattered: swap stayed flat, no pageouts, `memory_pressure` reported 84–86% free throughout. Load-based or memory-based admission would have added nothing.
- At weight 3 two cold checks finish together in 250 s instead of 348 s one after the other, with the machine still responsive.
- The browser suite is the heaviest on responsiveness even with two jobs, so it keeps the whole budget.
- Claude Code and Codex callers (a fresh `codex exec` and a resumed one) queued behind each other and were admitted within 62 ms of a release.

## Claude Code's sandbox hides other callers

Claude Code's macOS sandbox (Seatbelt) lets a command see only its own processes, so a sandboxed Muzzle caller misreads every other caller's claim. Muzzle 0.5.2's installed docs don't mention this. Codex's `workspace-write` sandbox does not hide them: under `codex sandbox`, Muzzle listed an outside holder and waiter correctly and left both alone.

- A sandboxed `muzzle run` that has to wait deletes the other waiters' tickets. They exit 125 with `ticket <n> vanished from the queue`, and nothing runs. `muzzle status` misreports but deletes nothing.
- A live holder shows as `[dead-muzzle]` in a sandboxed `muzzle status`, and the queue shows `waiting: none` while one caller waits.
- A sandboxed caller can't read the holder's CPU, so only `orphan_ttl` applies, and it frees a **live** claim. With `orphan_ttl = 30`, a sandboxed caller was admitted 40 s into a 90 s holder; the log recorded `killed: "orphan-ttl"` while the holder ran on to exit 0. The TTL appeared to count from the sandboxed caller's first look, not from the claim's start.

On 2026-12-21 one sandboxed Claude Code browser suite waited about 150 s in the queue, and all 21 other tickets queued in that time vanished, from Codex workers and unsandboxed Claude Code callers alike. None vanished after it left. The orchestrator blamed Codex's sandbox and took its Codex workers out of Muzzle, so their builds ran on top of the slots.

v1 first told users to add the state folder to `allowWrite`, which let sandboxed gates join the queue. Gates on Claude Code now run outside the sandbox.

`muzzle report` cannot show this: exits 75 and 125 are never written to `runs.jsonl`. Its `unclaimed load` also overstates leaks, since it is `load1` minus the held slots and `load1` lags: the browser suite above peaks at 17.2 while holding 6 slots.

Still open: whether any gate nears 20 minutes, and reporting the deleted tickets upstream.

## Deferred to v2

Each waits for evidence from the [gate log](runs.md) that v1 is not enough.

- **A dsh admission CLI** (reservations, launch spacing, load and memory-pressure deferral, leases, heartbeats). Memory never mattered above, and Muzzle already queues the gates.
- **Orchestrator-owned verification**: the orchestrator runs required gates after a worker exits, outside its clock. At two workers and weight 3, checks run together with no wait, so workers keep running their own.
- **More than two workers**, once queue waits stay short.
