---
name: ship-it
description: Merge a PR by this repo's merge procedure. Runs only when the user types it; takes the PR number.
disable-model-invocation: true
---

Merge PR $ARGUMENTS. The user typed this, so the merge is asked for.

## The repo's doc

Read `docs/agents/ship.md` at the repository's root. When it is absent, say "this repo has no `docs/agents/ship.md`; run `/setup-dsh` first" and stop. The doc names, for this repo: the checks to wait on, the merge method, how stacked PRs and worktrees are handled, and the steps after the merge. Where it points to another document, read that and follow it as the doc.

## Steps

Each step does what the doc says for it; a step the doc leaves out uses the default here.

1. **Checks.** Wait for the PR's checks to finish (default: `gh pr checks <n> --watch` as a background task). A fresh push can report "no checks" before CI registers them: when the PR's repo has CI, wait until checks are listed, then watch them. On a red check, stop and report it with its output.
2. **Merge** (default: `gh pr merge <n> --squash`, keeping the remote branch).
3. **Stacked PRs.** Retarget every open PR based on the merged branch (`gh pr list --base <branch>`) to the default branch before anything is deleted. Rebase one only when no worktree holds its branch (`git worktree list`); otherwise report that it needs a rebase. After a squash merge use `git rebase --onto <default> <merged PR's head commit> <its branch>`.
4. **Clean up** the merged branch: its worktree, the local branch, then the remote branch.
5. **After the merge**, the doc's own steps (closing the issue, pulling the default branch, rebuilding).

Done when the PR shows merged, every stacked PR is retargeted, and each step of the doc is done or reported as not possible with its reason.
