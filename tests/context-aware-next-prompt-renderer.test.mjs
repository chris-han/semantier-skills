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
    set(next) { value = next; for (const fn of listeners) fn() } }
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
