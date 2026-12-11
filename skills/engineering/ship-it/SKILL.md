---
name: ship-it
description: Merge a PR by this repo's merge procedure, or only clean up after it when the PR is already merged. Runs only when the user types it; takes the PR number.
disable-model-invocation: true
---

Merge PR $ARGUMENTS, or clean up after it if it is already merged. The user typed this, so the merge is asked for.

## The repo's doc

Read `docs/agents/ship.md` at the repository's root. When it is absent, say "this repo has no `docs/agents/ship.md`; run `/setup-dsh` first" and stop. The doc names, for this repo: the checks to run or wait on, the merge method, how stacked PRs and worktrees are handled, and the steps after the merge. Where it points to another document, read that and follow it as the doc.

## Steps

Each step does what the doc says for it; a step the doc leaves out uses the default here.

0. **State.** Read the PR's state (`gh pr view <n> --json state,headRefName,headRefOid`).
   - `OPEN`: run every step below.
   - `MERGED`: skip steps 1–2 and run 3–5. Skip any part whose target is already gone, such as a remote branch that was deleted on merge.
   - `CLOSED` (not merged): stop and report it; clean up nothing.
1. **Checks.** Record the current PR head SHA. Run any local checks required by `docs/agents/ship.md` in a clean checkout of that SHA and watch configured CI for the same SHA (default: `gh pr checks <n> --watch` as a background task). After each push, wait for configured CI checks to register. Inspect the failing output of any local or hosted check.
   - If the output points to a transient infrastructure failure, retry that check once on that SHA. If the retry fails for any infrastructure reason, stop and report the blocker. If it exposes a code or test failure, diagnose it as below.
   - For a clear issue within the PR's scope, fix it on the PR branch, verify the fix, then commit and push it. Repeat the checks on the new head. Preserve test coverage, assertions, and safeguards.
   - Continue debugging while concrete evidence supports the next attempt. Stop when a decision needs human judgment, the fix needs approval to expand scope, or no evidence-based next step remains. Briefly report the failing check, what you tried, and what is needed to proceed.
2. **Merge.** Once checks pass, use the repo's merge method (default: squash and keep the remote branch). Pin the merge request to the verified head SHA. Pass `--match-head-commit <verified-head-sha>` to every `gh pr merge` command, including the repo's configured command. For another merge tool, use its equivalent head SHA precondition. If it cannot enforce one, report the blocker. If the head changes, return to step 1. Use the merged PR's final head commit in step 3.
3. **Stacked PRs.** Retarget every open PR based on the merged branch (`gh pr list --base <branch>`) to the default branch before anything is deleted. Rebase one only when no worktree holds its branch (`git worktree list`); otherwise report that it needs a rebase. After a squash merge use `git rebase --onto <default> <merged PR's head commit> <its branch>`.
4. **Clean up** the merged branch: its worktree, the local branch, then the remote branch. Then sweep the other worktrees: every worktree under `.claude/worktrees/` (`git worktree list`) whose branch has a merged PR (`gh pr list --head <branch> --state merged --json headRefOid`) gets the same treatment, minus the remote branch. A worktree whose branch has no merged PR is left alone. For each worktree and its branch:
   - **Commits beyond the merged head** (`git rev-list <merged head>..<branch>` is not empty): keep the worktree and the branch.
   - Otherwise remove the worktree with `git worktree remove <path>`, never `--force`. When it refuses because of uncommitted changes, keep that worktree and its branch.
   - Once its worktree is gone, delete the local branch with `git branch -D`; after a squash merge, `-d` does not see it as merged.
   - The report names each worktree or branch kept, with its reason.
5. **After the merge**, the doc's own steps (closing the issue, pulling the default branch, rebuilding). The default for pulling: pull the default branch in the main checkout (the first entry of `git worktree list`) only when that checkout is on it. Otherwise run `git fetch origin <default>:<default>` and say the checkout was left alone; the main checkout's branch never changes.
6. **Tell this repo's other sessions.** List the peer Claude sessions (`ListAgents`). A session's name starts with its folder's name, so pick only those whose name starts with the repo's folder name or the folder name of one of its worktrees (`git worktree list`). Send each one a notice (`SendMessage`): "PR #<n> (<title>) was merged to <default branch>. This is a notice only: do not stop or change your current work for it. Pull or rebase when you reach a natural stopping point." Message no other session. When none match, skip this step without comment.

Done when the PR shows merged, every stacked PR is retargeted, each step of the doc is done or reported as not possible with its reason, and the report names the sessions that were sent the notice.

Keep the final report concise. Mention any check you fixed or retried and its outcome.
