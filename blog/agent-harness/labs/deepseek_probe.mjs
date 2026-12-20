// Reproduce two pinned DeepSeek Harness compaction functions, with a small session fixture.
// Node.js 26.5.0, no npm dependencies. Only the local pinned Git objects are read.
import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { readFileSync } from 'node:fs'
import { stripTypeScriptTypes } from 'node:module'

const checkout = process.argv[2]
if (!checkout) throw Error('Usage: node labs/deepseek_probe.mjs /path/to/deepseek-harness')
const [repo, rev] = JSON.parse(readFileSync(new URL('../evidence/revisions.json', import.meta.url), 'utf8')).D
assert.equal(repo, 'deepseek-ai/deepseek-harness')
assert.equal(rev, '4b399c39a6d1479cd84ca591b4d7c88e24d38a96')
function read(path) {
  return execFileSync('git', ['--no-lazy-fetch', '-C', checkout, 'show',
    rev + ':packages/compaction/' + path], { encoding: 'utf8' })
}

// Keep the complete balance module and the exact systemHead / selectCompactableRange sources.
// Other exports of region.ts concern unrelated model calls and session changes.
const balance = read('compaction/src/tool-pairing.ts')
const region = read('compaction-basic/src/region.ts').split('\n').slice(99, 156).join('\n')
assert.ok(region.startsWith('function systemHead(') && region.endsWith('\n}'))
const source = stripTypeScriptTypes(balance + '\n' + region, { mode: 'strip' })
const { selectCompactableRange, toolPairingBalancedBefore } =
  await import('data:text/javascript;base64,' + Buffer.from(source).toString('base64'))

// Only the fields consumed by those functions are provided. Weights are invented inputs.
const events = [
  { seq: 1, type: 'system/message' },
  { seq: 2, type: 'user/message' },
  { seq: 3, type: 'assistant/message', data: {message: {content:
    [{ type: 'tool-call', id: 'a' }, { type: 'tool-call', id: 'b' }]}} },
  { seq: 4, type: 'tool/result', data: {message: {toolCallId: 'a'}} },
  { seq: 5, type: 'tool/result', data: {message: {toolCallId: 'b'}} },
  { seq: 6, type: 'assistant/message', data: {message: {content: [{type: 'text', text: 'done'}]}} },
]
const weights = [2, 5, 7, 9, 13, 3]
const seqs = events.map(e => e.seq)
const nodes = seqs.map((seq, i) => ({seq, tokens: weights[i]}))
const session = {surface: {nodes: seqs, replaceGeneration: 0}, eventAt: seq => events[seq - 1]}
const balancedBefore = seqs.map(seq => toolPairingBalancedBefore(session, seq))
assert.deepEqual(balancedBefore, [true, true, true, false, false, true])

const cases = [0, 3, 4, 16, 17, 32, 33].map(retain => {
  const range = selectCompactableRange(session, {nodes}, retain)
  const expected = retain <= 3 ? {start: 2, end: 5} : retain <= 32 ? {start: 2, end: 2} : null
  assert.deepEqual(range, expected)
  // Sum the uncompressed non-system tail independently to explain the output.
  const tailWeight = nodes.filter(n => n.seq > (range?.end ?? 1)).reduce((a,n) => a + n.tokens, 0)
  return {retain, range, tailWeight}
})

const stale = nodes.map(n => n.seq === 4 ? {...n, seq: 44} : n)
assert.throws(() => selectCompactableRange(session, {nodes: stale}, 4), /does not match/)
console.log(JSON.stringify({nodes, balancedBefore, cases, staleMeasurementRejected: true}, null, 2))
