import type { EngineInterface, Register } from 'claude-code'

// The mod feeds the session (for Q&A and for auto-translating each reply, as the window's saved settings say) to a local node server (server/server.mjs) and runs
// the Claude-side model calls the server asks for. Every command answer is
// display-only, so nothing here reaches the main session's requests.

const TOOL_TEXT_CAP = 3000

type Msg = { role: 'user' | 'assistant'; text: string; isPrompt: boolean; tools: string[] }
type Server = { url: string; token: string }

const clip = (s: string) =>
  s.length > TOOL_TEXT_CAP ? `${s.slice(0, TOOL_TEXT_CAP)}\n…[cut ${s.length - TOOL_TEXT_CAP} chars]` : s

const shown = (text: string) => ({ text, isTextDisplayOnly: true as const })

let server: Server | undefined

async function post($: EngineInterface, path: string, body: unknown) {
  if (!server) return
  await $.http.fetch(`${server.url}${path}`, {
    method: 'POST',
    headers: { 'content-type': 'application/json', 'x-he-token': server.token },
    body: JSON.stringify(body),
  })
}

async function pushTranscript($: EngineInterface, isTurnEnd: boolean) {
  const messages = await $.session.messages()
  if ('deny' in messages) return
  const out: Msg[] = messages.map(m => ({
    role: m.role,
    text: m.text,
    isPrompt: m.role === 'user' && m.text.trim() !== '' && !(m.toolResults?.length),
    tools: m.toolUses.map(
      t => `tool ${t.tool} ${clip(JSON.stringify(t.input))}${t.text ? `\nresult${t.isError ? ' (error)' : ''}: ${clip(t.text)}` : ''}`,
    ),
  }))
  await post($, '/transcript', { messages: out, isTurnEnd })
}

export const register: Register = on => {
  on('session.start', async ($, e, next) => {
    const started = await next(e)
    await $.command.register({ name: 'he-ui', description: 'Open the Hebrew side window for this session' })
    await $.command.register({ name: 'he-new', description: 'Start a fresh Hebrew side chat (new conversation)' })

    const sessionId = await $.session.id()
    const child = $.process.spawn({
      argv: ['node', `${$.plugin.root}/server/server.mjs`, '--session', sessionId, '--cwd', e.cwd],
    })
    // The loop lives as long as the session (or the module): leaving it kills node.
    void (async () => {
      let buffer = ''
      for await (const piece of child) {
        if (!('stream' in piece) || piece.stream !== 'stdout') continue
        buffer += piece.text
        let nl: number
        while ((nl = buffer.indexOf('\n')) >= 0) {
          const line = buffer.slice(0, nl)
          buffer = buffer.slice(nl + 1)
          let m: { type?: string; url?: string; token?: string; id?: string; prompt?: string; system?: string }
          try { m = JSON.parse(line) } catch { continue }
          if (m.type === 'ready' && m.url && m.token) server = { url: m.url, token: m.token }
          if ((m.type === 'fork' || m.type === 'haiku') && m.id && m.prompt) {
            const r = m.type === 'fork'
              ? await $.model.fork({ prompt: m.prompt })
              : await $.model.complete({ model: 'haiku', prompt: m.prompt, system: m.system })
            await post($, '/model-result', r.isAnswered
              ? { id: m.id, ok: true, text: r.text, usage: r.usage }
              : { id: m.id, ok: false, error: r.reason })
          }
        }
      }
      server = undefined
    })()
    return started
  })

  on('turn.complete', async ($, e, next) => {
    const done = await next(e)
    if (e.agentId === undefined) await pushTranscript($, true).catch(err => $.ui.log(`he-sidecar: transcript push failed: ${err}`, { to: 'debug' }))
    return done
  })

  on('command.run', { command: 'he-ui' }, async $ => {
    if (!server) return shown('he-sidecar: the server is not running (is `node` on PATH?).')
    await pushTranscript($, false)
    const url = `${server.url}/?t=${server.token}`
    const opened = await $.process.run(
      ['open', '-na', 'Google Chrome', '--args', `--app=${url}`, '--window-size=520,1000'],
    ).catch(() => undefined)
    return shown(opened?.exitCode === 0 ? `he-sidecar: opened ${url}` : `he-sidecar: open ${url}`)
  })

  on('command.run', { command: 'he-new' }, async $ => {
    await post($, '/reset', {})
    return shown('he-sidecar: new side chat.')
  })

  on('session.end', async ($, e, next) => {
    await post($, '/shutdown', {}).catch(() => undefined)
    return next(e)
  })
}
