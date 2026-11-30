---
name: dsh-session-brief
description: "Create a readable visual HTML brief explaining the session context, mission, issue, goal, and missing information. Invoke only by name: /dsh-session-brief in Claude Code, $dsh-session-brief in Codex, by name in Antigravity."
---

# DSH Session Brief

Create an orientation for the start of a session: enough context for the reader to understand today's work and discuss it. The deliverable is an HTML brief, not a planning interview or a completed-work lesson. Invoke only when the user names this skill.

## Ground the brief

Use the conversation and available session records first. Follow the project's context-reading instructions and inspect only relevant missing context. When the project has a learning guide (such as `docs/agents/learning.md`), follow it; read domain guidance before code exploration and issue-tracker guidance before read-only tracker access. Use Wayfinder context already established when applicable; ordinary briefing does not start Wayfinder.

Explain what is known and plainly state what information is missing. Separate recorded facts, user-agreed goals, proposals, and inference. If no mission, issue, or finish line is established, say so rather than inventing one or making the reader answer an interview before receiving the brief. Date tracker snapshots and link their sources. Report unavailable sources without implying they were inspected.

Gather only enough evidence to explain:

- Where the session starts: current state and relevant previous work.
- The issue or task, why it matters, and how it fits the system.
- The known mission, intended outcome, and finish line.
- Relevant settled decisions, unresolved questions, blockers, and missing information.

This invocation authorizes brief generation only. Keep project files, tracker state, and learning status unchanged. Reading the brief does not complete a learning stop or authorize implementation.

## Lead with visuals and examples

Open with a short statement of where we are and what today is about. Make diagrams and concrete examples the main explanation when relationships, ordering, or alternatives matter: a system map, a before/after example, a short event trace, or side-by-side options. Use prose to connect and interpret the visuals rather than repeat them. A useful default is orientation and system map → concrete problem example → today's focus/options → goal and missing information. Adapt the number of sections to the available context; sparse context can use one section.


Keep the main path light enough to read before work: one idea per section, descriptive mini-headings, generous spacing, one visual or code example, and a few short bullets. Move technical caveats and supporting reasoning into closed “More detail” controls; keep facts that change today's goal or reveal missing evidence visible. Avoid dense paragraphs and sentence-heavy tables. Compare alternatives with separate cards containing short action, outcome, and cost bullets; use tables only for compact values.

Unfold examples as before → change → result rather than showing every state at once. Use readable code blocks, consistent colors, and explicit labels such as “old function” and “new caller.” Explain what to notice in one short sentence. Keep a few main sections with clearly separated mini-sections; add a section when it separates different ideas, not merely to reduce word count. Treat the brief as an easy entry into work, not a comprehensive lesson.

Keep prior history and detailed settled decisions in collapsed “Background and decision sources” details. Surface only the prior constraint needed to understand today's mission. Keep source dates and links available there. Do not make the reader traverse a separate history lesson before reaching the problem.

Use labeled example values to show causality: for a capture problem, show an old function and its caller, a multi-file change, and the mismatched result a poorly coordinated capture could retain. Mark illustrative scenarios and proposed mechanisms explicitly; they are not implementation evidence. Visuals should teach a relationship or consequence, not decorate paragraphs. Give each visual a text equivalent, keep labels readable on mobile, and convey distinctions with words as well as color.

Define unfamiliar vocabulary in place. Teach relevant Rust concepts with TypeScript comparisons when useful. Put secondary depth in native `<details>`. No quiz, recall exercise, simulator requirement, or full diff analysis. Avoid padding sparse context with empty sections.

## Visual HTML presentation

Read and use the installed `visual-explainer` skill and its `references/style-guide.md`. Resolve its directory from the skill catalog, for example `~/.agents/skills/visual-explainer`; report a missing dependency. Follow the dsh-visual workflow at `references/workflow.md` in the installed `dsh-visual` skill (resolve its directory from the skill catalog) for output paths, archived source evidence, verification, revisions, and opening. This dependency does not invoke dsh-explain-diff or its post-work workflow.

Author one continuous scrolling HTML page with clear headings and anchor navigation when useful. Default to the Paper register for reading; use diagrams to show today's system and problem. Put supporting depth in native `<details>`. Include source excerpts only when they help orientation. The brief owns its content and scope; retain enough reasoning to explain the mission even when visual-explainer's default figure/prose ratio would omit it.

Save at `<out-dir>/YYYY-MM-DD-session-brief-<topic>.html`, with `<out-dir>` as the dsh-visual workflow defines it. Preserve it as a dated opening snapshot; refresh only at the user's request, retaining the earlier version. Return a clickable absolute path with one short sentence describing its scope and any material missing context or checks that could not be performed. End after delivering the brief; do not advance the project workflow.
