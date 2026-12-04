# he-sidecar

A Hebrew side window for a Claude Code session. It translates each turn and answers follow-up questions in Hebrew, without adding anything to the main session's context.

- `/he-ui` opens the window (Chrome app mode) for the current session.
- `/he-new` starts a fresh side chat.

In the window:

- **Context scope**: `תור אחרון` sends the latest turn plus the session's first request (fast); `כל הסשן` sends the whole transcript.
- **Model**: any model `agy models` lists (Gemini through the Antigravity CLI, no Claude quota), Claude Haiku, or Claude Fork (exact session context; uses Claude quota). Each answer's footer shows the model, latency, tokens and a `Claude tokens` badge.
- **Auto-translate**: off by default. When on, it translates Claude's reply after each finished main turn into Hebrew, and only while the window is open.

Your choices in the window (scope, both models, auto-translate) are saved in `~/.config/he-sidecar/settings.json`, so every new window and session starts with them.

## How it works

The mod (`hooks/register.ts`) starts `server/server.mjs` with the session: a node server on `127.0.0.1` with a random port and token. The mod sends it the transcript after every main turn and runs the Claude calls it asks for. Command answers are display-only, so the main session never sees them. `agy` runs in a per-session folder under the temp dir, never in the repo, since it cannot be made read-only. The server deletes that folder and exits when the session ends, when the mod's pipe closes, or when its parent process dies.

## Requirements

- `node` on `PATH`
- Antigravity CLI (`agy`) signed in, for the Gemini models
- Google Chrome, for the app window (otherwise open the printed URL)

## Tests

```bash
node --test test/server.test.mjs   # server: token, streaming, shutdown
claude plugin test .               # mod: display-only command answers
```
