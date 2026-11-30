# Verified hook payloads

Captured live on Claude Code 2.1.326 (macOS, headless `claude -p`) during the truce spikes on 2026-11-30. `session_id`, `transcript_path` and `cwd` are present on every event and omitted below; IDs are shortened. Use these as test fixtures.

## Skill loaded by Claude

`PreToolUse`, matcher `Skill`:

```json
{"hook_event_name": "PreToolUse", "tool_name": "Skill", "tool_input": {"skill": "probe-skill"},
 "tool_use_id": "toolu_…", "prompt_id": "…", "permission_mode": "default", "effort": {"level": "medium"}}
```

`PostToolUse`, matcher `Skill`. The skill body is not included:

```json
{"hook_event_name": "PostToolUse", "tool_name": "Skill", "tool_input": {"skill": "probe-skill"},
 "tool_response": {"success": true, "commandName": "probe-skill"}, "tool_use_id": "toolu_…", "duration_ms": 2}
```

For a `context: fork` skill, `tool_response` adds `"status": "forked", "agentId": "…", "result": "…"`.

`PreToolUse` for `Read` (used for `SKILL.md` reads) was not captured; it is a slice 1 open check.

## Skill typed by the user

`/probe-skill` fires `UserPromptSubmit` and then `UserPromptExpansion`. The Skill hooks do **not** fire:

```json
{"hook_event_name": "UserPromptExpansion", "prompt": "/probe-skill", "expansion_type": "slash_command",
 "command_name": "probe-skill", "command_args": "", "command_source": "projectSettings"}
```

## Subagents

`SubagentStart` carries no skill names. The preloaded skills must be read from the agent definition named by `agent_type`:

```json
{"hook_event_name": "SubagentStart", "agent_type": "general-purpose", "agent_id": "a1294…"}
```

Tool events inside a subagent add `agent_type` and `agent_id`:

```json
{"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": "echo FORKRAN"},
 "agent_type": "general-purpose", "agent_id": "a1294…"}
```

Whether subagent events carry the parent's `session_id` was not checked.

## Compaction

`/compact` in a resumed session fired these in order:

```json
{"hook_event_name": "PreCompact", "trigger": "manual", "custom_instructions": null}
{"hook_event_name": "SessionStart", "source": "compact", "model": "claude-opus-5-5"}
{"hook_event_name": "PostCompact", "trigger": "manual", "compact_summary": "<analysis>…"}
```

A resumed session fires `SessionStart` with `"source": "resume"`, plus `seconds_since_last_response`, `context_tokens`, `prompt_cache_likely_expired` and `estimated_cache_write_usd`.

## Hook outputs that worked

- **Context for Claude** (obeyed on `PreToolUse`, `PostToolUse`, `UserPromptSubmit`, `UserPromptExpansion`, `SubagentStart`, `SessionStart`):

  ```json
  {"hookSpecificOutput": {"hookEventName": "<event>", "additionalContext": "…"}}
  ```

- **Redirect a skill load** (worked; not used in v1, see ADR 0001):

  ```json
  {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "allow", "updatedInput": {"skill": "merged-skill"}}}
  ```

- **Notice to the user.** `{"systemMessage": "…"}` from `PreToolUse` or `UserPromptExpansion` arrived in stream-json as the event below. Claude did not see it (asked to quote it, it answered `NONE`):

  ```json
  {"type": "system", "subtype": "informational", "content": "PreToolUse:Skill says: …", "level": "notice"}
  ```

  How it looks in the interactive terminal was not checked.

## Behaviours observed

- A `context: fork` skill's `PreToolUse` injection went to the parent session; the forked run did not receive it.
- In 3 of 33 benchmark runs Claude loaded a skill with `Read` on its `SKILL.md`, so no Skill hook fired.
- A one-line rule injected via `additionalContext` survived `/compact` only because the summary quoted it. A real 288-word Bridge was reduced to its title. `SessionStart` (`source: compact`) `additionalContext` was confirmed to land after compaction.

## Runtime checks (slice 1)

Measured live on Claude Code 2.1.326 (macOS, headless `claude -p --model haiku`, claude.ai subscription auth, no `ANTHROPIC_API_KEY`) on 2026-11-30. The probe was a `UserPromptSubmit` command hook running a Node script that spawns `sh -c 'sleep 8; <write timestamp to a file>'` and exits.

### Detached child from a hook

- **Detached** (`spawn(..., {detached: true, stdio: 'ignore'})`, i.e. new session, stdin/stdout/stderr on `/dev/null`, then `unref()`): the hook script ran for **1 ms** (measured inside the hook, from start to exit). The child's file **appeared**, 8.02 s after the hook exited (hook end 1796069705151, file 1796069713173, ms epoch). It survived the end of `claude -p` itself: the whole `claude -p` run took 5.8 to 6.3 s, less than the 8 s sleep.
- **No delay to Claude Code.** Wall time of `claude -p "say hi"` over 3 rounds: no child (control) 5758, 5965, 5750 ms; detached 5752, 5753, 6271 ms. The first detached run measured 2516 ms against 2764 ms for the stdout-inherited run, so the run-to-run spread (about 0.5 s) is larger than any difference.
- **stdout inherited** (`stdio: ['ignore', 'inherit', 'inherit']`, the child still in its own session): also no wait. The hook exited in 1 ms, `claude -p` finished in 6.3 to 6.6 s (rounds of 3: 6280, 6598, 6271 ms) and the child's file still appeared. A child that wrote `LATE-STDOUT` to the inherited stdout after 8 s, when `claude -p` had already exited, still went on to write its file, and the text appeared in neither the stream-json output nor stderr (0 matches). So Claude Code does not wait for the pipe to close, and a write to it after the hook returned is silently lost. This was not tested in an interactive session.
- Use `/dev/null` for all three streams anyway, as the spec says. Output the child must keep goes in a file it opens itself.

### Cost on subscription auth

`claude auth status` reported `"authMethod": "claude.ai"`, and `ANTHROPIC_API_KEY` was unset. The stream-json `result` event of `claude -p "say hi" --output-format stream-json --verbose` carried `total_cost_usd`:

```json
{"type": "result", "subtype": "success", "is_error": false, "num_turns": 1,
 "total_cost_usd": 0.00027194000000000003, "duration_ms": 1195, "duration_api_ms": 1014,
 "usage": {"input_tokens": 2, "cache_read_input_tokens": 26074, "output_tokens": 22},
 "model_usage_since_last_result": {"claude-haiku-5-5": {"costUSD": 0.00027194000000000003, "costBasis": "list"}}}
```

The value is a list-price equivalent (`"costBasis": "list"`), not money charged, which is what the benchmark's $75-equivalent ceiling needs. It is a top-level field of the `result` event.
