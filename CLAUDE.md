Skills live under `skills/`, grouped into bucket folders:

- `engineering/` — daily code work
- `productivity/` — daily non-code workflow tools
- `misc/` — kept around but rarely used
- `in-progress/` — drafts not yet ready to ship. Linked by `scripts/link-skills.sh` so they can be tried in real repos; a draft that would clash with a skill a repo already has takes a `-next` suffix until promotion.
- `deprecated/` — no longer used; never linked

Every new skill starts in `in-progress/` and moves to a bucket once it has worked in a real repo.

Work moves from `$grilling` to `$to-spec`, `$to-tickets`, then implementation. Specs are local Markdown (`docs/<feature>/SPEC.md`); tickets are GitHub issues. To read, write, claim or implement them, read `docs/agents/issue-tracker.md`; status labels are in `docs/agents/triage-labels.md`. When drafting tickets or spawning implementers, use `$ticket-routing`. Planning runs at effort `high`, `/implement-spec`'s orchestration at `medium`; the user sets them with `--effort` or `/effort`, since a session cannot change its own effort.

A skill that needs per-repo settings reads them from `docs/agents/<name>.md` in the repo, and `setup-dsh` gains a section that writes that doc. Skill text names no specific repo, person or machine path: dsh is public.

Every skill in `skills/{engineering,productivity,misc}/` must have a reference in the top-level `README.md` and an entry in `.claude-plugin/plugin.json` (path form `skills/<bucket>/<name>`). Skills in `in-progress/` and `deprecated/` must not appear in either.

Each skill entry in the top-level `README.md` must link the skill name to its `SKILL.md`.

Each bucket folder has a `README.md` that lists every skill in the bucket with a one-line description, with the skill name linked to its `SKILL.md`.

## Plugins (marketplace)

`plugins/` is a separate top-level tree of full Claude Code **plugins** (commands + agents +
hooks + skills). Most are vendored from `anthropics/claude-plugins-official` with `.git` stripped
and a `REFERENCE.md` each; first-party plugins written here need no `REFERENCE.md`. `dsh` is itself
the marketplace: `.claude-plugin/marketplace.json` lists every plugin, and `.claude/settings.json`
(`extraKnownMarketplaces` + `enabledPlugins`) auto-installs the set closed-net. The opt-out is the
`OPT_OUT` list in `scripts/gen-marketplace.sh`: an opted-out plugin is listed in the marketplace but
left out of `enabledPlugins`, so it is not auto-installed. Names on the list without a `plugins/`
folder are skipped.

This is a distinct lane from skills — `grab-skills`, `link-skills`, `plugin.json`, and the
skill tables in `README.md` do **not** cover `plugins/`.

Do not hand-edit `.claude-plugin/marketplace.json` or the `extraKnownMarketplaces`/
`enabledPlugins` keys of `.claude/settings.json` — they are generated. After adding or
removing a `plugins/<name>/` dir, run `scripts/gen-marketplace.sh` to regenerate both.
`scripts/vendor-plugins.sh` (open-net only) re-vendors the offline-friendly set from upstream
and calls `gen-marketplace.sh`. Every `plugins/<name>/` must have a
`.claude-plugin/plugin.json` whose `name` equals `<name>`; `test.js` enforces
`plugins/` ↔ `marketplace.json` ↔ `enabledPlugins` sync.
