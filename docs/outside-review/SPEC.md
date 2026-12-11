# Outside review: one shared tool, per-repo rules, worktrees set up by setup-dsh

## Problem Statement

The outside review runs Gemini through `agy` as a read-only reviewer over a risky diff before its PR opens. Four copies of its script exist: one in dsh and one each in three of my repos. They have already drifted apart: one copy gained `--issue`, a run log and quota floors that the others lack, and each repo hard-codes its own risk rules inside the script. A fix made in one copy reaches no other, and a new repo gets the review only by copying a script by hand from whichever repo I remember.

Worktrees have the same problem. When two sessions share one checkout, one session's branch switch changes the other's files mid-edit, and uncommitted edits from both mix in one commit. One repo writes "each implementation in its own worktree" into its rules; the others either don't, or say the opposite. `ship-it` removes the merged PR's own worktree, but finished worktrees from earlier work pile up under `.claude/worktrees/`.

## Solution

The outside review becomes one tool in dsh, run as the `dsh-outside-review` command, which `link-skills.sh` installs on the PATH. The tool holds no repo's rules. Each repo describes its risks in `docs/agents/outside-review.json`: the base branch, the model, the quota floors, and risk rules, each a path glob with a label and an optional line regex. A repo whose rules need code adds `docs/agents/outside-review.rules.mjs`, exporting `decide(hunks, { branch, issue })`; its reasons are added to those of the JSON rules.

`setup-dsh` gains two optional sections. Section E, Worktrees, writes the worktree rule into `AGENTS.md`. Section F, Outside review, writes the "Finish with a PR" steps, the config with risk rules proposed from exploring the repo, and the `.gitignore` entry for the run log.

`ship-it`'s default clean-up removes every worktree whose branch has a merged PR, not only the merged PR's own, and keeps and reports any worktree with uncommitted changes.

Each of the three repos with its own copy then moves to the shared tool by running the updated `setup-dsh`, and deletes its copy.

## User Stories

1. As a developer, I want the outside review in one place, so that a fix reaches every repo at once.
2. As a developer, I want to run the review as one command on my PATH, so that a repo's instructions name a command rather than a path on my machine.
3. As a developer, I want each repo's risk rules kept in that repo, so that the shared tool names no repo and dsh stays public.
4. As a developer, I want simple risk rules written as data (a path glob, a label, an optional line regex), so that most repos need no code to configure the review.
5. As a developer, I want a repo whose risk rules need code to add a small rules module, so that a rule that inspects a hunk still works after the move.
6. As a developer, I want the reasons from the rules module added to those from the JSON rules, so that a repo can use both.
7. As a developer, I want a repo with neither a config nor a rules module to get `skipped: no risk match`, so that the review never runs on a guess.
8. As a developer, I want `--force` to review any diff, so that I can ask for a review the rules would skip.
9. As a developer, I want `--issue <n>` to name the ticket when the branch name doesn't, so that the review's brief can link the right issue.
10. As a developer, I want `--model` to override the config's model, so that I can try another model for one run.
11. As a developer, I want the base branch read from the config, defaulting to `origin/main`, so that a repo with another default branch still works.
12. As a developer, I want the quota floors read from the config, with the tool's defaults when absent, so that each repo sets how much quota a review may use.
13. As a developer, I want the verdict on the first line (`reviewed: <n> findings`, `skipped: <reason>` or `review unavailable: <reason>`), so that agents and I can read the outcome at a glance.
14. As a developer, I want the tool to exit 0 whatever stops the review, so that a review never blocks a PR.
15. As a developer, I want the findings written to a JSON file in the `--out` folder, so that an agent can check each finding against the code.
16. As a developer, I want one line per run appended to the repo's run log in the main checkout, ignored by git, so that I can see how often reviews ran and what they cost.
17. As a developer, I want the reviewer to stay unable to write, run a command or read outside its throwaway folder, so that the move keeps the deny hook's protection.
18. As a developer, I want the tool to check that the reviewed tree is unchanged after the review, so that a reviewer that slipped the hook is caught.
19. As a developer, I want the critic and delegate scripts in my repos to import the `agy` helpers, quota reading and floors from the shared module, so that those helpers have one copy too.
20. As a developer on a machine without dsh, I want "command not found" to make the PR body's review section the line `review unavailable: dsh-outside-review is not installed`, so that the PR goes ahead and says why it wasn't reviewed.
21. As a developer setting up a new repo, I want `setup-dsh` to offer the worktree rule, so that new repos never share one checkout between sessions.
22. As a developer, I want the worktree rule to say how to create a worktree (`EnterWorktree` for a session, `isolation: "worktree"` for a subagent), so that agents follow it without asking.
23. As a developer with a Rust repo, I want the worktree rule to add that each worktree keeps its own build folder, so that parallel builds never compile another worktree's sources.
24. As a developer setting up a new repo, I want `setup-dsh` to offer the outside review, so that new repos get it without copying a script.
25. As a developer, I want `setup-dsh` to propose risk rules from what it finds in the repo (auth, trust boundaries, schemas, migrations, secrets handling) and let me confirm them, so that the config is not empty by accident.
26. As a developer, I want `setup-dsh` to write the "Finish with a PR" steps (run the review before `gh pr create`, fix valid findings, the PR body's "Outside review" section, the quota comment), so that every repo finishes PRs the same way.
27. As a developer, I want `setup-dsh` to add the run log's folder to `.gitignore` when it is missing, so that the log never gets committed.
28. As a developer, I want both new sections optional, with "yes" recommended, so that a repo that doesn't want them can decline.
29. As a developer re-running `setup-dsh` on a configured repo, I want sections already set up to be skipped, so that a second run only adds what is missing.
30. As a developer, I want `ship-it` to remove every worktree whose branch has a merged PR, so that finished worktrees don't pile up.
31. As a developer, I want `ship-it` to keep a worktree with uncommitted changes and name it in its report, so that clean-up never deletes unsaved work.
32. As a developer, I want `ship-it` to keep a worktree whose branch has commits beyond its merged PR's head, so that work added after the merge is not lost.
33. As a developer, I want `ship-it` to leave worktrees whose branch has no merged PR, so that open work and experiments stay.
34. As a developer, I want `ship-it` to pull the default branch in the main checkout only when that checkout is on it, and otherwise update the local default branch without switching, so that it never moves another session's checkout.
35. As a developer, I want each of my three repos moved to the shared tool, so that no copy is left to drift.
36. As a developer, I want each move to compare the old and new verdicts on the repo's last five merged PRs, so that I know the move didn't change which diffs get reviewed.
37. As a developer, I want each move to delete the repo's old copy, its deny hook and its tests, so that no stale copy stays.

## Implementation Decisions

- **One tool, its home in dsh.** dsh's existing review script is the base. It moves to its own tools folder and gains what the newest repo copy added: `--issue`, the per-repo run log, quota floors, and that copy's tests where they test shared behaviour. Repo-specific tests (for example, serde or migration rules) move with their rules into that repo.
- **The command.** `link-skills.sh` installs `dsh-outside-review` on the PATH, pointing at the tool. The tool reads the repo it runs in from the working directory.
- **The config contract.** `docs/agents/outside-review.json`, every field optional:
  - `base`: the branch whose merge-base bounds the diff; default `origin/main`.
  - `model`: the `agy` model; default the tool's; `--model` overrides it.
  - `floors`: quota floors by window; a window it leaves out keeps the tool's floor.
  - `risky`: a list of `{ path, label, lines? }`. `path` is a glob, and a pattern ending in `/` matches everything under it. `lines`, when present, is a regex that must match an added or removed line of that file's hunks. A match adds `<label>: <path>` to the reasons.
- **The rules module contract.** `docs/agents/outside-review.rules.mjs` may export `decide(hunks, { branch, issue })`, returning a list of reason strings. `hunks` is the tool's parsed diff: each hunk's file after the change, the changed line numbers, and the hunk's text. `branch` is the reviewed branch; `issue` is the ticket number from `--issue` or an `issue-<n>-` branch name, else null. A module that reads only `hunks` works unchanged. The module is repo code, run with the repo's trust; the tool imports it only from the reviewed checkout.
- **Risk decision.** Reasons from `risky` and from `decide` are combined and deduplicated. No reasons, and no `--force`, gives `skipped: no risk match`. A docs-only diff counts as no risk unless a rule names it.
- **What the tool keeps.** The diff since the merge-base, the throwaway folder with a detached worktree, the deny hook, the `agy` call with its JSON schema and 15-minute cut, quota reading against floors, the run log, the verdict line, exit 0, and the clean-tree check after the review.
- **Exports for repo scripts.** The module keeps exporting the `agy` helpers, `allowedReads`, `hookDecisions`, `readOnly`, `quotaLeft`, `underFloors` and the default floors, so a repo's critic or delegate script imports them from the shared module.
- **`setup-dsh` section E, Worktrees.** It writes the rule to `AGENTS.md`: each implementation (`$implement`, or an `$implement-spec` implementer subagent) works in its own worktree under `.claude/worktrees/` on its own branch, created with `EnterWorktree` or `isolation: "worktree"`, and the main checkout stays on the default branch. When the repo has a `Cargo.toml`, it adds that each worktree keeps its own `target/` and never shares `CARGO_TARGET_DIR`. It checks that `.claude/worktrees/` is ignored by git.
- **`setup-dsh` section F, Outside review.** It writes the "Finish with a PR" steps to `AGENTS.md` with the command, the config with proposed risk rules the user confirms, a rules module only when a rule needs code, and the `.gitignore` entry for the run log. It writes the not-installed rule into the steps.
- **`ship-it` step 4 default.** It removes the merged PR's worktree and local branch, then every other worktree under `.claude/worktrees/` whose branch has a merged PR (found with `gh pr list --head <branch> --state merged`). It removes them with `git worktree remove`, never `--force`, and deletes a local branch only when it has no commits beyond its merged PR's head. It reports what it kept and why. A repo's `ship.md` can still override it.
- **`ship-it` after the merge.** It pulls the default branch in the main checkout only when that checkout is on it. Otherwise it fetches into the local default branch (`git fetch origin <default>:<default>`) and says the checkout was left alone.
- **Moving a repo.** Run the updated `setup-dsh` in it. Move the repo's risk rules into the config, or into a rules module when they need code. Point its critic or delegate script at the shared module. Replace the review command in its `AGENTS.md`. Shrink any `ship.md` worktree clean-up text it duplicates to a pointer. Delete the old script, hook and shared tests. Each move is one PR in that repo.

## Testing Decisions

- A good test checks what the tool does from outside: which diffs get which verdict, what the command prints, writes and exits with. It does not check how the tool parses or stores internally.
- **The module's exports**: `decide` (with config, with a rules module, with both, and with neither), `options`, `agyArgs` and `outcome`. No real `agy` runs. Prior art: the newest repo copy's test file, which tests `decide`, `options`, `agyArgs` and `outcome` this way, and dsh's existing review tests.
- **The command**: run `dsh-outside-review` against a temporary git repo, with a fake `agy` on the PATH. Check the verdict's first line, the findings JSON, the run-log line, `skipped` with no config, `review unavailable` when `agy` is missing, and exit 0 in every case. Prior art: dsh's existing review test, which puts a fake `agy` on the PATH.
- **The skills** (`setup-dsh`, `ship-it`) are prompts and get no automated tests. The three moves test them: `setup-dsh` runs in each repo, and `ship-it` merges each move's PR, which tests the worktree clean-up.
- **Each move**: old and new verdicts on the repo's last five merged PRs must match, or each difference is explained in the move's PR.
- dsh's `node test.js` stays green.

## Out of Scope

- A second review round, or reviewing with any tool but `agy`.
- Risk rules richer than path globs plus line regexes in JSON. Anything more goes in the repo's rules module.
- Stacked PRs.
- Changing what the review asks Gemini or its findings' schema.
- Repos other than the three that carry a copy today; they get the tool through `setup-dsh` when next set up.
- Publishing the tool as an npm package.

## Further Notes

- dsh is public, so neither this spec nor the shared tool names the three repos. Each move is a ticket in that repo's own tracker, blocked in practice by this spec's dsh tickets being merged.
- `setup-dsh` and `ship-it` are edited in place; only a new skill starts in `in-progress/`.
- The tool needs `agy` and its signed-in Gemini quota. On a machine without them, the verdict is `review unavailable`, as today.
