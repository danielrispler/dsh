---
name: truce
description: Settle contradictions between skills. `/truce` lists what needs a decision; `/truce allow <a> <b>` marks a Pair as needing no Bridge.
disable-model-invocation: true
---

Run the core as `CLAUDE_PLUGIN_DATA="${CLAUDE_PLUGIN_DATA}" python3 "${CLAUDE_PLUGIN_ROOT}/core/truce.py" <command>`, called `truce` below. The core owns every state change; this skill only reads its output and relays it. Terms (Pair, Clash, Bridge, Stale, Allow) are defined in `docs/truce/CONTEXT.md` of the dsh repo.

Arguments: `$ARGUMENTS`

## No arguments: review

1. Run `truce status`. It prints JSON: `pending` (Clashes, each `skills` and `reason`), `stale` (Bridges whose skill changed, each `skills` and `lead`), `missing_bridges` (bridged Pairs whose Bridge file is missing or empty, each `skills` and `path`), `corrupt` (paths of unreadable records truce moved aside), `unavailable`, `bridges`, `allows`.
2. Print each `pending` Pair as `<a> + <b>: <reason>`, then each `stale` Pair as `<a> + <b>: Stale, a skill changed since approval`, then each `missing_bridges` Pair as `<a> + <b>: Bridge file missing or empty at <path>, nothing is injected; run /truce <a> <b> to redraft it`.
3. For each `corrupt` path print `Unreadable record moved aside: <path>. The Pair will be checked again; delete the file to clear this notice.`
4. When `unavailable` is above 0, print `N Pairs use skills not available here`.
5. Print one status line: `truce: <bridges> approved Bridges, <allows> Allows`.
6. When `pending`, `stale`, `missing_bridges` and `corrupt` are all empty, add: nothing is pending, and a Bridge can still be made by hand with `/truce <a> <b>`.

Done when steps 2 to 6 are printed from the JSON, with nothing invented.

## `allow <a> <b>`

1. Run `truce allow <a> <b>` with the two names as typed.
2. Exit 0: print `Allowed <a> + <b>: no Bridge needed, and it stays allowed after either skill is edited.`
3. Non-zero: print the core's stderr line as the error. The core stored nothing.

Done when the Pair is reported allowed, or the error is printed.

## Any other arguments

Print that the form is not available yet, with the two forms above.
