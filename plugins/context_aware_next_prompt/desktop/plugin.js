/**
 * Semantier adaptation of Next Prompt v0.3.0 (MIT; see LICENSE).
 * One native SDK data contribution, no duplicate composer or send command.
 */
import { host } from '@hermes/plugin-sdk'

const ID = 'context_aware_next_prompt'
export default {
  // Native unified-package root caps the desktop half to off until explicit opt-in.
  // Signed Workspace publication already requires this profile's explicit agent opt-in.
  id: ID, name: 'Context-aware Next Prompt', defaultEnabled: true,
  register(ctx) {
    ctx.i18n.register({
      en: {accept:'Tab to accept',dismiss:'Dismiss suggestion'},
      zh: {accept:'按 Tab 接受',dismiss:'关闭建议'}
    })
    let stopped = false
    let epoch = 0
    let cancelTimer = () => {}
    let unregister = () => {}
    let live = null
    let until = 0
    const owner = () => {
      const stored = host.state.focusedStoredSessionId.get()
      const sessionId = host.state.focusedSessionId.get()
      const source = host.state.focusedSessionOwner.get()
      return stored && sessionId && source ? {
        stored, sessionId, connectionId:source.connectionId, profile:source.profile
      } : null
    }
    const key = value => value ? JSON.stringify(value) : ''
    const clear = () => {
      live = null
      unregister()
      unregister = () => {}
    }
    const display = (value, bound) => {
      if (!value || !bound || typeof value.text !== 'string' || !value.id) {clear(); return}
      if (live?.id === value.id && live?.bound === key(bound)) return
      clear()
      const item = {id:value.id, text:value.text, bound:key(bound)}
      live = item
      unregister = ctx.register({
        id:'next-prompt-hint', area:'composer.hint', order:100,
        data:{resolve(scope) {
          if (live !== item || host.state.busy.get() || key(owner()) !== item.bound ||
              ![bound.sessionId,bound.stored].includes(scope.sessionId) ||
              (scope.connectionId ?? "local") !== bound.connectionId || scope.profile !== bound.profile) return null
          const basis = value.basis?.kind === 'graph' && Array.isArray(value.basis.evidence) ?
            {label:'Evidence', title:'Related project evidence', text:value.basis.evidence.map(p => p.artifact_ref).join('\n'), source:value.basis.graph?.artifact_ref || ''} :
            undefined
          return {id:item.id,text:item.text,acceptLabel:ctx.i18n.t('accept'),dismissLabel:ctx.i18n.t('dismiss'),
            ...(basis ? {basis} : {}),
            consume() {
              if (live !== item || key(owner()) !== item.bound) return
              clear(); ++epoch; cancelTimer()
              void ctx.rest('/v1',{method:'POST',owner:{connectionId:bound.connectionId,profile:bound.profile},body:{operation:'dismiss',session_id:bound.stored,generation:item.id}}).catch(()=>{})
            }
          }
        }}
      })
    }
    async function read(generation) {
      if (stopped || generation !== epoch || host.state.busy.get()) return
      const bound = owner()
      if (!bound) return
      try {
        const response = await ctx.rest('/v1',{method:'POST',owner:{connectionId:bound.connectionId,profile:bound.profile},body:{operation:'read',session_id:bound.stored}})
        if (stopped || generation !== epoch || key(owner()) !== key(bound) || host.state.busy.get()) return
        display(response?.suggestion,bound)
        if (response?.suggestion) return
      } catch { clear() }
      if (Date.now() < until && !stopped && generation === epoch) {
        cancelTimer = ctx.setTimeout(()=>void read(generation),1500)
      }
    }
    function changed() {
      const generation = ++epoch
      cancelTimer(); clear()
      if (stopped || host.state.busy.get()) return
      until = Date.now()+35000
      void read(generation)
    }
    // The shared model atom first hydrates from an empty slug on a cold
    // browser. That is not a model switch and must not cancel an in-flight
    // owner-bound read. Once a concrete model is observed, any transition
    // away invalidates the old hint, including an intermediate empty slug.
    let lastModel = host.state.model.get()
    const modelChanged = () => {
      const next = host.state.model.get()
      if (!lastModel) { lastModel = next; return }
      if (next === lastModel) return
      if (next) lastModel = next
      ++epoch; cancelTimer(); clear()
    }
    const unbind = [
      host.state.focusedStoredSessionId.listen(changed),
      host.state.focusedSessionId.listen(changed),
      host.state.focusedSessionOwner.listen((next, previous) => {
        if (next && previous && next.connectionId === previous.connectionId && next.profile === previous.profile) return
        changed()
      }),
      host.state.busy.listen(changed),
      host.state.model.listen(modelChanged)
    ]
    ctx.onDispose(()=>{ stopped=true; ++epoch; cancelTimer(); clear(); for (const off of unbind) off() })
    changed()
  }
}
