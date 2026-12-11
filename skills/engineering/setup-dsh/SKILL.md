---
name: setup-dsh
description: Configure this repo for the dsh skills that need per-repo settings (ship-it, release, explainer output folder). Run once per repo, or again to change a setting.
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

**Section D — Ticket routing.** Read `ticket-routing` for model defaults by harness and tier. Ask about extra risk areas, model overrides, and models for tiers the repo uses that have no default. Write `docs/agents/ticket-routing.md` only for those repo settings. Either way, offer “When drafting tickets or spawning implementers, use `$ticket-routing`” for `AGENTS.md`.

**Section E — Worktrees.** Optional; recommend yes. Skip it when `AGENTS.md` already holds the worktree rule (it names `.claude/worktrees/`). On yes, write this rule to `AGENTS.md`: each implementation (`$implement`, or an `$implement-spec` implementer subagent) works in its own worktree under `.claude/worktrees/` on its own branch, created with `EnterWorktree` or `isolation: "worktree"`; the main checkout stays on the default branch. When the repo has a `Cargo.toml`, add: each worktree keeps its own `target/` and never shares `CARGO_TARGET_DIR`; without a `Cargo.toml`, leave that sentence out. Then run `git check-ignore .claude/worktrees/`; when it prints nothing, offer to add `.claude/worktrees/` to `.gitignore`. Done when the rule is in `AGENTS.md` (or already was) and `.claude/worktrees/` is ignored or the user declined the line.

## 3. Write

Write each agreed doc as short labelled sections matching the section's list, in the repo's own words; where a setting lives in another doc, write a link to its section. Show the files written. Done when every section is either written, pointed to an existing doc, or skipped with the user's agreement.
