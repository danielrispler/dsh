import assert from 'node:assert/strict'
import { spawn } from 'node:child_process'
import { existsSync, mkdtempSync, readFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import test from 'node:test'

const here = new URL('.', import.meta.url).pathname
const SERVER = join(here, '..', 'server', 'server.mjs')

function start(tmp = mkdtempSync(join(tmpdir(), 'he-test-'))) {
  const parent = spawn(process.execPath, [join(here, 'parent.mjs'), SERVER, '--session', 'test-session'], {
    env: { ...process.env, HE_SIDECAR_AGY: join(here, 'fake-agy.mjs'), HE_SIDECAR_TMP: tmp, HE_SIDECAR_PREFS: join(tmp, 'prefs.json') },
    stdio: ['ignore', 'pipe', 'inherit'],
  })
  return new Promise(resolve => {
    const got = { parent, tmp, dir: join(tmp, 'he-sidecar-test-session') }
    let buf = ''
    parent.stdout.on('data', d => {
      buf += d
      for (const line of buf.split('\n').slice(0, -1)) {
        const m = JSON.parse(line)
        if (m.type === 'pid') got.pid = m.pid
        if (m.type === 'ready') Object.assign(got, m)
      }
      buf = buf.slice(buf.lastIndexOf('\n') + 1)
      if (got.pid && got.url) resolve(got)
    })
  })
}
const isAlive = pid => { try { process.kill(pid, 0); return true } catch { return false } }
const waitFor = async (check, ms = 6000) => {
  const end = Date.now() + ms
  while (Date.now() < end) { if (await check()) return true; await new Promise(r => setTimeout(r, 100)) }
  return false
}

test('refuses requests without the token', async () => {
  const s = await start()
  try {
    assert.equal((await fetch(`${s.url}/`)).status, 403)
    assert.equal((await fetch(`${s.url}/?t=${s.token}`)).status, 200)
  } finally { s.parent.kill('SIGKILL') }
})

test('streams an agy answer over SSE with a zero-Claude-token footer', async () => {
  const s = await start()
  try {
    const post = (p, b) => fetch(`${s.url}${p}`, { method: 'POST', headers: { 'x-he-token': s.token }, body: JSON.stringify(b) })
    await post('/transcript', { messages: [{ role: 'user', text: 'fix the bug', isPrompt: true, tools: [] }, { role: 'assistant', text: 'done', isPrompt: false, tools: [] }] })
    const res = await fetch(`${s.url}/events?t=${s.token}`)
    const reader = res.body.getReader()
    await post('/ask', { question: 'מה קרה?', scope: 'last', model: 'agy:gemini-test-low' })
    let text = ''
    const found = await waitFor(async () => {
      const { value } = await reader.read()
      text += new TextDecoder().decode(value)
      return /"done":true[^\n]*"claudeTokens":0/.test(text)
    })
    assert.ok(found, 'a finished answer arrives')
    assert.match(text, /שלום `code`/)
    await reader.cancel()
  } finally { s.parent.kill('SIGKILL') }
})

test('auto-translate translates the reply text, not the tool calls, while a window is open', async () => {
  const s = await start()
  try {
    const post = (p, b) => fetch(`${s.url}${p}`, { method: 'POST', headers: { 'x-he-token': s.token }, body: JSON.stringify(b) })
    const res = await fetch(`${s.url}/events?t=${s.token}`)
    const reader = res.body.getReader()
    await post('/settings', { autoTranslate: true, autoEngine: 'agy:gemini-test-low' })
    await post('/transcript', {
      isTurnEnd: true,
      messages: [
        { role: 'user', text: 'fix the bug', isPrompt: true, tools: [] },
        { role: 'assistant', text: '', isPrompt: false, tools: ['tool Bash {"command":"git status"}'] },
        { role: 'assistant', text: 'The bug is fixed in `server.mjs`.', isPrompt: false, tools: [] },
      ],
    })
    let text = ''
    assert.ok(await waitFor(async () => {
      const { value } = await reader.read()
      text += new TextDecoder().decode(value)
      return /"kind":"mirror"[^\n]*"done":true/.test(text)
    }), 'a finished translation arrives')
    const prompt = readFileSync(join(s.tmp, 'last-prompt.txt'), 'utf8')
    assert.match(prompt, /The bug is fixed in `server\.mjs`\./)
    assert.doesNotMatch(prompt, /git status/)
    assert.doesNotMatch(prompt, /fix the bug/)
    await reader.cancel()
  } finally { s.parent.kill('SIGKILL') }
})

test('UI choices survive a new server (the next session)', async () => {
  const first = await start()
  await fetch(`${first.url}/settings`, { method: 'POST', headers: { 'x-he-token': first.token }, body: JSON.stringify({ autoTranslate: true, qaModel: 'agy:gemini-test-low', scope: 'full' }) })
  first.parent.kill('SIGKILL')
  const second = await start(first.tmp)
  try {
    const res = await fetch(`${second.url}/events?t=${second.token}`)
    const reader = res.body.getReader()
    const { value } = await reader.read()
    const snapshot = JSON.parse(new TextDecoder().decode(value).split('data: ')[1])
    assert.equal(snapshot.settings.autoTranslate, true)
    assert.equal(snapshot.settings.qaModel, 'agy:gemini-test-low')
    assert.equal(snapshot.settings.scope, 'full')
    await reader.cancel()
  } finally { second.parent.kill('SIGKILL') }
})

test('exits and removes its folder when the parent dies', async () => {
  const s = await start()
  assert.ok(isAlive(s.pid))
  assert.ok(existsSync(s.dir))
  s.parent.kill('SIGKILL')
  assert.ok(await waitFor(() => !isAlive(s.pid)), 'server exited after its parent died')
  assert.ok(!existsSync(s.dir), 'session folder removed')
})

test('exits on POST /shutdown', async () => {
  const s = await start()
  try {
    await fetch(`${s.url}/shutdown`, { method: 'POST', headers: { 'x-he-token': s.token } })
    assert.ok(await waitFor(() => !isAlive(s.pid)), 'server exited')
  } finally { s.parent.kill('SIGKILL') }
})
