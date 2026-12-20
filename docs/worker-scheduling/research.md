# Keeping a machine responsive during parallel implementation

Research for [#68](https://github.com/danielrispler/dsh/issues/68) · 2026-12-20

**Try scheduling expensive commands separately from worker launches.** Four workers can edit at once, then all start builds within seconds. A launch check can miss that later burst. A shared queue can delay just the builds while other workers keep editing. The tools below cover parts of this problem. None was verified as a drop-in solution for the full [ticket-routing workflow](../../skills/engineering/ticket-routing/SKILL.md#launching-implementers).

## The closest match is Muzzle

[Muzzle](https://github.com/mu-crew/muzzle) was built for coding agents sharing a host. Each heavy command requests a number of slots. One locked state file coordinates participants across sessions. The queue can prioritize a merge check without interrupting a running build. Its [design notes](https://github.com/mu-crew/muzzle/blob/98ca8a9d99b63a3312e3b0cb685c8981f7c3a429/docs/why.md) also spell out the gap for #68. Admission counts reservations and ignores live machine load.

Three details make it worth trying.

- **Weigh the command in its repo.** [Directory-specific rules](https://github.com/mu-crew/muzzle/blob/98ca8a9d99b63a3312e3b0cb685c8981f7c3a429/docs/usage.md#weights-per-repo-path-tables) can assign different costs to the same build command. [Run reports](https://github.com/mu-crew/muzzle/blob/98ca8a9d99b63a3312e3b0cb685c8981f7c3a429/docs/usage.md#seeing-whats-happening) suggest revised weights from measurements.
- **Pass the allocation to the tool.** [On macOS](https://github.com/mu-crew/muzzle/blob/98ca8a9d99b63a3312e3b0cb685c8981f7c3a429/docs/usage.md#advisory-mode), the queue works but cannot enforce a CPU or memory ceiling. Muzzle [sets compiler parallelism and exports `MUZZLE_SLOTS`](https://github.com/mu-crew/muzzle/blob/98ca8a9d99b63a3312e3b0cb685c8981f7c3a429/docs/usage.md#size-workers-from-muzzle_slots). [Cargo's `CARGO_BUILD_JOBS`](https://doc.rust-lang.org/cargo/reference/config.html#buildjobs) controls compiler processes. Map the grant to [`NEXTEST_TEST_THREADS`](https://github.com/nextest-rs/nextest/blob/main/site/src/docs/configuration/env-vars.md) and the browser runner's own concurrency setting too. A single admitted command can otherwise use every core.
- **Wrap the expensive command itself.** [Nested Muzzle runs skip the queue](https://github.com/mu-crew/muzzle/blob/98ca8a9d99b63a3312e3b0cb685c8981f7c3a429/docs/usage.md#running-a-command). Wrapping the entire agent would hold slots while it edits and prevent a later build from requesting its own weight. Prefer explicit wrappers. [Muzzle's Codex hook](https://github.com/mu-crew/muzzle/blob/98ca8a9d99b63a3312e3b0cb685c8981f7c3a429/docs/harnesses/README.md#L50-L62) returns `allow` for matched commands, including compound commands. Keep scheduling separate from permission decisions.

### How much did it help?

The [authors' benchmark](https://github.com/mu-crew/muzzle/blob/98ca8a9d99b63a3312e3b0cb685c8981f7c3a429/docs/eval/2026-11-muzzle-v1.md#L100-L206) replayed jobs in warm worktrees at 12 times the original arrival rate on one 16-core Linux machine. Compared with manually limited Cargo jobs, a 24-slot queue lowered peak one-minute load from 90 to 25 and reduced 95th-percentile `git status` latency from 31.3 to 9.7 ms. Throughput fell from 408 to 353 jobs per hour. The replay introduced overlapping commands in the same worktree and some failed. Treat this as evidence of a trade-off. The best budget for cold builds on macOS remains unmeasured.

## Three other approaches worth borrowing

| Project | What it does | Implication for #68 |
| --- | --- | --- |
| [Orca Dev Ops](https://github.com/5umm3r/orca-dev-ops/blob/ded5c4d3edb6c39323dde7d1c7cf49025d033465/scripts/orca-heavy.sh#L1-L36) | Sizes a pool from cores and RAM, checks load and free memory before starting, and explains why a command is waiting. | A small wrapper could cover one repository. Its slots live under the shared Git directory. It can [run without a slot after a timeout](https://github.com/5umm3r/orca-dev-ops/blob/ded5c4d3edb6c39323dde7d1c7cf49025d033465/scripts/orca-heavy.sh#L286-L307), which risks restarting the overload. |
| [cargo-hauler](https://github.com/ScriptedAlchemy/cargo-hauler/blob/296831ec2a073795b78c8284f2211aba1542ece1/README.md#L310-L352) | Schedules Cargo work across sessions, raises priority as requests age and checks machine pressure separately. Its [load threshold defaults to disabled](https://github.com/ScriptedAlchemy/cargo-hauler/blob/296831ec2a073795b78c8284f2211aba1542ece1/README.md#L729-L731). | Give a long-waiting build a turn even when small jobs keep arriving. Browser checks would still need a separate control. |
| [lock](https://github.com/DylanVann/lock/blob/3852f4b8fe64ce69e39c03e7274159afb1412514/README.md#L93-L120) | Shares a GNU Make jobserver across independent builds. Compatible tools draw from a common pool as they spawn work. Each build also has an implicit job. | Useful for nested compilers. The pool alone cannot constrain independent browser processes. |

## Borrow Bazel's protection against simultaneous starts

[Bazel's experimental scheduler](https://github.com/bazelbuild/bazel/blob/38e4a849b331f021353987c505d08c14579cdb62/src/main/java/com/google/devtools/build/lib/actions/ResourceManager.java#L230-L258) adds estimates for newly started actions to measured CPU usage during a short window. It also [limits running actions separately](https://github.com/bazelbuild/bazel/blob/38e4a849b331f021353987c505d08c14579cdb62/src/main/java/com/google/devtools/build/lib/actions/ResourceManager.java#L730-L750). This covers the gap before the first job shows up in the measurement.

For dsh, reserve capacity atomically before each start. With eight slots available and four checks requesting three each, two start and two wait even if every caller sees an idle machine. Use sustained external pressure to delay new work and recheck periodically. Avoid adding every running reservation to observed load forever, since the measurement can already include those jobs. [Node's one-minute load average](https://nodejs.org/api/os.html#osloadavg) is a lagging signal and always zero on Windows.

## Proposed trial and open decisions

1. Compare a launch limit alone with a weighted check queue and then both together. Replay the same mix of cold builds, browser checks and lightweight edits in isolated worktrees. Include both simultaneous starts and staggered workers that reach checks together. Track 95th-percentile `git status` latency in a scratch checkout, queue wait, execution time and total completion time. Preserve all required checks.
2. Include checks started by the orchestrator after a worker exits. Verify that all participants can reach the same queue under their existing sandbox rules. Use [Muzzle's queue status by process ID](https://github.com/mu-crew/muzzle/blob/98ca8a9d99b63a3312e3b0cb685c8981f7c3a429/docs/usage.md#L264-L272) to distinguish a waiting command from a stalled worker. [Ticket routing](../../skills/engineering/ticket-routing/SKILL.md#codex-workers) runs post-worker checks and escalates after 15 minutes of silent Codex output. [Muzzle has separate wait and execution timeouts](https://github.com/mu-crew/muzzle/blob/98ca8a9d99b63a3312e3b0cb685c8981f7c3a429/docs/usage.md#timeouts).
3. Decide whether to adopt a dependency, which sessions should share a budget, how much headroom to reserve, and whether model tier or effort predicts local work after accounting for the checks.

This is a source review. No scheduler was installed or benchmarked locally.
