#!/usr/bin/env node
// Stand-in for the agy CLI in tests: `models`, and `-p` answering in stream-json.
const argv = process.argv.slice(2)
if (argv[0] === 'models') {
  console.log('Fetching available models...')
  console.log('gemini-test-low\tGemini Test (Low)')
  process.exit(0)
}
import { writeFileSync } from 'node:fs'
if (process.env.HE_SIDECAR_TMP) writeFileSync(`${process.env.HE_SIDECAR_TMP}/last-prompt.txt`, argv[argv.indexOf('-p') + 1] ?? '')
const out = o => process.stdout.write(JSON.stringify(o) + '\n')
out({ event: 'init', conversation_id: 'conv-1' })
out({ event: 'step_update', step_update: { step_type: 'agent_response', state: 'ACTIVE', text_delta: 'שלום ' } })
out({ event: 'step_update', step_update: { step_type: 'agent_response', state: 'DONE', text_delta: '`code`' } })
out({ event: 'result', result: { conversation_id: 'conv-1', response: 'שלום `code`', usage: { input_tokens: 10, output_tokens: 2, thinking_tokens: 0, cache_read_tokens: 0 } } })
