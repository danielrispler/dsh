// he-sidecar server: one per Claude Code session, started by hooks/register.ts.
// Serves the UI on 127.0.0.1, streams answers over SSE, runs agy itself and asks
// the mod (over stdout) for Claude calls. Exits with its session.

import { spawn, execFile } from 'node:child_process'
import { randomBytes, randomUUID } from 'node:crypto'
import { mkdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { createServer } from 'node:http'
import { tmpdir } from 'node:os'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'

const arg = name => {
  const i = process.argv.indexOf(`--${name}`)
  return i > 0 ? process.argv[i + 1] : undefined
}
const SESSION = arg('session') ?? 'dev'
const PROJECT = (arg('cwd') ?? process.cwd()).split('/').filter(Boolean).at(-1) ?? ''
const AGY = process.env.HE_SIDECAR_AGY ?? 'agy'
const DIR = join(process.env.HE_SIDECAR_TMP ?? tmpdir(), `he-sidecar-${SESSION.replace(/[^\w-]/g, '')}`)
const UI = readFileSync(join(dirname(fileURLToPath(import.meta.url)), 'ui.html'), 'utf8')
const TOKEN = randomBytes(16).toString('hex')
const INLINE_CAP = 60_000
const HISTORY_FOR_STATELESS = 6

const AUTO_DEFAULT = 'agy:gemini-4-hydrogen-low'
const QA_DEFAULT = 'agy:gemini-4-neon-medium'

const TUTOR = [
  'You are a tutor explaining a Claude Code working session to its developer, a native Hebrew speaker.',
  'Answer in Hebrew. Keep code, identifiers, file paths, commands and technical terms in English, inside backticks.',
  'Be clear and concise. Never edit, create or delete files.',
].join(' ')
const MIRROR = [
  'Explain in Hebrew, in 2-6 short bullet points, what the coding agent did in the turn below and why.',
  'Keep code, identifiers, file paths, commands and technical terms in English, inside backticks.',
  'Output only the bullets. Never edit, create or delete files.',
].join(' ')

mkdirSync(DIR, { recursive: true })

// ---- state ---------------------------------------------------------------
let messages = [] // transcript from the mod: { role, text, isPrompt, tools[] }
let chat = [] // what the UI shows: { id, kind: 'user'|'answer'|'mirror', text, meta, done }
let agyConversation // { id, model } of the Q&A side chat
let settings = { autoTranslate: false, autoEngine: AUTO_DEFAULT }
let models = [] // [{ id, label, group }]
const clients = new Set()
const children = new Set()
const pendingModel = new Map() // id -> resolve, for Claude calls run by the mod
let mirrorBusy = false
let mirrorQueued = false

// ---- transcript views ------------------------------------------------------
const render = list =>
  list.map(m => [m.text.trim() ? `## ${m.role}\n${m.text}` : '', ...m.tools].filter(Boolean).join('\n\n')).join('\n\n')

const firstPrompt = () => messages.find(m => m.isPrompt)?.text ?? ''
const lastTurn = () => {
  let i = messages.length - 1
  while (i >= 0 && !messages[i].isPrompt) i--
  return render(messages.slice(Math.max(i, 0)))
}
const lastTurnContext = () =>
  `The session's first request (its goal):\n${firstPrompt()}\n\nThe latest turn:\n${lastTurn()}`

// Large context goes to a file in the session folder, which agy runs in.
const contextBlock = (name, text) => {
  if (text.length <= INLINE_CAP) return text
  writeFileSync(join(DIR, name), text)
  return `(The context is long: read ./${name} first.)`
}

// ---- SSE -------------------------------------------------------------------
const send = (event, data) => {
  const frame = `event: ${event}\ndata: ${JSON.stringify(data)}\n\n`
  for (const res of clients) res.write(frame)
}
const upsert = msg => {
  const i = chat.findIndex(m => m.id === msg.id)
  if (i >= 0) chat[i] = msg
  else chat.push(msg)
  send('msg', msg)
}

// ---- engines -------------------------------------------------------------
const loadModels = () =>
  new Promise(resolve => {
    execFile(AGY, ['models'], { timeout: 30_000 }, (err, stdout) => {
      const agy = err
        ? []
        : stdout
            .split('\n')
            .map(l => l.split('\t'))
            .filter(p => p.length === 2 && p[0].trim())
            .map(([id, label]) => ({ id: `agy:${id.trim()}`, label: label.trim(), group: 'agy (no Claude quota)' }))
      models = [
        ...agy,
        { id: 'claude:haiku', label: 'Claude Haiku', group: 'Claude (uses Claude quota)' },
        { id: 'claude:fork', label: 'Claude Fork (exact session)', group: 'Claude (uses Claude quota)' },
      ]
      send('models', models)
      resolve()
    })
  })

// Streams an agy answer into chat message `msg`. Resolves the conversation id.
const runAgy = (model, prompt, msg, conversation) =>
  new Promise(resolve => {
    const argv = ['-p', prompt, '--model', model, '--output-format', 'stream-json']
    if (conversation) argv.push('--conversation', conversation)
    const started = Date.now()
    const child = spawn(AGY, argv, { cwd: DIR, stdio: ['ignore', 'pipe', 'pipe'] })
    children.add(child)
    let buffer = ''
    let stderr = ''
    let convId = conversation
    let usage
    let finalText
    child.stdout.on('data', chunk => {
      buffer += chunk
      let nl
      while ((nl = buffer.indexOf('\n')) >= 0) {
        const line = buffer.slice(0, nl)
        buffer = buffer.slice(nl + 1)
        let e
        try { e = JSON.parse(line) } catch { continue }
        if (e.event === 'init') convId = e.conversation_id ?? convId
        const step = e.step_update
        if (step?.step_type === 'agent_response' && step.text_delta) {
          msg.text += step.text_delta
          upsert({ ...msg })
        }
        if (e.event === 'result') {
          usage = e.result?.usage
          finalText = e.result?.response
          convId = e.result?.conversation_id ?? convId
        }
      }
    })
    child.stderr.on('data', c => { stderr += c })
    child.on('close', code => {
      children.delete(child)
      if (finalText && !msg.text.trim()) msg.text = finalText
      if (!msg.text.trim()) msg.text = `שגיאה: agy יצא עם קוד ${code}. ${stderr.slice(0, 500)}`
      msg.done = true
      msg.meta = {
        model: model,
        seconds: (Date.now() - started) / 1000,
        tokens: usage ? { in: usage.input_tokens, out: usage.output_tokens, thinking: usage.thinking_tokens, cached: usage.cache_read_tokens } : undefined,
        claudeTokens: 0,
      }
      upsert({ ...msg })
      resolve(convId)
    })
  })

// Asks the mod to run a Claude call; it answers on POST /model-result.
const runClaude = (kind, prompt, system, msg) =>
  new Promise(resolve => {
    const id = randomUUID()
    const started = Date.now()
    pendingModel.set(id, r => {
      msg.text = r.ok ? r.text : `שגיאה: ${r.error}`
      msg.done = true
      const u = r.usage
      msg.meta = {
        model: kind === 'fork' ? 'Claude Fork' : 'Claude Haiku',
        seconds: (Date.now() - started) / 1000,
        tokens: u ? { in: u.input_tokens, out: u.output_tokens, cached: u.cache_read_input_tokens, written: u.cache_creation_input_tokens } : undefined,
        claudeTokens: u ? u.input_tokens + u.output_tokens + u.cache_read_input_tokens + u.cache_creation_input_tokens : undefined,
      }
      upsert({ ...msg })
      resolve()
    })
    process.stdout.write(`${JSON.stringify({ type: kind, id, prompt, system })}\n`)
  })

const sideHistory = () =>
  chat
    .filter(m => (m.kind === 'user' || m.kind === 'answer') && m.done !== false)
    .slice(-HISTORY_FOR_STATELESS)
    .map(m => `${m.kind === 'user' ? 'Developer' : 'Tutor'}: ${m.text}`)
    .join('\n\n')

// ---- actions -------------------------------------------------------------
const ask = async ({ question, scope, model }) => {
  const user = { id: randomUUID(), kind: 'user', text: question, done: true }
  upsert(user)
  const msg = { id: randomUUID(), kind: 'answer', text: '', done: false }
  upsert(msg)
  const engine = model || QA_DEFAULT

  if (engine === 'claude:fork') {
    // The fork already holds the whole session; only the side chat is added.
    const history = sideHistory()
    return runClaude('fork', `${TUTOR} You have no tools; answer straight away.\n${history ? `\nEarlier side chat:\n${history}\n` : ''}\nQuestion: ${question}`, undefined, msg)
  }

  const context = scope === 'full'
    ? contextBlock('transcript.md', `The full transcript of the session:\n${render(messages)}`)
    : contextBlock('last-turn.md', lastTurnContext())

  if (engine === 'claude:haiku') {
    const history = sideHistory()
    return runClaude('haiku', `${context}\n${history ? `\nEarlier side chat:\n${history}\n` : ''}\nQuestion: ${question}`, TUTOR, msg)
  }

  const agyModel = engine.replace(/^agy:/, '')
  if (agyConversation?.model !== agyModel) agyConversation = undefined
  const prompt = `${TUTOR}\n\nContext, freshly updated (${scope === 'full' ? 'full session' : 'latest turn'}):\n${context}\n\nQuestion: ${question}`
  const convId = await runAgy(agyModel, prompt, msg, agyConversation?.id)
  if (convId) agyConversation = { id: convId, model: agyModel }
}

const mirror = async () => {
  if (!settings.autoTranslate || clients.size === 0 || !messages.length) return
  if (mirrorBusy) { mirrorQueued = true; return }
  mirrorBusy = true
  try {
    const msg = { id: randomUUID(), kind: 'mirror', text: '', done: false }
    upsert(msg)
    const turn = contextBlock('mirror-turn.md', lastTurn())
    const engine = settings.autoEngine || AUTO_DEFAULT
    if (engine.startsWith('claude:')) await runClaude('haiku', turn, MIRROR, msg)
    else await runAgy(engine.replace(/^agy:/, ''), `${MIRROR}\n\nThe turn:\n${turn}`, msg)
  } finally {
    mirrorBusy = false
    if (mirrorQueued) { mirrorQueued = false; void mirror() }
  }
}

// ---- HTTP ----------------------------------------------------------------
const readJson = req =>
  new Promise(resolve => {
    let body = ''
    req.on('data', c => { body += c })
    req.on('end', () => { try { resolve(JSON.parse(body || '{}')) } catch { resolve({}) } })
  })

const server = createServer(async (req, res) => {
  const url = new URL(req.url, 'http://127.0.0.1')
  const token = req.headers['x-he-token'] ?? url.searchParams.get('t')
  if (token !== TOKEN) { res.writeHead(403).end('forbidden'); return }

  if (req.method === 'GET' && url.pathname === '/') {
    res.writeHead(200, { 'content-type': 'text/html; charset=utf-8', 'cache-control': 'no-store' })
    res.end(UI.replace('__TITLE__', `${PROJECT} · ${SESSION.slice(0, 8)}`))
    return
  }
  if (req.method === 'GET' && url.pathname === '/events') {
    res.writeHead(200, { 'content-type': 'text/event-stream', 'cache-control': 'no-store', connection: 'keep-alive' })
    clients.add(res)
    res.write(`event: snapshot\ndata: ${JSON.stringify({ chat, models, settings, defaults: { qa: QA_DEFAULT, auto: AUTO_DEFAULT } })}\n\n`)
    req.on('close', () => clients.delete(res))
    return
  }
  if (req.method !== 'POST') { res.writeHead(404).end(); return }

  const body = await readJson(req)
  switch (url.pathname) {
    case '/transcript':
      messages = Array.isArray(body.messages) ? body.messages : messages
      if (body.isTurnEnd) void mirror()
      break
    case '/ask':
      if (typeof body.question === 'string' && body.question.trim()) void ask(body)
      break
    case '/settings':
      settings = { ...settings, ...body }
      break
    case '/reset':
      chat = []
      agyConversation = undefined
      send('snapshot', { chat, models, settings, defaults: { qa: QA_DEFAULT, auto: AUTO_DEFAULT } })
      break
    case '/model-result':
      pendingModel.get(body.id)?.(body)
      pendingModel.delete(body.id)
      break
    case '/shutdown':
      res.writeHead(204).end()
      shutdown()
      return
    default:
      res.writeHead(404).end()
      return
  }
  res.writeHead(204).end()
})

// ---- lifetime ------------------------------------------------------------
let isShuttingDown = false
function shutdown() {
  if (isShuttingDown) return
  isShuttingDown = true
  for (const c of children) c.kill('SIGTERM')
  for (const res of clients) res.end()
  try { rmSync(DIR, { recursive: true, force: true }) } catch {}
  server.close()
  process.exit(0)
}
for (const sig of ['SIGTERM', 'SIGINT', 'SIGHUP']) process.on(sig, shutdown)
// The mod reads our stdout; when it is gone, so are we.
process.stdout.on('error', shutdown)
// Orphaned: the parent (Claude Code) died and we were re-parented.
const PARENT = process.ppid
setInterval(() => { if (process.ppid !== PARENT) shutdown() }, 2000).unref()

server.listen(0, '127.0.0.1', () => {
  const { port } = server.address()
  process.stdout.write(`${JSON.stringify({ type: 'ready', url: `http://127.0.0.1:${port}`, token: TOKEN })}\n`)
  void loadModels()
})
