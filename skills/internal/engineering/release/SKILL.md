---
name: release
description: Prepare this repo's next release as a Release PR, from what merged since the last release tag. Runs only when the user types it.
disable-model-invocation: true
---

The user typed this, so they want the next release prepared. You end at an open Release PR. The user merges it and starts the publish; you never publish, tag, or dispatch a workflow.

## The repo's doc

Read `docs/agents/release.md` at the repository's root. When it is absent, say "this repo has no `docs/agents/release.md`; run `/setup-dsh` first" and stop. Where it points to another document, read that and follow it as the doc. The doc names:

- the **tag** pattern of a release (such as `v*`);
- **who notices**: the parts of the product a user sees, which decide what earns a note;
- the **level** rule (which changes make `patch`, `minor`, `major`);
- the **bump** command and the files it owns;
- the **changelog** file and its format;
- the user-facing **docs** to read against the release (README, site);
- the **check** command, the branch name, and the **publish** command the user runs.

## Steps

1. **Since the tag.** `git fetch origin --tags`. The last release is the newest tag matching the pattern by version. With none, say there is no release to start from and stop. List the commits since it on the default branch (`git log --first-parent --format='%h %s' <tag>..origin/<default>`); a subject ending in `(#N)` is PR N, read with `gh pr view N --json title,body,files`. Done when every commit has a verdict: a draft note line, or "none" with its reason.
2. **Notes.** A change gets a line only when someone the doc names under who notices would see it. One sentence each, in the user's words, ending with its PR numbers, grouped under Keep a Changelog headings (`Breaking`, `Added`, `Changed`, `Fixed`, only those used), in the tone of the changelog's existing sections. When no line remains, say "nothing to release since `<tag>`" with the verdicts and stop.
3. **Level** by the doc's rule, with the line that decides it.
4. **Propose** the level, the version it makes, and the notes in chat, and wait. Carry on only with what the user agrees to.
5. **Branch.** A new branch (or worktree, when the repo works in worktrees) from the default branch, named as the doc says.
6. **Bump** with the doc's command. It must print the agreed version; leave the files it owns as it wrote them.
7. **Changelog.** Insert the agreed section as the doc's format says.
8. **Docs.** Read each user-facing doc the doc names against the release, and list each sentence the release made wrong, quoted, with the PR that made it wrong, or one line "<doc>: no sentence contradicted". Leave the docs unedited; their wording is the user's.
9. **Check** with the doc's command until green.
10. **PR.** Commit as `Release <version>`, push, and open the PR titled `Release <version>`, its body holding the notes and the docs lists. When the default branch moves before the PR merges, rebuild the branch on it and redo from step 1, so the release holds every merged change and its notes.
11. **Hand-off.** The last message gives the PR link, the doc's publish command for after the merge, and any further hand-off steps the doc names.
