import { expect, it, vi } from 'vitest'
import { loadSignedGeo } from './signed-geo'
import { sha256Hex } from '@/lib/sha256'

const signed = JSON.stringify(['actor', 'workspace', 'org'])
const scope = {
  actor_id: 'actor',
  workspace_id: 'workspace',
  organization_id: 'org',
}
const project = { logical_project_id: 'p_aabbccdd', binding_revision: 2 }
const binding = {
  logical_project_id: project.logical_project_id,
  session_ref: 'session_A',
  revision: 1,
  project_binding_revision: 2,
}
const version = 'a'.repeat(64)
const cases = [{ binding, version, label: 'Task' }]
const signal = new AbortController().signal
async function opened() {
  let live = true
  const answer = 'Independent sample'
  const receipt = {
    platform: 'doubao',
    query: 'question',
    answer,
    answer_sha256: await sha256Hex(new TextEncoder().encode(answer)),
    observation_sha256: 'b'.repeat(64),
    collector_sha256: 'c'.repeat(64),
    inspection_sha256: 'd'.repeat(64),
    status: 'complete',
    observed_at: '2026-12-23T00:00:00Z',
    tool_call_id: 'a',
    inspection_call_id: 'b',
    citation_status: 'not_exposed',
    citations: [],
  }
  const packet = { scope, binding, version, observations: [receipt] }
  const get = vi.fn(async (path: string, init: RequestInit) => {
    expect(init.method).toBe('GET')
    return Response.json(path.includes('/cases?') ? { scope, cases } : packet)
  })
  const port = await loadSignedGeo(
    { key: 'key', project, isCurrent: () => live },
    signed,
    signal,
    false,
    get,
  )
  return {
    port,
    packet,
    receipt,
    get,
    expire: () => {
      live = false
    },
  }
}
it('refuses unverified attribution and requires project, task, version, witness and exact bytes', async () => {
  const { port, get } = await opened()
  const data = await port.read('session_A', signal)
  expect(data.caseStatus).toEqual({ actual: { state: 'UNKNOWN', reason: 'SEMANTIC_PROJECT_BINDING_REQUIRED' }, planned: null, readiness: null })
  expect(get).toHaveBeenCalledTimes(2)
  expect(data.observations[0]).toMatchObject({
    mentioned: null,
    accurate: null,
    recommended: null,
    citationKnown: false,
    cohort: 'unknown',
  })
  expect(get.mock.calls[1][0]).toBe(
    '/api/semantier-proxy/api/plugins/geo_journey/v1/geo.read/observations?project=p_aabbccdd&revision=2&session=session_A&task_revision=1',
  )
  for (const change of [
    { binding: { ...binding, revision: 2 } },
    { binding: { ...binding, logical_project_id: 'p_ffffffff' } },
    { scope: { ...scope, actor_id: 'other' } },
    { version: 'e'.repeat(64) },
  ]) {
    const { packet, port } = await opened()
    Object.assign(packet, change)
    await expect(port.read('session_A', signal)).rejects.toThrow()
  }
  for (const change of [{ answer: 'changed' }, { inspection_call_id: 'a' }]) {
    const { receipt, port } = await opened()
    Object.assign(receipt, change)
    await expect(port.read('session_A', signal)).rejects.toThrow()
  }
  const pending = await opened()
  const read = pending.port.read('session_A', signal)
  pending.expire()
  await expect(read).rejects.toThrow()
})

it('saves one internal choice with CSRF, then reopens immutable files without submitting on read', async () => {
  const { packet } = await opened()
  const saved = {
    selected: packet.observations[0].observation_sha256,
    version,
    decision: 'draft',
    channel: 'website',
    documents: [
      { kind: 'report', sha256: '1'.repeat(64) },
      { kind: 'draft', sha256: '2'.repeat(64) },
    ],
  }
  const request = vi.fn(async (path: string, init: RequestInit) => {
    if (init.method === 'POST') {
      expect(init.headers).toMatchObject({ 'x-semantier-csrf': '1' })
      expect(JSON.parse(String(init.body))).toEqual({
        decision: 'draft',
        version,
        selected: saved.selected,
        channel: 'website',
        note: 'Operator copy',
      })
      return Response.json(saved)
    }
    return Response.json(
      path.includes('/cases?')
        ? { scope, cases }
        : { ...packet, reviews: [saved] },
    )
  })
  const port = await loadSignedGeo(
    { key: 'key', project, isCurrent: () => true },
    signed,
    signal,
    false,
    request,
  )
  const data = await port.review!(
    'session_A',
    {
      decision: 'draft',
      selected: saved.selected,
      channel: 'website',
      note: 'Operator copy',
    },
    signal,
  )
  expect(data.savedChoice).toBe('draft')
  expect(data.files.map((f) => f.kind)).toEqual(['draft', 'report'])
  expect(data.files[0].presentation?.source.sourceHash).toBe(
    'sha256:' + saved.documents[1].sha256,
  )
  expect(request.mock.calls.map(([, init]) => init.method)).toEqual([
    'GET',
    'POST',
    'GET',
  ])
})
it('does not retry an ambiguous save', async () => {
  let calls = 0
  const port = await loadSignedGeo(
    { key: 'key', project, isCurrent: () => true },
    signed,
    signal,
    false,
    async (_, init) => {
      if (init.method === 'POST') {
        calls++
        throw new TypeError('unknown')
      }
      return Response.json({ scope, cases })
    },
  )
  await expect(
    port.review!(
      'session_A',
      {
        decision: 'observe',
        selected: 'a'.repeat(64),
        channel: null,
        note: '',
      },
      signal,
    ),
  ).rejects.toThrow()
  expect(calls).toBe(1)
})

it('rejects a foreign catalog even when the owner has no cases', async () => {
  await expect(
    loadSignedGeo(
      { key: 'scope', project, isCurrent: () => true },
      signed,
      signal,
      false,
      async () =>
        Response.json({ scope: { ...scope, actor_id: 'other' }, cases: [] }),
    ),
  ).rejects.toThrow('GEO_SCOPE_CHANGED')
})

it('requires a matching question pin and preserves Unicode and ambiguous occurrences', async () => {
  const { port, receipt } = await opened()
  const question = {
    platform: receipt.platform,
    cohort: 'brand',
    query: receipt.query,
    alias: '🙂X',
    positioning: 'Reference',
    sha256: version,
  }
  const observation = async (answer: string) => {
    Object.assign(receipt, {
      question,
      answer,
      answer_sha256: await sha256Hex(new TextEncoder().encode(answer)),
    })
    return (await port.read('session_A', signal)).observations[0]
  }
  expect(await observation('🌍🙂X')).toMatchObject({
    occurrence: { unit: 'unicode-codepoint', start: 1, end: 3, quote: '🙂X' },
    mentioned: null,
  })
  expect((await observation('🌍🙂X🙂X')).occurrence).toBeUndefined()
  question.query = 'stale'
  await expect(observation('🙂X')).rejects.toThrow('GEO_QUESTION_MISMATCH')
})
