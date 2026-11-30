# Template controls and regression contract

Read when debugging or changing template controls; ordinary lesson authoring uses the renderer without loading the template.

## Controls

Keep a compact narration strip in the same header row as navigation, between the step controls and copy/settings buttons on desktop. Use an icon play/pause control with an accessible action label, a short sentence seek bar, speed up to 2×, voice selection, and reading scope. Keep descriptive labels available to assistive technology and in tooltips; let the strip wrap on narrower screens. Put browser-reported Premium/Enhanced voices first in a labeled group and other voices in a second group; classify by reported voice name rather than inventing quality metadata. Prefer an available premium/enhanced voice initially, preserve the reader's explicit selection, and explain an empty quality group when none are reported. Cancellation remains internal to navigation and seeking.

Provide header settings for light/dark/system appearance and reading text size, with browser-local preference persistence when available. Include a copy-current-page-as-Markdown button on every step. Export headings, prose, deeper explanations, source excerpts, links, code, and a textual account of diagrams/current experiment state while excluding interface controls. Use clipboard copying with a selectable Markdown fallback if access is unavailable.

Native speech has no exact audio-duration/seek interface: label the bar as sentence position, restart speech at the selected sentence, and show progress without invented timestamps. Narration follows the active step and highlights visible prose below the header. When changing the lesson/question manually, stop narration and refresh its position. Narration includes collapsed explanatory sections and opens them when reached without interrupting playback. Whole-lesson narration may read question prompts; concealed quiz answers stay concealed until manually revealed.

Use available browser voices; local voices support offline listening where installed. Reading remains usable if speech is unavailable. Report unavailable speech or playback errors in the player with a practical next action. Preserve cancellation guards so obsolete speech events cannot advance a new playback run. If the user explicitly wants an actual audio timeline/export, use an appropriate authorized audio source instead of presenting sentence progress as seconds.

## Integration

The template substitutes TITLE (twice), PROJECT, LESSONS, and EXTRA_SCRIPT. The renderer substitutes in one pass, so lesson examples containing those strings stay literal. Extra JavaScript is inserted inside the player's IIFE and shares its lexical scope: use unique names and the existing `byId`, `stopSpeech()`, and `prepare()` helpers. Check the assembled script for syntax and binding collisions.

Source previews retain both formatted HTML and the original Markdown. Keep analyzed code/data escaped. Custom diagrams need text equivalents for Markdown export.

## Full regression after template changes

Check saved document structure, unique IDs, internal links, source previews/pointers, template substitutions, asset independence, and script syntax. Exercise navigation, answer reveals, model scenarios, narration of collapsed explanations without interruption, concealed quiz answers, play/pause/resume, 2× speed, voice grouping/late voice loading, sentence seeking, cancellation, and unavailable speech. Verify theme/text-size settings and persistence, page-specific Markdown export, and its clipboard fallback. Inspect desktop/mobile layouts in both themes. Distinguish simulated speech-control checks from actual audible voice verification and state material limits honestly.

For an unchanged template, inspect one desktop and one mobile layout in one theme and exercise custom diagrams/experiments. New content can overflow independently of player code. Full regression uses a browser with mocked speech events for deterministic race checks; report audible playback separately.

Use desktop widths 1440 and 1900 and mobile width 390. Check compact header alignment, no horizontal document overflow, all lessons, previews, and custom state transitions. Do not infer visual quality from DOM assertions alone.
