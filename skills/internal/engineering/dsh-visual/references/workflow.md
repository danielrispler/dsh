# DSH visual explanation workflow

Local integration for dsh-explain-diff and dsh-session-brief. The caller owns investigation, content, explicit invocation, and learning policy. Use visual-explainer for presentation, with a continuous scrolling document and optional section navigation. Read its style guide before authoring. Keep sufficient explanatory prose for learning; numerical prose and source line numbers do not need decorative charts.

## Author and preserve evidence

Write complete HTML directly, with inline CSS, JavaScript, diagrams, and images. Use native details for supporting depth and revealed answers. Use the caller's output path; for diff lessons use `<out-dir>/YYYY-MM-DD-<topic>.html`. `<out-dir>` is the folder named in the repo's `docs/agents/explanations.md` (written by `/setup-dsh`), or `~/code-explanations/<project>/` when that file is absent. Keep existing artifacts by choosing `-vN` when a name exists. Narration and Markdown export are optional features only when requested; their absence must not block normal generation. Prefer local/system font fallbacks; disclose external font or library dependencies if used.

Write the editable page as `src/<artifact-name>/template.html`. Never type a source line number or excerpt by hand: write `{{ref:path|start text}}`, `{{ref:path|start text|end text}}` or `{{excerpt:path|start text|end text}}`, with `path@rev` to pin a passage to another revision and `outer>inner` to scope a start or end match (`->` and `=>` stay literal; write `\>` for any other literal `>` and `\|` for a literal `|`; build.py rejects a scope that would split `<T>` or also matches literally). Then run build.py:

```sh
python3 -I <dsh-visual-dir>/scripts/build.py <src-dir> <out.html> --repo <root> --rev <rev> [--scope TEXT] [--base REV]
```

It resolves every placeholder against `git show <rev>:<path>`, fails on an ambiguous or missing match or a leftover `{{`, and writes `<out.html>`, `<src-dir>/page.html` and `<src-dir>/evidence.json` (path, line range, revision, excerpt and SHA-256 per source). Record sources that are not repository passages, such as tracker reads, in an `other_sources.json` list beside the template; build.py copies it into evidence.json. Label proposals, illustrative models, and unavailable evidence in the page.

For presentation revisions, edit the archived HTML, preserve the dated evidence, and save a new artifact version. Refresh factual claims only when requested or correcting an identified error; record changed claims and the reason, recheck affected sources, and preserve the earlier snapshot. Existing player artifacts retain their original archives and can still use the legacy renderer/validator in the deprecated `dsh-html-player` skill (dsh: `skills/internal/deprecated/dsh-html-player`). Its lesson/template-specific validator does not validate this new format.

## Verify and deliver

Run verify.mjs on the built page:

```sh
node <dsh-visual-dir>/scripts/verify.mjs <page.html> [--shots all]
```

It loads the page in Chrome at 390px and 1280px, light and dark, and fails on page overflow (naming the culprits), page errors, console errors, failed requests, SVG text rendered under 12px (per figure), a body background that ignores the colour scheme, duplicate ids, dead `#` links, and inline scripts that fail `node --check`. It writes `<page>.verify.json` and screenshots under `<page-dir>/verify/`. Fix every failure before delivery. Look at both first-viewport screenshots yourself.

The tools do not check contrast, keyboard focus, details/navigation behaviour, custom interactions, reduced motion, paragraph length, or whether a simulation matches the implementation. Check those by hand where they apply, and report each check you could not perform; source and syntax checks alone do not establish visual quality.

Save a short timing note beside the artifact with measured start/end and available phase durations; label unavailable measurements. After successful available checks, open the final page with the platform opener unless the user opts out. Report opener failures, return a clickable absolute artifact path, and disclose material verification limitations. Learning completion remains the project's decision.
