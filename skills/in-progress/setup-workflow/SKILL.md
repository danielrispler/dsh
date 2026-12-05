---
name: setup-workflow
description: Review and sync a repository's local implementation workflow settings.
disable-model-invocation: true
---

1. Require an explicit user invocation. Read `AGENTS.md`, `CLAUDE.md`, and existing `docs/agents/` files. Use the read-only exploration steps in the installed `setup-dsh` skill to find the default branch, checks, review policy, issue tracker, and merge procedure.
2. Propose a diff. Keep `AGENTS.md` as the shared entry point and import it from `CLAUDE.md`. Preserve Claude-specific guidance and existing human-edited instructions. Put the base branch in `docs/agents/workflow.json` as `{"base":"<branch>"}`. Point the agent instructions at the existing repo documents for check commands, review triggers, ticket routing and shipping. Create missing documentation only with the repo owner's input.
3. For a rerun, propose only missing wiring or an explicit migration of a known setting. Flag local edits for review. Apply the proposed diff once approved, then verify all referenced files exist and the base resolves. Machine-level hooks are installed separately.
