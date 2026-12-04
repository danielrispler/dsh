# he-sidecar

A Hebrew side window for a Claude Code session. It translates each turn and answers follow-up questions in Hebrew, without adding anything to the main session's context.

- `/he-ui` opens the window (Chrome app mode) for the current session.
- `/he-new` starts a fresh side chat.

In the window:

- **Context scope**: `תור אחרון` sends the latest turn plus the session's first request (fast); `כל הסשן` sends the whole transcript.
- **Model**: any Gemini model your API key can use (no Claude quota), Claude Haiku, or Claude Fork (exact session context; uses Claude quota). Each answer's footer shows the model, latency, tokens and a `Claude tokens` badge.
- **Auto-translate**: off by default. When on, it translates Claude's reply after each finished main turn into Hebrew, and only while the window is open.

Your choices in the window (scope, both models, auto-translate) are saved in `~/.config/he-sidecar/settings.json`, so every new window and session starts with them.

## Setup

1. Install: `/plugin install he-sidecar@dsh`. It is listed in the dsh marketplace but not auto-enabled.
2. Put a Gemini API key in `~/.config/he-sidecar/gemini-api-key` (one line, `chmod 600`), or export `GEMINI_API_KEY` before starting Claude Code. Use a key on a billed project: on the free tier Google may use the content to improve its products, and the transcript holds your code.
3. Run `/he-ui`.

Requirements: `node` on `PATH`; Google Chrome for the app window (otherwise your default browser opens).

## How it works

The mod (`hooks/register.ts`) starts `server/server.mjs` on the first `/he-ui`: a node server on `127.0.0.1` with a random port and token, refusing any other `Host`. From then on the mod sends it the transcript after every main turn and runs the Claude calls it asks for. Command answers are display-only, so the main session never sees them.

The server calls the Gemini API directly: a plain model call with no tools, so nothing in the transcript can make it touch files or run commands. Questions run one at a time; each sends the context once, then the side chat. The server exits and deletes its log folder when the session ends, on a signal, or when its parent process dies.

## Tests

```bash
node --test test/server.test.mjs   # server: token and Host check, streaming, auto-translate input, settings, queueing, shutdown
claude plugin test .               # mod: display-only command answers
```
