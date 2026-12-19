# Model map: tiers follow model families, not pinned versions

## Problem Statement

`ticket-routing` sends each ticket to a model by its tier. On Claude Code the skill names aliases (`opus`, `sonnet`, `haiku`) that move to each new model on their own. On Codex and `agy` it names exact, dated IDs: `gpt-6.2-astra`, `gpt-6.2-sol`, `gpt-6-luna` and `gemini-4-hydrogen-medium`. Each new model release means editing the skill by hand, and the edits already lag: Codex now lists `gpt-6.3-astra` as its top model and calls `gpt-6.2-astra` "Previous generation".

The same pins are copied into eight of my repos' `docs/agents/ticket-routing.md`, which take precedence over the skill. A fix in the skill would not reach them, so every release means nine edits. Those repos already name `agy` models by family with an effort placeholder (`gemini-4-neon-<effort>`), but the `4` in it still pins them to one generation.

Nothing warns when a pinned model goes stale. A retiring model is found only when its launch is refused.

## Solution

A harness's **model map** (repo settings) names, for each tier, either a **family**, a single word such as `astra` or `neon` that follows the newest version of that family in the harness's **catalog**, or one fixed model, a full ID such as `gpt-6.2-astra`. Before the first launch of a run, the skill reads the catalog once for each harness the run uses and resolves every entry it needs to a model ID. A new release is then picked up with no edits.

The skill keeps no dated IDs. Its Codex and `agy` default tables go. When a Codex tier has no entry, the skill suggests a family (`astra`/`sol`/`luna`) and asks. An `agy` tier with no entry is never asked about: it runs on Claude Code.

When a run hits a problem, the skill asks: a fixed model missing from the catalog, a Codex model marked for retirement, a family that no longer matches (for example after a rename) or matches two models equally, or a family entry when the catalog cannot be read. The answer is used for that run only. When the catalog was read, the skill also prints the line to save; it never edits the settings mid-run.

`setup-dsh` section D offers to run each catalog command and records families by default. Once this ships, the eight repos replace their pinned columns with family names.

## User Stories

1. As a developer, I want my model map to name a family, so that a new model release reaches my runs with no edits.
2. As a developer, I want to name one fixed model when I choose to, so that I can stay on a model I trust.
3. As a developer, I want the skill to tell a family from a fixed model by its form (a single word is a family, an ID with a hyphen is fixed), so that it can tell them apart even when the catalog cannot be read, and a removed fixed model never resolves to some other model.
4. As a developer, I want a family to resolve to its newest version in the catalog, so that "newest" means what the harness offers today.
5. As a developer, I want Codex models that are hidden, or marked for retirement, left out when resolving a family, so that a family never resolves to a model that is going away.
6. As a developer, I want a family to match only models of exactly that family (`astra` matches `gpt-6.3-astra`, not `gpt-6.3-astra-mini`), so that a variant never takes a tier by accident.
7. As a developer, I want versions compared as numbers (`6.10` after `6.2`, `6.1` after `6`), so that "newest" is right.
8. As a developer, I want a tie for newest to stop with a question, so that the skill never picks between equals by chance.
9. As a developer, I want an `agy` entry to take the route's effort into its model ID, and `--effort` passed with the same value, so that the ID and the flag never disagree.
10. As a developer, I want a fixed `agy` entry to carry an `<effort>` placeholder (`gemini-4-neon-<effort>`), so that I can stay on one generation and still follow each ticket's effort.
11. As a developer, I want a family whose models carry no version number to resolve to its only member, so that unversioned families such as `helium` still work.
12. As a developer, I want the catalog read once per harness before the first launch of a run, so that a run does not query it per ticket.
13. As a developer, I want only the tiers and efforts the run will use checked, including escalation targets, so that an unused entry never blocks a run.
14. As a developer, I want the same check when I work one ticket in the current session (`implement`) and when Codex itself spawns the implementers, so that every path resolves models the same way.
15. As a developer, I want a fixed model that is missing from the catalog to stop that tier with a question, so that I learn about it before a launch fails.
16. As a developer, I want a question when a fixed Codex model is marked for retirement, offering to keep it or use the replacement Codex names, with the retirement date when Codex gives one, so that I can move before it is gone.
17. As a developer, I want a family that matches nothing in the catalog to stop with a question, so that a renamed family fails loudly, not silently.
18. As a developer, I want a fixed model used as saved when the catalog command fails, so that a broken catalog does not stop a run whose IDs are known.
19. As a developer, I want a family entry to prompt for a concrete model ID when the catalog command fails, with no line to save, so that the skill never guesses an ID and never tempts me to replace a good family entry with a pin.
20. As a developer, I want the skill to suggest a family when a Codex tier has no entry, so that I answer with one word.
21. As a developer, I want an `agy` tier with no entry, including a tier a failed `agy` ticket escalates to, to run on Claude Code, so that the skill never asks me to rank Gemini models from a catalog with no capability data.
22. As a developer, I want the custom mapping to accept `agy` only for tiers its model map covers, and the worker-choice question skipped when Codex is not installed and `agy` covers no tier, so that I am never offered a choice that cannot run.
23. As a developer, I want my answer to a model question used for this run only, so that the run goes on without touching the repo's settings.
24. As a developer, I want the skill to print the exact line to add to the settings after such an answer, when the catalog was read, so that I can save it in one paste.
25. As a developer, I want the skill never to edit the settings file mid-run, so that the main checkout stays clean.
26. As a developer, I want only me to move a model between tiers, so that the routing rules keep meaning what I set.
27. As a developer, I want the `Route outcome:` line to record the resolved model ID (`codex/gpt-6.3-astra`), not the family, so that the evidence shows which version did the work.
28. As a developer, I want the run's report to name each tier's resolved model ID, per effort for `agy`, so that I see what a family resolved to.
29. As a developer, I want Claude Code to keep its aliases unchanged, so that the harness that already works is left alone.
30. As a developer running `setup-dsh`, I want section D to offer to run each installed harness's catalog command, so that I pick from what my plan actually offers.
31. As a developer running `setup-dsh`, I want section D to suggest families, not versions, so that a new repo starts with a model map that does not go stale.
32. As a developer running `setup-dsh`, I want to type entries myself when a catalog command fails or I decline it, so that setup never depends on the catalog.
33. As a developer running `setup-dsh`, I want only the tiers I set written to the settings, so that unset tiers keep the skill's behaviour.
34. As a developer, I want the skill's examples to use placeholder IDs, so that the text itself does not go stale.
35. As a developer, I want `node test.js` to fail when the ticket-routing or setup-dsh skill text names a dated Codex or Gemini ID, so that no one pins a version again.
36. As a developer with one of the eight repos, I want its model map changed to family names after the skill ships, so that it gets new releases too.
37. As a developer, I want each repo's update as its own commit, pushed only after I approve it, so that I control what lands in each repo.

## Implementation Decisions

- **Terms.** ticket-routing's Terms section, already updated, defines Harness, Family, Model map, Catalog and Candidate. The skill and setup-dsh use them throughout. "CLI" stays only in shell-command context.
- **Where the model map lives.** In the repo settings, as today: `AGENTS.md`/`CLAUDE.md` first, then `docs/agents/ticket-routing.md`, each tier resolved on its own. No per-user file and no cache.
- **Catalogs.** Codex: `codex debug models`, JSON. Each model has `slug`, `visibility` (`list` or `hide`), `priority`, `description` and `upgrade` (null, or `{model, retirement_at}`). `agy`: `agy models`, one `<id>\t<display name>` per line, with the effort as the ID's last part and no tier, cost or retirement data. Both run outside the sandbox; `agy` needs a local port and writes logs under `~/.gemini`. Its launch needs the same access, so where a launch can run, its catalog can too.
- **Fixed model or family.** Decided by form, with no catalog needed: an entry with no hyphen is a family; any other entry is a fixed model. This applies to Codex and `agy`; Claude Code passes its entries as they are.
- **Resolving a family.** Codex: candidates are `visibility: list` models with `upgrade` null whose ID ends in `-<family>`. `agy`: candidates are IDs of the form `gemini-<family>-<effort>` or `gemini-<version>-<family>-<effort>`, with the route's effort filled in. The newest candidate wins, comparing the version as dot-separated numbers (`6` equals `6.0`; `6.10` is newer than `6.2`). A family whose IDs carry no version has one candidate. No candidate, or a tie for newest: ask.
- **Fixed `agy` models and effort.** A fixed `agy` entry may contain `<effort>`, filled in from the route before the lookup. A fixed `agy` entry without it is used as written, with `--effort` set to the effort its ID ends in, so the ID and the flag never differ.
- **Fixed models and the catalog.** A fixed model counts as in the catalog at any `visibility`; the `list`/`upgrade` filter applies only to resolving families.
- **Checking the model map.** Once per run, before the first launch: after the worker choice in `implement-spec`, before starting in `implement`, and before the first `spawn_agent` when Codex spawns the implementers. It covers each harness the run uses, only for the tiers assigned to it and the tiers its tickets can escalate to on it, and for `agy` only the efforts those tickets route to. The catalog read here serves the whole run, including routes changed at spawn time.
  - A tier with no entry: Codex asks, suggesting its family; `agy` runs the tier on Claude Code.
  - A fixed model in the catalog: used. With Codex `upgrade` set: ask whether to keep it or use `upgrade.model`, giving `retirement_at` when it is set.
  - A fixed model not in the catalog: ask.
  - A family: resolved, or asked about as above.
  - The catalog command fails: fixed models are used as saved, and a refused launch goes to the existing "selected model is unavailable" rule. Family entries are asked about.
- **Asking.** One question per harness and tier. When the catalog was read, it suggests a family (Codex: `astra` strong, `sol` medium, `luna` cheap; `agy`, only for an existing entry that failed: `neon` strong, `carbon` medium, `hydrogen` cheap), resolves a family answer against that catalog, and prints the settings line to save. When the catalog could not be read, it asks for a concrete model ID, suggests no family and prints no line. The answer holds for this run only. It never edits the settings mid-run.
- **Removed from the skill.** The Codex default table, the `agy` `cheap` default, and every dated ID in its text. The examples use placeholders.
- **`agy` coverage.** An `agy` tier with no model map entry runs on Claude Code at that tier. A failed `cheap` `agy` ticket escalates to `medium` on `agy` only when `agy` covers `medium`; otherwise to Claude Code `medium`. The custom mapping, the only worker choice that names `agy`, accepts it only for covered tiers. When Codex is not installed and `agy` covers no tier, skip the worker-choice question and run every ticket on Claude Code.
- **Route outcome.** The candidate records the resolved model ID.
- **Run report.** Names each tier's resolved model ID for each harness the run uses; for `agy`, one ID per effort used.
- **Claude Code.** Unchanged: the aliases `opus`, `sonnet`, `haiku`, and the pre-run environment check.
- **setup-dsh section D.** For each installed harness, offer to run its catalog command, then ask for the model map, suggesting families. If the command fails or the user declines, they type entries. Write only the tiers set. Claude Code needs an entry only to override its aliases.
- **The eight repos.** After the skill merges, each repo's `docs/agents/ticket-routing.md` replaces its Codex column with `astra`/`sol`/`luna` and its `agy` column with `neon`/`carbon`/`hydrogen`. That is one commit per repo, pushed after the user approves. Their copied `agy` launch prose stays as it is.

## Testing Decisions

- A good test checks what the skill does from outside, in a real run: what each tier resolves to, what the run asks and reports, what the `Route outcome:` line says. It does not check how the prose is worded.
- **Guard in `node test.js`.** A check that fails when the ticket-routing or setup-dsh skill text contains a dated Codex or Gemini ID (shaped like `gpt-<n>…` or `gemini-<n>-…`). Prior art: `test.js` already checks skill and plugin structure across the repo.
- **One real trial.** In one of the eight repos, after its update: run `setup-dsh` section D, then a short `implement-spec`. Check that families resolve to the newest catalog models (today `gpt-6.3-astra` and `gemini-4-neon-<effort>`), that the run report names them, and that the `Route outcome:` lines record those IDs. Updating the other repos then confirms it works in each.
- Prior art for prompt-only skills: the outside-review spec, whose skills get no automated tests and are tested by real runs.
- dsh's `node test.js` stays green.

## Out of Scope

- Claude Code model selection, which already follows aliases.
- Failing fast in a run where the skill cannot ask (headless). No caller runs ticket-routing headless today.
- A per-run notice that a newer version exists. Families make it unnecessary for most entries, and fixed models are fixed on purpose.
- Mapping tiers from catalog metadata (descriptions, priority).
- Per-user model maps, or a local file that takes precedence over the repo settings.
- Testing how `agy` handles a model ID whose effort differs from `--effort`; the design never passes differing values.
- The `agy` launch prose copied into the eight repos' settings.
- `docs/worker-choice/codex-smoke.md`, a record of a past run.

## Further Notes

- The family names in the suggestions (`astra`/`sol`/`luna`, `neon`/`carbon`/`hydrogen`) are the one place a vendor rename still needs an edit. A rename only loses the suggestion; the run asks instead of failing silently.
- The `agy` family-to-tier suggestions come from the mapping I had already chosen in my repos, not from catalog data.
- No ADR: every decision here is cheap to reverse.
