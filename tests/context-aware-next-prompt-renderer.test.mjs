import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import vm from 'node:vm'

const source = readFileSync(process.env.NP_RENDERER_SOURCE ?? new URL('../plugins/context_aware_next_prompt/desktop/plugin.js', import.meta.url), 'utf8')
  .replace("import { host } from '@hermes/plugin-sdk'", '')
  .replace('export default {', ';({')
  .replace(/}\s*$/, '})')

function signal(value) {
  const listeners = new Set()
  return { get: () => value, listen: fn => { listeners.add(fn); return () => listeners.delete(fn) },
    set(next) { const previous = value; value = next; for (const fn of listeners) fn(next, previous) } }
}
const settle = () => new Promise(resolve => setImmediate(resolve))
test('initial empty-to-model hydration never cancels a valid scoped read; an actual switch invalidates', async () => {
  const state = { focusedStoredSessionId: signal('public'), focusedSessionId: signal('runtime'),
    focusedSessionOwner: signal({connectionId:'local',profile:'default'}), busy: signal(false), model: signal('') }
  let contribution = null
  let request
  let dispose
  const rest = () => new Promise(resolve => { request = resolve })
  const plugin = vm.runInNewContext(source, {host:{state},Date,JSON})
  plugin.register({i18n:{register(){},t:key=>key}, register(v){ contribution=v; return () => { contribution=null } },
    rest, setTimeout(){ return () => {} }, onDispose(fn){dispose=fn}})
  assert.equal(typeof request, 'function')
  state.model.set('qwen3.8-max')
  request({suggestion:{id:'turn:one',text:'What next?'}})
  await settle()
  assert.equal(contribution?.data.resolve({sessionId:'runtime',connectionId:'local',profile:'default'})?.text,'What next?')
  state.model.set('qwen3.8-max')
  assert.ok(contribution, 'same model publication must be idempotent')
  state.model.set('other-model')
  assert.equal(contribution,null)
  dispose()
})

test('same logical owner refresh preserves pending and displayed hints; real changes still retire them', async () => {
  const state = { focusedStoredSessionId: signal('public'), focusedSessionId: signal('runtime'),
    focusedSessionOwner: signal({connectionId:'fixture-a',profile:'default'}), busy: signal(false), model: signal('') }
  let contribution = null
  let dispose
  const requests = []
  const rest = (_path, opts) => new Promise((resolve,reject) => requests.push({resolve,reject,owner:opts.owner}))
  const plugin = vm.runInNewContext(source, {host:{state},Date,JSON})
  plugin.register({i18n:{register(){},t:key=>key}, register(v){ contribution=v; return () => { contribution=null } },
    rest, setTimeout(){ return () => {} }, onDispose(fn){dispose=fn}})
  const suggestion = {suggestion:{id:'turn:one',text:'What next?'}}
  const context = {sessionId:'runtime',connectionId:'fixture-a',profile:'default'}
  try {
    assert.equal(requests.length,1)
    state.focusedSessionOwner.set({connectionId:'fixture-a',profile:'default'})
    requests[0].resolve(suggestion)
    await settle()
    assert.equal(requests.length,1,'equal owner refresh must not restart a pending read')
    assert.equal(contribution?.data.resolve(context)?.text,'What next?')
    const displayed = contribution
    state.focusedSessionOwner.set({connectionId:'fixture-a',profile:'default'})
    assert.equal(requests.length,1,'equal owner refresh must not re-read a displayed hint')
    assert.equal(contribution,displayed)
    state.focusedSessionOwner.set({connectionId:'fixture-b',profile:'default'})
    assert.equal(contribution,null)
    assert.equal(requests.length,2)
    assert.equal(requests[1].owner.connectionId,'fixture-b')
    state.focusedSessionOwner.set({connectionId:'fixture-c',profile:'default'})
    assert.equal(requests.length,3)
    requests[1].resolve(suggestion)
    await settle()
    assert.equal(contribution,null,'retired owner response must not register')
    requests[2].reject(new Error('synthetic authorization refusal'))
    await settle()
    assert.equal(contribution,null)
    state.focusedSessionOwner.set(null)
    assert.equal(requests.length,3)
    assert.equal(contribution,null)
    state.focusedSessionOwner.set({connectionId:'fixture-c',profile:'other'})
    assert.equal(requests.length,4)
    state.busy.set(true)
    requests[3].resolve(suggestion)
    await settle()
    assert.equal(contribution,null,'busy transition must retire an in-flight read')
  } finally { dispose() }
})
