# Visual components

For ordinary authoring, copy the relevant ready-to-fill blocks from [assets/component-patterns.html](../assets/component-patterns.html) into `lessons.html` and render with `--components --validate --open`. Styles and the trace runtime are inlined and archived automatically; revisions using archived inputs keep the exact saved assets. Use [the component gallery](../assets/component-gallery.html) only to compare alternatives or revise their design. The author selected these defaults on 2026-10-05: **comparison A (side-by-side), flow A (compact pipeline), evidence A (structured table), trace B (event log with state)**. Start with those forms when their families are relevant; use another form when it explains the actual mechanism better. The gallery preserves both alternatives for future comparison. The gallery is a design reference, not the lesson player template.

Choose by teaching purpose:

| Family | A | B |
| --- | --- | --- |
| Before/after | Side-by-side behavior for contrasting approaches | Annotated change for a small code/configuration edit |
| Flow | Compact pipeline for component relationships | Event sequence for ordering and recovery |
| Evidence | Table for comparing scenarios | Outcome blocks for observations needing explanation |
| Interactive trace | Spatial states for divergence/synchronization | Event log for explaining how the current state arose |

The selected reusable forms are `.ed-compare`, `.ed-flow`, `.ed-evidence`, and `.ed-trace`. A trace is an ordered list of authored events, each with `data-published`, `data-worktree`, `data-lease`, one `h3` and one `p data-read`. Its runtime handles previous/next/reset, current state, Markdown export and narration refresh. It is an explorable recorded ordering, not a free-play state simulator; use custom code when arbitrary action ordering is part of the learning question. Keep source/evidence interpretation in authored content. Reuse only relevant blocks. Keep the lesson player's existing navigation, narration, themes, text size and Markdown export. Adapt colors to its CSS variables; namespace custom classes and IDs. Reuse `stopSpeech()` and `prepare()` when interactions change visible content. Add `data-markdown` textual equivalents for visuals and exclude controls with `data-copy-ignore`. The gallery's selection/storage/copy controls are for reviewing proposals, not part of a generated lesson.

Tables need readable cell padding, left-aligned headers, row separation, meaningful column widths, and a mobile layout or local overflow container. Results should distinguish observed success, expected failure, and unverified behavior using words as well as color. Measurements state units, scope and exclusions beside the values.

State experiments should display the relevant components separately, the connection or blocked action between them, and what changed after each event. A button-driven paragraph alone does not make a concurrency mechanism visible. Name simplifications and connect observations to their inspected evidence.

Before declaring the artifact visually inspected, view screenshots or a real browser at desktop and mobile widths, including the actual evidence and experiment steps. DOM checks establish structure/behavior; screenshots establish layout. Keep full control regression scoped to player-template changes as defined in template-contract.md.
