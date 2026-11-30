---
name: dsh-visual
description: "Shared workflow and tools for dsh visual explainers: build with verified source references, check rendering. Used by dsh-explain-diff and dsh-session-brief."
---

# DSH Visual

Follow `<dsh-visual-dir>/references/workflow.md` for output paths, evidence, verification, revisions and opening. Invoke explicitly by name: /dsh-visual in Claude Code, $dsh-visual in Codex, by name in Antigravity.

Build a page from `<src-dir>/template.html`, resolving every `{{ref:…}}` and `{{excerpt:…}}` placeholder at a pinned revision:

```sh
python3 -I <dsh-visual-dir>/scripts/build.py <src-dir> <out.html> --repo <root> --rev <rev>
```

Check the rendered page in Chrome at 390px and 1280px, light and dark:

```sh
node <dsh-visual-dir>/scripts/verify.mjs <page.html> [--shots all]
```

Both scripts take `--self-test`. verify.mjs needs `npm install` once in `scripts/`; it pins playwright-core and uses the installed Chrome.
