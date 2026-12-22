---
name: setup-dsh
description: Configure this repo for the dsh skills that need per-repo settings (ship-it, release, explainer output folder, outside review, heavy gates). Run once per repo, or again to change a setting.
disable-model-invocation: true
---

# Setup dsh

Write the per-repo docs the dsh skills read, under `docs/agents/`. This is a prompt-driven skill: explore, present what you found, confirm with the user, then write.

| Doc | Read by | Without it |
|-----|---------|-----------|
| `docs/agents/ship.md` | `ship-it` | the skill stops and asks for this setup |
| `docs/agents/release.md` | `release` | the skill stops and asks for this setup |
| `docs/agents/explanations.md` | `dsh-explain-diff`, `dsh-session-brief` | pages go to `~/code-explanations/<project>/` |
| `docs/agents/ticket-routing.md` | `ticket-routing` | the skill's default risk areas and models |
| `docs/agents/outside-review.json` | `dsh-outside-review` | every diff is `skipped: no risk match` |

## 1. Explore

Read what exists; assume nothing:

- `git remote -v`, the default branch, and whether work happens in worktrees (`git worktree list`).
- `AGENTS.md`, `CLAUDE.md`, and every file already in `docs/agents/` (including those `setup-matt-pocock-skills` wrote, such as `issue-tracker.md`).
- Any existing merge or release procedure: a `ship`/`release` skill in `.claude/skills/` or `.agents/skills/`, a "merge"/"release" section in the repo's docs, `.github/workflows/` release or publish workflows, a `CHANGELOG.md`, existing tags (`git tag --list --sort=-v:refname | head`), and the version files (`package.json`, `Cargo.toml`, `pyproject.toml`).

## 2. Present and ask

Summarise what is present and missing, then take the sections in order: one section, one answer, then the next. Lead each with the recommended answer, built from what exploration found, so the user can accept it in a word. Skip a question exploration already settled. A setting already written in an existing doc becomes a pointer to that section, never a copy.

**Section A — Ship.** The checks to wait on, the merge method (squash, merge, rebase), how stacked PRs and worktrees are handled, and the steps after a merge (close the issue, pull, rebuild).

**Section B — Release.** The tag pattern, who notices (the parts of the product a user sees), the level rule, the bump command and the files it owns, the changelog file and format, the user-facing docs to check, the check command, the branch name, the publish command the user runs, and any hand-off steps after the publish. A repo that does not release skips this section and gets no `release.md`.

**Section C — Explanations.** The folder for explainer pages. Recommend the default `~/code-explanations/<project>/`; on that answer, write no file.

**Section D — Ticket routing.** Ask about extra risk areas first. Then record the model map (terms as in `ticket-routing`: Harness, Family, Model map, Catalog), one installed harness at a time (Codex, `agy`; Claude Code too, only to override its aliases):

1. **Offer the catalog.** Offer to run `codex debug models` or `agy models`, and say both run outside the sandbox. On yes, read the families from the output.
2. **Ask for each tier** (`strong`, `medium`, `cheap`) the repo uses. Suggest families, never versions: `astra`/`sol`/`luna` for Codex, `neon`/`carbon`/`helium` for `agy`, checked against the catalog when it was read. Save a fixed model (an ID with a hyphen, with `<effort>` in place of the effort for `agy`) only when the user asks for one.
3. **Command failed or declined:** the user types the entries, families or fixed IDs, and setup goes on.

Write `docs/agents/ticket-routing.md` with only the tiers and risk areas the user set; a tier left unset keeps `ticket-routing`'s own behaviour. Done when each installed harness has been offered the catalog and each tier is written or left unset on purpose. Either way, offer “When drafting tickets or spawning implementers, use `$ticket-routing`” for `AGENTS.md`.

**Section E — Worktrees.** Optional; recommend yes. Skip it when `AGENTS.md` already holds the worktree rule (it names `.claude/worktrees/`). On yes, write this rule to `AGENTS.md`: each implementation (`$implement`, or an `$implement-spec` implementer subagent) works in its own worktree under `.claude/worktrees/` on its own branch, created with `EnterWorktree` or `isolation: "worktree"`; the main checkout stays on the default branch. When the repo has a `Cargo.toml`, add: each worktree keeps its own `target/` and never shares `CARGO_TARGET_DIR`; without a `Cargo.toml`, leave that sentence out. Then run `git check-ignore .claude/worktrees/`; when it prints nothing, offer to add `.claude/worktrees/` to `.gitignore`. Done when the rule is in `AGENTS.md` (or already was) and `.claude/worktrees/` is ignored or the user declined the line.

**Section F — Outside review.** Optional; recommend yes. `dsh-outside-review` has Gemini, through `agy`, read a risky diff before its PR opens. Take each part below only when it is missing: the steps are in `AGENTS.md` when it names `dsh-outside-review`; the config exists; `git check-ignore local-evidence/outside-review/runs.jsonl` prints a path.

1. **Steps.** On yes, write this to `AGENTS.md`:

   > ## Finish with a PR
   >
   > 1. Commit, then from the worktree run `dsh-outside-review --out <scratchpad>` as a background task, before `gh pr create`. Add `--issue <n>` when the branch name does not carry the ticket number. Its first line is the verdict.
   > 2. On `reviewed: <n> findings`, check each finding in the file named on the `findings:` line against the code, fix the valid ones in one round, and commit. Do not re-run the review.
   > 3. The PR body gets an "Outside review" section: the verdict line, which findings were fixed and which dismissed (and why), and the `cost:` line, which carries the Gemini quota left.
   > 4. When the verdict is a `review unavailable:` line about the Gemini quota, once the PR is open also post that line as a comment on it, so the owner sees Gemini did not review it.
   > 5. On `skipped: ...` or `review unavailable: ...`, the section is that line, and the PR goes ahead. When the command is not found, the section is `review unavailable: dsh-outside-review is not installed`.

2. **Risk rules.** Explore the repo for what a reviewer should see: auth, trust boundaries (parsers of external input, request handlers), schemas, migrations, secrets handling. Propose `risky` entries, each `{ "path": <glob>, "label": <what changed>, "lines"?: <regex> }`: a `path` ending in `/` matches everything under it, and `lines`, when present, must match an added or removed line of that file. Present them and let the user confirm, edit or drop each. Never write an unconfirmed rule. When exploration finds none, say so out loud: with no rules, every diff is `skipped: no risk match` until a rule is added or `--force` is passed; write no config unless the user wants one anyway.
3. **Config.** Write the confirmed rules to `docs/agents/outside-review.json`. Add `base` only when the default branch is not `main` (`origin/<default>`), and `model` or `floors` only when the user names one; the tool has defaults for all three.
4. **Rules module.** Only when a confirmed rule cannot be written as a glob plus a line regex (it needs to look at a hunk's content or its lines together), write `docs/agents/outside-review.rules.mjs` exporting `decide(hunks, { branch, issue })`, which returns a list of reason strings. Each hunk is `{ file, lines, text }`: its file after the change, the new-side numbers of its changed lines (a deleted file's old path and old-side numbers), and its diff text. `branch` is the reviewed branch; `issue` is the ticket number from `--issue` or an `issue-<n>-` branch name, else null. Its reasons are added to those of the JSON rules. Without such a rule, write no module.
5. **Run log.** The tool appends one line per run to `local-evidence/outside-review/runs.jsonl` in the main checkout, and only where git ignores it. When `git check-ignore` prints nothing, add `local-evidence/` to `.gitignore`.

Done when the steps are in `AGENTS.md`, the config holds the confirmed rules (or the user heard there were none), and `local-evidence/` is ignored.

**Section G — Heavy gates.** Optional; recommend yes when the repo has a heavy check (a full build and test, a browser suite) and the user runs parallel workers (`ticket-routing`'s [heavy gates](../ticket-routing/SKILL.md#heavy-gates)). Skip it when `AGENTS.md` already names `muzzle`. The gate scripts queue themselves in [Muzzle](https://github.com/mu-crew/muzzle) when it is on `PATH` and run as before without it. Never install a muzzle hook (`muzzle hook`, `muzzle init --hooks`) and never add an allow rule for `muzzle run`: a matched hook approves whole compound commands.

1. **Gates.** List the repo's public heavy commands (the documented check, the browser suite, a focused render), each one's own parallelism settings (`CARGO_BUILD_JOBS`, `NEXTEST_TEST_THREADS`, the browser runner's jobs variable) and any lock it already takes. Propose a rule name per gate and the caps to set once it is admitted. Confirm with the user.
2. **Script.** Write this script into the repo's scripts folder, the `case` filled from step 1, and point each gate's entry (an npm script, a make target) at `sh <script> <rule> <command...>`. Never pass `--slots`: weights stay in the user's muzzle config. An existing lock stays as the fallback: skip it when `MUZZLE_HOLD` is set, and keep its other work.

   ```sh
   #!/bin/sh
   # sh <this script> <rule> <command...>: queues the command in muzzle for <rule>'s slots when muzzle is on PATH.
   set -eu
   rule=$1
   shift
   if [ -z "${IN_MUZZLE:-}" ]; then
     if ! command -v muzzle >/dev/null 2>&1; then
       echo "gate: muzzle is not on PATH, so $rule runs without its queue" >&2
       exec "$@"
     fi
     set -- -- sh "$0" "$rule" "$@"
     if [ -n "${GATE_REPORT:-}" ]; then set -- --report "$GATE_REPORT" "$@"; fi
     export IN_MUZZLE=1
     exec muzzle run --rule "$rule" --timeout 600 --run-timeout 900 "$@"
   fi
   if [ -z "${MUZZLE_HOLD:-}" ]; then
     echo "gate: IN_MUZZLE is set but muzzle gave no MUZZLE_HOLD, so $rule stops before it runs" >&2
     exit 125
   fi
   case $rule in
     <rule>) export <SETTING>=<n> ;;
   esac
   exec "$@"
   ```

3. **Test.** Add a test in the repo's test runner that drives the script with a `PATH` holding no `muzzle` (the command runs, its exit code passes through) and with a fake `muzzle` that records its arguments and runs what follows `--` with `MUZZLE_HOLD` set (the rule, both timeouts, `--report` with a path holding a space, the caps). A test that runs inside a gate inherits `IN_MUZZLE` and `MUZZLE_HOLD`: clear them where they change what is tested.
4. **`AGENTS.md`.** Write: the gates queue in muzzle when it is installed; a gate can wait 10 minutes before it runs, so run it as a background task or in the foreground with a 30-minute timeout, never inside `timeout`; on Claude Code, run it with the Bash sandbox disabled, since a sandboxed gate deletes other callers' tickets from the queue.
5. **Machine.** Muzzle's config and state are the user's, shared by every repo: print, never write, the `[[rule]]` entries for `~/.config/muzzle/config.toml` (a top-level `slots` and `orphan_ttl = 1200` when the file has none). Tell the user not to add Muzzle's state folder (`~/.local/state/muzzle`) to Claude Code's `sandbox.filesystem.allowWrite`, and to remove it when it is there: without it a sandboxed gate fails on the state lock instead of deleting other callers' tickets. Then, outside the sandbox, run `muzzle run --rule <rule> --timeout 10 -- true` and confirm it exits 0.

Done when every confirmed gate goes through the script, its test passes, `AGENTS.md` holds the rule, and the test claim exited 0 or the user heard why it did not.

## 3. Write

Write each agreed doc as short labelled sections matching the section's list, in the repo's own words; where a setting lives in another doc, write a link to its section. Show the files written. Done when every section is either written, pointed to an existing doc, or skipped with the user's agreement.
