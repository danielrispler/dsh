# dsh

**daniel-skill-hub** — agent skills for real engineers. Install once, use everywhere.

This repo ships to two audiences:

- **Open network** — mirrored to public GitHub. Install with the public `skills` CLI.
- **Closed network** — mirrored to internal GitLab. Install with the same public `skills` CLI pointed at the mirror via `GH_HOST` (or `grab-skills` for anon-archive installs).

Jump to [Open network](#open-network) or [Closed network](#closed-network).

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
| [ship](skills/engineering/ship/SKILL.md) | Merge a PR by the repo's `docs/agents/ship.md`. |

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
authoritative catalog (24 plugins). One is first-party: `truce`, which detects skills whose
instructions clash and injects a Bridge you approve (`/truce`); its benchmark lives in `bench/truce/`.
On the last full run (246 runs, [`bench/truce/results.md`](bench/truce/results.md)) a Bridge
raised rule compliance on the SKILLCLASH suite from 77.7% to 85.8% and cut one skill taking
over the other on 3 real skill Pairs from 26.7% to 0%; on the 2 hardest real Pairs it gave
no gain (75.4% vs 78.5%). Samples are small (n = 10–48 per arm), so read these as directional. Skills and plugins are **separate lanes** — `grab-skills`
installs skills, the marketplace installs plugins.

Only **offline-friendly** plugins are served — nothing that needs runtime network, SaaS MCP,
or a downloaded LSP binary. Vendored set: `code-review`, `pr-review-toolkit`, `feature-dev`,
`commit-commands`, `code-modernization`, `code-simplifier`, `claude-md-management`, `hookify`,
`skill-creator`, `plugin-dev`, `mcp-server-dev`, `agent-sdk-dev`, `security-guidance`,
`claude-security`, `session-report`, `receipts`, `project-artifact`, `math-olympiad`,
`explanatory-output-style`, `learning-output-style`, `frontend-design`, `claude-code-setup`,
`ralph-loop`. **Excluded** (won't run offline): every `*-lsp`, `mcp-tunnels`, and all
`external_plugins/*` (SaaS MCP). _Caveat: a few plugins ship hooks as shell scripts — verify
those on the closed net's Windows shell before relying on them._

### Auto mode (recommended, zero manual install)

The checked-in [`.claude/settings.json`](.claude/settings.json) declares the marketplace
(`extraKnownMarketplaces`) and enables every plugin (`enabledPlugins`) except those opted out in
`scripts/gen-marketplace.sh` (`OPT_OUT`, currently `truce`, which you enable yourself). Opening `dsh` — or any
repo carrying the same two keys — auto-installs the whole set, no per-plugin command. To wire
another repo, copy those two keys from `dsh`'s `.claude/settings.json` into its
`.claude/settings.json`. The marketplace `url` there must point at the internal GitLab mirror
(currently the `// FILL ME` placeholder `https://gitlab.internal/platform/dsh.git`); set
`DSH_GIT_URL` and re-run `scripts/gen-marketplace.sh` to bake in the real one.

### Manual install (fallback)

Closed net is Windows-only; add the marketplace once, then install any plugin:

```cmd
/plugin marketplace add https://<host>/<namespace>/dsh.git
/plugin install code-review@dsh
```

`/plugin marketplace add` also accepts a **local clone path** instead of a URL (fully
air-gapped machine). Both make zero Anthropic calls. For offline resilience, set
`CLAUDE_CODE_PLUGIN_KEEP_MARKETPLACE_ON_FAILURE=1` (keep the last-good clone if a mirror
`git pull` fails).

### For developers (open net only)

Re-vendor from upstream and regenerate the catalog + auto-install config:

```bash
bash scripts/vendor-plugins.sh          # clone upstream, copy the offline-friendly set, strip .git
bash scripts/gen-marketplace.sh         # regenerate marketplace.json + .claude/settings.json
DSH_GIT_URL=https://<host>/<ns>/dsh.git bash scripts/gen-marketplace.sh   # bake real mirror URL
node test.js                            # verify plugins/ ↔ marketplace.json ↔ enabledPlugins sync
```

To add one plugin by hand: drop it under `plugins/<name>/` (must contain
`.claude-plugin/plugin.json` with matching `name`), then run `gen-marketplace.sh`. See
[CLAUDE.md](CLAUDE.md) for the registration rules.

## Open network

### For users

Install skills with the public `skills` CLI — pick which skills and which agents:

```bash
npx skills@latest add danielrispler/dsh
```

Closed network? See [Closed network](#closed-network) — same command, redirected via `GH_HOST`.

### For developers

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

Skills that need per-repo settings (`ship`, `release`, the explainer output folder) read them from `docs/agents/*.md`; run `/setup-dsh` once in each repo to write them. `dsh-explain-diff` and `dsh-session-brief` use the third-party [`visual-explainer`](https://github.com/nicobailon/visual-explainer) skill: install it with the `skills` CLI. See [CLAUDE.md](CLAUDE.md) for the
registration rules (`README.md` + `plugin.json` + bucket `README.md`).

## Closed network

Inside a closed network there is no public GitHub or npm — the repo is mirrored to an
internal GitLab. Use the **same public `skills` CLI** as the open network, redirected to
the mirror with the `GH_HOST` env var (the CLI clones `https://%GH_HOST%/<owner>/<repo>.git`).
The closed network is **Windows-only**, so commands below use Windows syntax.

### For users

Closed-net twin of the [open-network](#open-network) command — same CLI, host swapped.
Replace `<host>` with the internal GitLab host and `<namespace>` with the project namespace.

**Set once per machine** (persists to new terminals — reopen after running):

```cmd
setx GH_HOST <host>
```

Then reopen the terminal and install:

```cmd
npx skills@latest add <namespace>/dsh
```

Or, without persisting, set it for the current PowerShell session only:

```powershell
$env:GH_HOST="<host>"; npx skills@latest add <namespace>/dsh
```

The mirror project must be anonymously HTTPS-clonable; otherwise the CLI falls back to
`gh`/SSH (set `GIT_SSH_COMMAND`/creds).

**Alternative — `grab-skills`** (anon-archive install, no git needed): downloads the repo
archive over public-read HTTP and shows a grouped picker of the skills, copying chosen dirs into `~/.claude/skills`. Run from the internal npm
mirror:

```bash
npx @internal/grab-skills                 # picker → ~/.claude/skills
npx @internal/grab-skills --dest <dir>    # install elsewhere
npx @internal/grab-skills --ref <branch>  # pull a non-default branch
```

Space toggles a skill, enter confirms. Picking zero is fine. Deprecated and in-progress
skills are never offered. Requires Node ≥18 and `tar` on PATH.

### For developers

The CLI lives at the repo root: [`cli.js`](cli.js), [`package.json`](package.json),
[`test.js`](test.js).

Before publishing, set the two GitLab constants at the top of `cli.js` (marked `// FILL ME`),
or export them as env vars:

| Constant | Env | Meaning | Example |
|----------|-----|---------|---------|
| `GITLAB_BASE` | `GITLAB_BASE` | Internal GitLab origin | `https://gitlab.internal` |
| `PROJECT_PATH` | `SKILLS_PROJECT` | `namespace/project` | `platform/skills` |
| — | `SKILLS_REF` | Default ref (else `main`) | `main` |

Also confirm the internal package scope and mirror URL in `package.json`
(`name`, `publishConfig.registry`).

Archive URL used: `{GITLAB_BASE}/{PROJECT_PATH}/-/archive/{REF}/{repo}-{REF}.tar.gz`,
piped through `tar xz --strip-components=1` (strips GitLab's `project-ref-<sha>` top dir).

Verify:

```bash
node test.js                              # offline scan + frontmatter parse + exclusion/dedup
GITLAB_BASE=… SKILLS_PROJECT=… node cli.js --dest /tmp/skilltest   # inside the net: live picker
curl -sI "{GITLAB_BASE}/{PROJECT_PATH}/-/archive/main/skills-main.tar.gz"  # expect 200, no token
```

Then publish to the internal mirror (`npm publish`) and `npx @internal/grab-skills` from a
clean machine.

External skills are copied as-is — only the skill folder lands in `~/.claude/skills/<name>`;
their own `install.sh`/plugin wiring is not run.

## License

MIT
