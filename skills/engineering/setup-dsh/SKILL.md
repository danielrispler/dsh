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

**Section D — Ticket routing.** Risk areas this repo adds to `ticket-routing`'s list (a stored format, a protocol, a UI mechanism that breaks easily), and any change to its tier→model table. Recommend the defaults; on Claude Code that answer writes no file, and on another harness the file holds its tier→model mapping. Either way, offer one line for `AGENTS.md`: "When drafting tickets or spawning implementers, use `$ticket-routing`."

## 3. Write

Write each agreed doc as short labelled sections matching the section's list, in the repo's own words; where a setting lives in another doc, write a link to its section. Show the files written. Done when every section is either written, pointed to an existing doc, or skipped with the user's agreement.
