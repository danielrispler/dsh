# Issue tracker: local Markdown

Specs and tickets for this repo live as Markdown files under `docs/<feature>/`.

## Layout

- The spec is `docs/<feature>/SPEC.md`.
- Tickets are one file each at `docs/<feature>/tickets/<NN>-<slug>.md`, numbered from `01`.
- Each ticket has a `**Blocked by:**` line (ticket numbers, or `None`), a `**Status:**` line, its acceptance criteria as checkboxes, and a `- **Route:**` line ([`ticket-routing`](../../skills/in-progress/ticket-routing/SKILL.md)).
- Status is one of `ready-for-agent`, `needs-human` (a ticket only the user can do), `claimed`, `done`.
- Notes, findings and the resolution append under a `## Comments` heading at the bottom of the file.

## Publish

When a skill says "publish to the issue tracker", write the files above. Replacing an existing ticket set needs the user's approval of the new breakdown first.

## Read, frontier and claim

- **Read**: open the ticket file; the user passes its number or path.
- **Frontier**: tickets whose status is `ready-for-agent` and whose every blocker is `done`. First by number wins.
- **Claim**: set `Status: claimed` and save before any work.

## Implementing a spec

`/implement-spec` runs a spec's tickets by these rules; where the installed skill differs, follow this section.

- **Integration branch.** Name it `issue-<feature>`, cut from `main`, and push it when created. Merge `origin/main` into it at the start of each pass.
- **Routing.** Spawn every implementer by its ticket's route, by `ticket-routing`. A `needs-human` ticket goes to the user; its dependents wait until the user says it is done.
- **Before spawning.** Spawn a ticket's implementer only once its blockers are merged into the integration branch, as the branch's `git log` shows. First refresh the ticket against the branch: paths it names that moved or were renamed.
- **Worktrees.** Each implementer works in its own worktree on its own branch, cut from the integration branch's tip, and builds there; it never shares build or cache output with another worktree.
- **Brief.** Every implementer and fix brief points at the ticket file and the spec, and includes: "Run each new test red, an assertion failure, not an import failure, before writing its fix."
- **Checks.** A ticket is green when `node test.js` and the checks its acceptance criteria name all pass in its worktree.
- **Merges.** Merge tickets into the integration branch one at a time, re-running the checks on the merged result.
- **Unmet criteria.** A criterion that stays unmet moves to a new follow-up ticket, linked from the original, before the original is marked `done`.
- **Blocked commands.** An implementer that hits a command auto mode blocks reports the command and stops; pass it to the user, and resume the implementer once they have run or allowed it.
- **Resolve.** Tick the criteria, append the resolution and the `Route outcome:` line under `## Comments`, and set `Status: done`, in the commit that merges the ticket.
- **Final review.** Once every ticket is done, run `/code-review` on the integration branch; the implementer that fixes its findings runs on the `strong` tier.
- **Finish with a PR.** Push the branch and open a PR against `main`, its body written with `$pr`. Merge only when the user asks.
