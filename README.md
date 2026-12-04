# dsh

**daniel-skill-hub** — agent skills for real engineers. Install once, use everywhere.

## Install

Install skills with the public `skills` CLI — pick which skills and which agents:

```bash
npx skills@latest add danielrispler/dsh
```

## Skills

### Engineering

_Skills for daily code work._

| Skill | Description |
|-------|-------------|
| [dsh-explain-diff](skills/engineering/dsh-explain-diff/SKILL.md) | Readable visual HTML explainer for a diff, branch, PR or ticket, with core reading and open-ended checks. |
| [dsh-session-brief](skills/engineering/dsh-session-brief/SKILL.md) | HTML orientation brief for the start of a session: current state, goal and missing context. |
| [dsh-visual](skills/engineering/dsh-visual/SKILL.md) | Shared workflow and tools for the dsh explainers: build with verified source references, check rendering. |
| [release](skills/engineering/release/SKILL.md) | Prepare the repo's next release as a Release PR, by the repo's `docs/agents/release.md`. |
| [setup-dsh](skills/engineering/setup-dsh/SKILL.md) | Configure a repo for the dsh skills that need per-repo settings (`docs/agents/*.md`). |
| [ship-it](skills/engineering/ship-it/SKILL.md) | Merge a PR by the repo's `docs/agents/ship.md`, or only clean up if it is already merged. |
| [ticket-routing](skills/engineering/ticket-routing/SKILL.md) | Route each ticket to a model tier and effort (`strong`/`medium`/`cheap`), so easy tickets run on cheaper models. Setup and evidence: [README](skills/engineering/ticket-routing/README.md). |

### Productivity

_Skills for daily non-code workflow tools._

| Skill | Description |
|-------|-------------|
| [hebrew-pr](skills/productivity/hebrew-pr/SKILL.md) | Open a GitHub PR from the current branch with a Hebrew-language description (English conventional-commit title, Hebrew body). |

## Full plugins (marketplace)

Beyond skills, `dsh` is also a Claude Code **plugin marketplace**. `plugins/` holds full
plugins (commands + agents + hooks + skills), most vendored from
[`anthropics/claude-plugins-official`](https://github.com/anthropics/claude-plugins-official),
and the repo's [`.claude-plugin/marketplace.json`](.claude-plugin/marketplace.json) is the
authoritative catalog (23 plugins). `truce`, which settles contradictions between skills,
now lives in its own repo and marketplace:
[`danielrispler/skill-truce`](https://github.com/danielrispler/skill-truce). `sidechat`
(formerly `he-sidecar`), a side window that mirrors a live session in your own language and
answers follow-up questions off the main context, lives in
[`danielrispler/claude-code-sidechat`](https://github.com/danielrispler/claude-code-sidechat) (private while v1 is built).

Skills and plugins are **separate lanes**: the `skills` CLI installs skills, the marketplace
installs plugins.

Vendored set: `code-review`, `pr-review-toolkit`, `feature-dev`,
`commit-commands`, `code-modernization`, `code-simplifier`, `claude-md-management`, `hookify`,
`skill-creator`, `plugin-dev`, `mcp-server-dev`, `agent-sdk-dev`, `security-guidance`,
`claude-security`, `session-report`, `receipts`, `project-artifact`, `math-olympiad`,
`explanatory-output-style`, `learning-output-style`, `frontend-design`, `claude-code-setup`,
`ralph-loop`. Not vendored: every `*-lsp`, `mcp-tunnels`, and all `external_plugins/*`.

### Auto mode (recommended, zero manual install)

The checked-in [`.claude/settings.json`](.claude/settings.json) declares the marketplace
(`extraKnownMarketplaces`) and enables every plugin (`enabledPlugins`) except those opted out in
`scripts/gen-marketplace.sh` (`OPT_OUT`, currently empty). Opening
`dsh` — or any repo carrying the same two keys — auto-installs the whole set, no per-plugin
command. To wire another repo, copy those two keys from `dsh`'s `.claude/settings.json` into its
`.claude/settings.json`.

### Manual install

Add the marketplace once, then install any plugin:

```
/plugin marketplace add danielrispler/dsh
/plugin install code-review@dsh
```

`/plugin marketplace add` also accepts a local clone path instead.

### Maintaining the plugins

Re-vendor from upstream and regenerate the catalog + auto-install config:

```bash
bash scripts/vendor-plugins.sh          # clone upstream, copy the vendored set, strip .git
bash scripts/gen-marketplace.sh         # regenerate marketplace.json + .claude/settings.json
node test.js                            # verify plugins/ ↔ marketplace.json ↔ enabledPlugins sync
```

To add one plugin by hand: drop it under `plugins/<name>/` (must contain
`.claude-plugin/plugin.json` with matching `name`), then run `gen-marketplace.sh`. See
[CLAUDE.md](CLAUDE.md) for the registration rules.

## Developing skills

Work against the repo directly. Link skills into Claude Code, Codex and Antigravity:

```bash
bash scripts/link-skills.sh   # symlink skills into ~/.claude/skills and ~/.agents/skills; add Antigravity entries
(cd skills/engineering/dsh-visual/scripts && npm install)   # verify.mjs needs playwright-core
bash scripts/list-skills.sh   # list all available skills
```

Each skill lives in `skills/<bucket>/<name>/`:

```
skill-name/
├── SKILL.md           # required — frontmatter: name, description
├── REFERENCE.md       # optional — overflow content
└── scripts/           # optional — utility scripts
```

Buckets: `engineering`, `productivity`, `misc`, plus `in-progress` (linked drafts) and `deprecated`.

Skills that need per-repo settings (`ship-it`, `release`, the explainer output folder) read them from `docs/agents/*.md`; run `/setup-dsh` once in each repo to write them. `dsh-explain-diff` and `dsh-session-brief` use the third-party [`visual-explainer`](https://github.com/nicobailon/visual-explainer) skill: install it with the `skills` CLI. See [CLAUDE.md](CLAUDE.md) for the
registration rules (`README.md` + `plugin.json` + bucket `README.md`).

## License

MIT
