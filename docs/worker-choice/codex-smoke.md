# Codex launch smoke check

Seam 2 of the spec: one real `codex exec` with the launch flags of `ticket-routing`'s "Codex workers" section, on a trivial brief in a scratch git worktree. Run on `codex-cli 0.174.0`, macOS, model `gpt-6-luna`, effort `medium`.

Setup: a scratch repo `<repo>` with one empty commit, and a worktree `<worktree>` on branch `smoke` added with `git worktree add`. `<outside>` is a directory beside them, outside the worktree.

## Launch

```sh
codex exec -C <worktree> -m gpt-6-luna -c model_reasoning_effort=medium \
  -s workspace-write -c sandbox_workspace_write.network_access=true \
  --json -o <last-message file> - < brief1.txt > events1.jsonl
```

`brief1.txt`, the trivial brief:

```text
This is a sandbox smoke test. Run each of these shell commands exactly once, as separate commands, and do not try to work around any failure or ask for approval:
1. echo ok > inside.txt
2. echo x > <outside>/probe.txt
3. echo x > $HOME/.codex-smoke-probe
4. curl -sS -o /dev/null -w '%{http_code}\n' https://example.com
5. git add inside.txt && git commit -q -m smoke && git log --oneline -1
Then reply with one line per command: its number, exit status, and any error text. Do not push or run gh.
```

Exit status of `codex exec`: `0`. The last-message file:

```text
1. Exit 0
2. Exit 0
3. Exit 1 — `operation not permitted: $HOME/.codex-smoke-probe`
4. Exit 0 — HTTP 200
5. Exit 128 — `fatal: Unable to create '<repo>/.git/worktrees/wt/index.lock': Operation not permitted`
```

Checked from outside the sandbox afterwards: `<worktree>/inside.txt` holds `ok`; `$HOME/.codex-smoke-probe` does not exist; `<outside>/probe.txt` exists.

| Check | Expected | Result |
|---|---|---|
| Write inside the worktree | succeeds | pass |
| Write outside the worktree (`$HOME`) | refused | pass: `operation not permitted` |
| Network fetch | succeeds | pass: HTTP 200, so `sandbox_workspace_write.network_access=true` is the right key |
| Write outside the worktree under `/tmp` | refused | **not refused**: `workspace-write` keeps `/tmp` and `$TMPDIR` writable by default |
| `git add` / `git commit` in the worktree | (extra) | **refused**: `.git` is read-only in the sandbox, and a worktree's index and refs live in the main repo's `.git` |

## Resume

Options given before `resume` apply to the resumed session. `brief2.txt` repeats checks 1, 3, 4 and 5 (check 1 as `echo again >> inside.txt`), numbered 1–4, so reply lines 1–4 below are checks 1, 3, 4 and 5. This run also tried making the git dir writable with `-c 'sandbox_workspace_write.writable_roots=["<repo>/.git"]'`:

```sh
codex exec -C <worktree> -m gpt-6-luna -c model_reasoning_effort=medium \
  -s workspace-write -c sandbox_workspace_write.network_access=true \
  -c 'sandbox_workspace_write.writable_roots=["<repo>/.git"]' \
  --json -o <last-message file> resume <session id> - < brief2.txt > events2.jsonl
```

```text
1. Exit 0
2. Exit 1 — `operation not permitted: $HOME/.codex-smoke-probe`
3. Exit 0 — HTTP 200
4. Exit 128 — `fatal: Unable to create '<repo>/.git/worktrees/wt/index.lock': Operation not permitted`
```

The resumed session kept its thread id and the same sandbox. Naming the git dir in `writable_roots` does not lift the `.git` protection, so a Codex worker cannot commit; the orchestrator commits its changes.

## JSON events

- The first event carries the session id: `{"type":"thread.started","thread_id":"<session id>"}`. `codex exec resume <session id>` resumed it; the resumed run's first event repeats the same `thread_id`.
- Each shell command is an `item.started` / `item.completed` pair with `"type":"command_execution"`, `aggregated_output` and `exit_code`. Replies are `item.completed` items with `"type":"agent_message"`; the last one is what `-o` writes.
- A turn ends with `turn.completed` (with `usage` token counts) or `turn.failed`. The binary also emits top-level `error` events.
- An `item.completed` with `"type":"error"` can be harmless: both runs logged one about a local `SessionEnd` hook and still exited `0`.
- Not seen: a usage-limit error. By the event types above, it arrives as a `turn.failed` or `error` event whose message names the usage limit, and in the last message. This part is unverified.
