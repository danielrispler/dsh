---
name: dsh-explain-diff
description: "Creates a readable visual HTML explainer for a diff, branch, PR, or meaningful ticket, with scrolling sections, expandable depth, core reading, and open-ended checks. Invoke explicitly by name: /dsh-explain-diff in Claude Code, $dsh-explain-diff in Codex, by name in Antigravity."
metadata:
  source: https://gist.github.com/geoffreylitt/a29df1b5f9865506e8952488eac3d524
  original_revision: 126e7fe9eecaafadfe1ac8bb183d135812b608f2
---

# DSH Explain Diff

Produce an explainer that helps the reader explain the mechanism, predict behavior, challenge decisions, and suggest a next idea. Adapted from Geoffrey Litt's linked skill; his original remains separately available as `explain-diff-html`. This skill owns the explanation artifact. Session openings, planning, grilling, and ticket progression follow their existing workflows and project instructions.

## Investigate the full outcome

Resolve the ticket/range and base/result revisions; cover the meaningful outcome across small commits. Reuse the session brief, inspected files, and relevant diff already in context; re-read changed material. Start with the diff stat and relevant hunks, then changed symbols and the context necessary to understand them.

Build an initial model and a short list of open questions. Inspect callers, types, tests, configuration, decisions, or history to answer those questions. Stop when the important mechanisms, alternatives, invariants and their enforcement, failures/recovery, and system connections can each be explained from inspected evidence. Supporting a shallow list of claims is insufficient. Distinguish implementation, proposals, inference, and uncertainty; for design/research, teach decisions and evidence without implying code exists.

Fetch origin and name the explained revision and the tracker read time; recheck ticket state right before delivery. Take ticket dependencies from the tracker command named in the project's AGENTS.md; it lists open blockers only, so read closed ones from the tracker's dependency API; mark any other dependency as inferred.

## Visual lesson

Use one continuous scrolling page with clear section headings and anchor navigation for longer explanations. Lead each section with its takeaway and a concrete example or diagram. Keep deeper reasoning in expandable controls, with enough connected prose to teach the mechanism. Use steppers inside a figure only when event ordering benefits from them; the explanation itself stays readable without paging controls.

Default to 4–6 focused sections, each with a takeaway and example or diagram; put secondary depth in `<details>`. Expand when the mechanism needs it. Choose sections that fit the actual work; a useful sequence is:

1. **Orientation:** a brief of the current state, completed work, open questions, current focus, and lesson goal, grounded in the session brief and relevant ticket context with a source and date; fetch only missing context. Then explain the problem, prior behavior, and what changed. Define unfamiliar vocabulary when first used; offer prerequisite background on demand.
2. **Mental model:** architecture, component relationships, execution flow, and connections to the system. Show before/after examples and teach relevant language concepts in context, including Rust concepts actually used by the change.
3. **Decisions and consequences:** alternatives, why the choice fits, invariants and their enforcement, concrete failure/recovery scenarios, and validation evidence. Let the reader predict a scenario before revealing its reasoning when useful.
4. **Core reading:** 3–5 verified source passages, ordered by how the mechanism works, with file/line references, why each matters, and what to notice. Embed readable, formatted previews of relevant Markdown passages rather than making raw `.md` files the primary reading interface. Code previews preserve whitespace. Use fewer where appropriate; use decision/evidence passages for work without code. Check references at the explained revision.
5. **Knowledge check:** 3–5 substantive open-ended questions, scaled to the ticket, each readable in the scrolling page, about explanations, predictions, invariants, failures, trade-offs, or modifications. Hide each explanatory answer behind its own reveal. Multiple choice can supplement these when useful or requested.
6. **Next steps:** a short recap and map of possible next actions, showing prerequisites, remaining understanding gaps, and the recommended entry point where supported by project records. Label suggestions and dated tracker snapshots. Include 1–3 useful, verified optional external videos or author-written articles, reusing verified session links when relevant, each with a short reason to use it; prefer specific primary sources over generic search links.

Use diagrams, illustrated examples, small state tables, traces, or before/after views to make causality visible. Use visual-explainer’s diagram and layout guidance where it explains the mechanism. Make the mechanism visible in the relevant step: show separate components, changes, and relationships rather than relying on prose or a button-driven text summary alone. Build mechanism diagrams as inline SVG or HTML/CSS, with labels, example values, and text equivalents. Include screenshots or embedded images when a real interface or visual example teaches the concept; keep them inside the file. Write enough connected reasoning to explain why, with secondary detail on demand. A polished explanation or score alone does not establish understanding.

## Discovery and micro-worlds

Include a small simulator or explorable trace when timing, state, or interacting components are hard to visualize: concurrency, locks, revisions, recovery, or event ordering. Let the reader predict, change inputs/order, inspect state, and observe consequences. Name simplifications and verify examples against code, tests, or documented design. Introduce the experiment where it helps the model, rather than appending it mechanically.

## Visual HTML presentation

Read and use the installed `visual-explainer` skill and its `references/style-guide.md`. Resolve its directory from the skill catalog, for example `~/.agents/skills/visual-explainer`; report a missing dependency. Follow the dsh-visual workflow at `references/workflow.md` in the installed `dsh-visual` skill (resolve its directory from the skill catalog) for output paths, archived source evidence, verification, revisions, and opening. This skill owns the lesson content, core reading, and knowledge checks; visual-explainer owns presentation. Preserve teaching depth even when its default figure/prose ratio would omit necessary reasoning. Default to the Paper register for teaching, with diagrams appropriate to the mechanism.

## Delivery

Return the artifact and core reading pointers, with a concise description of the learning path and any material verification or presentation limitations. After successful validation, open the final HTML automatically using the platform opener (`open <artifact>` on macOS), unless the user explicitly opts out. Report opener failures; a saved path alone is not evidence that the file opened. Give the reader time to explore; conversational quizzes and learning completion follow the project's existing workflow.

