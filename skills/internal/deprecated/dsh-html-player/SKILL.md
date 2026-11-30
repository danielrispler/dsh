---
name: dsh-html-player
description: Shared self-contained guided HTML player for dsh-explain-diff and dsh-session-brief. Use for their rendering, visual components, narration, validation, export, and presentation updates.
---

# DSH HTML Player

Provide the common presentation engine for `dsh-explain-diff` and `dsh-session-brief`. The calling skill owns the content, investigation scope, delivery wording, and project workflow. This skill adds no quiz, reading quota, learning stop, tracker operation, or implementation authorization. It can be reached automatically by either caller; their explicit-only invocation policies remain unchanged.

Resolve `<html-dir>` from this skill's installed directory, resolved from the skill catalog. Keep player assets and scripts here as their single maintained source. Do not copy them into calling skills or rewrite the template during ordinary authoring.

For visual component selection, read [references/components.md](references/components.md). Selected defaults are comparison A, flow A, evidence A, and trace B. Keep diagrams meaningful, labels readable on mobile, and distinctions explicit in words as well as color. Preserve the full-width layout while retaining readable paragraph lengths. Use only components relevant to the calling skill's purpose.

## Author and render

For ordinary generation, use the selected ready-to-fill forms in [assets/component-patterns.html](assets/component-patterns.html) for relevant comparisons, flows, evidence, and traces. Author lesson content in `lessons.html`; `--components` supplies their theme-aware styles and event-trace behavior, so `extra.js` is needed only for interactions the reusable forms cannot express. Reuse inspected context and verified links. Then execute the renderer without reading or retyping the player template:

```sh
python3 <html-dir>/scripts/render.py --title "…" --project "…" --lessons lessons.html --out ~/code-explanations/<project>/YYYY-MM-DD-<topic>.html --repo-root <repo> --scope "…" --components --validate --open
```

The command preflights structure, archives the inlined component assets, validates, opens the final HTML, and saves renderer phase timings in `<artifact>.timing.json`. These timings exclude agent authoring and visual inspection. Add `--extra extra.js` for custom interactions and `--rev <commit> --base-rev <commit>` for committed work. Without `--rev`, source previews are checked against working-tree/external files and saved as dated excerpts with fingerprints. The renderer archives editable inputs, evidence metadata, and the exact template in `src/<artifact-name>/` beside the output, preserving earlier artifacts with `-vN` filenames.

Prefix lesson IDs with `lesson-` and custom interaction IDs with a topic prefix so they cannot collide with player controls such as `next` and `previous`. Each step is `<section class="lesson" id="lesson-unique-id" data-title="Short label">` with one `<h1>`; use at least two. Put `data-read` on a parent or its children, never both. Use native `<details>` for depth and concealed answers. Custom code can call `byId`, `stopSpeech()`, and `prepare()` inside the shared template script; stop speech and refresh narration when custom navigation changes visible text.

Use `<details class="source-preview" data-source="path#Lstart-Lend">`, a summary, rendered passage in `.markdown-preview`, and HTML-escaped original Markdown in `<pre class="source-markdown" hidden data-copy-ignore>`. Use repository-relative paths, absolute paths for external files. Legacy `path, lines a–b` is accepted during migration. Use `data-copy-ignore` for UI and `data-markdown` for textual equivalents of visuals. Escape analyzed code/data in `<pre><code>`; JSON-encode labels inserted into JavaScript.

For revisions, target edits in the durable `lessons.html`/`extra.js`, then render from that directory; title/project, evidence, and saved template are reused. Presentation-only changes preserve dated content. Explicit refreshes or corrected claims use `--refresh-evidence --change-note "changed claims and reason"` (and `--rev` if needed). This rechecks all previews, so update their excerpts first. Use `--template` only to deliberately change the saved template. Read [references/template-contract.md](references/template-contract.md) when debugging or changing controls, settings, narration, or export; run its full regression after template changes.

## Gotchas

- Literal template tokens in lesson examples are valid; substitution happens only in the template, in one pass.
- Nesting `data-read` repeats narration. Concealed answers should stay inside closed details.
- Extra JavaScript shares the player's lexical scope; validate assembled syntax and test custom behavior.
- Source line references drift. Preserve the explained revision or dated evidence, not today's replacement text.
- Add only recurring or surprising corrections here.

## Validate and inspect

The renderer’s `--validate` (also implied by `--open`) runs mechanical validation in the same process. For independently checking an existing artifact, run `python3 <html-dir>/scripts/validate.py <artifact> <repo-root> [--rev <commit>]`. Fix failures and rerun. It checks durable reproduction, structure, IDs/anchors, previews/evidence, inline assets, and assembled JavaScript syntax (requires Node). Snapshot validation checks archived excerpts, not today's files. Exit 0 means mechanical checks passed, 1 indicates errors, and 2 reports unreconstructed historical evidence. For migration only, `render.py --allow-unverified` preserves unavailable historical excerpts with explicit limitations; report them, never call them verified.

Inspect one desktop and one mobile layout in one theme for each artifact, plus custom diagrams/experiments. Full control regression is needed only after template changes. Judge teaching accuracy and simulation faithfulness separately; understanding is established by the project's learning stop. Distinguish mocked speech tests from audible playback. Report missing prerequisites and evidence honestly.

## Open and deliver

After successful validation, open the final HTML automatically using `--open`, unless the user opts out. Report opener failures; a saved path alone is not evidence it opened. Return a clickable absolute artifact path and material validation/narration limitations. The calling skill supplies the remaining delivery and workflow requirements.

## Timing

Retain a short timing note beside the artifact with the generation start/end and available phase boundaries (inspection, authoring, rendering, validation/repair, visual inspection, opening). Use measured command durations or session timestamps; label combined intervals and unavailable measurements. Reuse inspected context and visual components to reduce repeated authoring while preserving the teaching/evidence requirements. For the motivating historical diagnosis, read [references/timing-2026-10-05.md](references/timing-2026-10-05.md) only when investigating performance.
