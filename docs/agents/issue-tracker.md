# Issue tracker: GitHub

Specs and tickets for this repo live as GitHub issues; use the `gh` CLI for all operations. This is the maintainer's chosen workflow: no spec or ticket files in the repo.

- **Spec**: one issue per feature, titled `<feature> v<N> spec`, labelled with the feature's name only (no status label). `$to-spec` publishes here.
- **Tickets**: `$to-tickets` creates each ticket as a **sub-issue of its spec issue**, so the spec issue is the one handle for the whole feature.
- **In the repo**: only what code and agents read as files stays under `docs/<feature>/`: the glossary (`CONTEXT.md`), ADRs, prompts and fixtures. The spec issue links to them by URL.

## Conventions

- **Create an issue**: `gh issue create --title "..." --body-file <file> --label <feature> --label <status>`.
- **Read an issue**: `gh issue view <number> --json number,title,body,labels,assignees,comments`.
- **List issues**: `gh issue list --state open --label <feature> --json number,title,labels,assignees`.
- **Comment**: `gh issue comment <number> --body "..."`.
- **Labels**: `gh issue edit <number> --add-label "..."` / `--remove-label "..."`.
- **Close**: `gh issue close <number> --comment "..."`.

Infer the repo from `git remote -v`; `gh` does this inside a clone. GitHub shares one number space across issues and PRs, so a bare `#42` may be either.

## Tickets

- **Body**: `## What to build`, a `Spec: #<spec issue>` line, `## Acceptance criteria` as checkboxes, and `## Route` holding the `- **Route:**` line ([`ticket-routing`](../../skills/in-progress/ticket-routing/SKILL.md)).
- **Labels**: the feature's name (e.g. `truce`), plus one status label from [triage-labels.md](./triage-labels.md): `ready-for-agent`, or `ready-for-human` for a ticket only the user can do.
- **Blocking**: GitHub's native issue dependencies: `gh api --method POST repos/<owner>/<repo>/issues/<n>/dependencies/blocked_by -F issue_id=<blocker-db-id>`, where the database id comes from `gh api repos/<owner>/<repo>/issues/<blocker> --jq .id` (not the `#number`). Create tickets in dependency order so blockers exist first.
- **Sub-issue**: `gh issue edit <spec> --add-sub-issue <ticket>` (`gh` 2.94+).

## Publish

When a skill says "publish to the issue tracker", create the issues above: a spec as its own issue, tickets as its sub-issues. Replacing an existing ticket set needs the user's approval of the new breakdown first.

## Read, frontier and claim

- **Read**: `gh issue view`; the user passes the number.
- **Frontier**: open sub-issues of the spec issue labelled `ready-for-agent`, no assignee, and no open blocker (`gh api repos/<owner>/<repo>/issues/<n> --jq .issue_dependencies_summary.blocked_by` is `0`). Lowest number wins.
- **Claim**: `gh issue edit <n> --add-assignee @me` before any work.

## Implementing a spec

`/implement-spec #<spec issue>` runs that spec's sub-issues by these rules (given a ticket number instead, find its parent spec issue); where the installed skill differs, follow this section.

- **Integration branch.** Name it `issue-<feature>`, cut from `main`, and push it when created. Merge `origin/main` into it at the start of each pass.
- **Routing.** Spawn every implementer by its ticket's route, by `ticket-routing`. A `ready-for-human` ticket goes to the user; its dependents wait until the user says it is done and it is closed.
- **Before spawning.** Spawn a ticket's implementer only once its blockers are merged into the integration branch, as the branch's `git log` shows. First refresh the ticket against the branch: paths it names that moved or were renamed.
- **Worktrees.** Each implementer works in its own worktree on its own branch, cut from the integration branch's tip, and builds there; it never shares build or cache output with another worktree.
- **Brief.** Every implementer and fix brief points at the ticket issue and the spec issue, and includes: "Run each new test red, an assertion failure, not an import failure, before writing its fix."
- **Checks.** A ticket is green when `node test.js` and the checks its acceptance criteria name all pass in its worktree.
- **Merges.** Merge tickets into the integration branch one at a time, re-running the checks on the merged result.
- **Unmet criteria.** A criterion that stays unmet moves to a new follow-up issue, linked from the original, before the original is closed.
- **Blocked commands.** An implementer that hits a command auto mode blocks reports the command and stops; pass it to the user, and resume the implementer once they have run or allowed it.
- **Resolve.** Once the ticket is merged into the integration branch, tick its criteria in the issue body, then close it with a comment holding the resolution, the merge commit and the `Route outcome:` line.
- **Final review.** Once every sub-issue is closed, run `/code-review` on the integration branch; the implementer that fixes its findings runs on the `strong` tier.
- **Finish with a PR.** Push the branch and open a PR against `main`, its body written with `$pr` and closing the spec issue. Merge only when the user asks.
