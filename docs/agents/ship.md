# Ship

How `ship-it` merges a PR in this repo.

- **Checks:** the repo has no CI, so the merge waits on no checks. Run `node test.js` locally before merging; it checks that `plugins/`, `marketplace.json` and `enabledPlugins` are in sync.
- **Merge:** squash (`gh pr merge <n> --squash --delete-branch`).
- **Stacked PRs and worktrees:** retarget stacked PRs to `main` first; rebase only a branch no worktree holds (`git worktree list`).
- **After the merge:**
  1. `git switch main && git pull --ff-only` in the main checkout.
  2. Delete the local branch.
  3. When the PR added, moved or removed a skill, run `bash scripts/link-skills.sh`.
  4. When it changed `plugins/`, run `scripts/gen-marketplace.sh`.
