import { expect, it } from 'vitest'
import { proxyRequest } from '@/routes/api/semantier-proxy/$'
import { loadSignedGeo } from './signed-geo'
import { sha256Hex } from '@/lib/sha256'

it.skipIf(process.env.SEMANTIER_GEO_LOOPBACK_TEST !== '1')(
  'signed loopback through the actual browser proxy',
  async () => {
    expect(process.env.SEMANTIER_AGENT_API_URL).toMatch(
      /^http:\/\/127\.0\.0\.1:\d+$/,
    )
    const origin = 'http://127.0.0.1:5173'
    const request = async (path: string, init: RequestInit) => {
      const target = new URL(path, origin)
      const headers = new Headers(init.headers)
      expect(target.origin).toBe(origin)
      expect(target.pathname.startsWith('/api/semantier-proxy/api/plugins/geo_journey/v1/')).toBe(
        true,
      )
      headers.set('Cookie', 'vt_session=' + process.env.TEST_COOKIE)
      headers.set('Origin', origin)
      const [user, workspace, org] = JSON.parse(process.env.TEST_SIGNED_SCOPE!)
      headers.set('X-Semantier-User-Id', user)
      headers.set('X-Semantier-Workspace-Id', workspace)
      headers.set('X-Semantier-Organization-Id', org)
      headers.set('X-Semantier-Application', 'geo_journey')
      headers.set('X-Semantier-Installation', process.env.TEST_GENERATION!)
      const response = await proxyRequest(
        new Request(target, { ...init, headers }),
        target.pathname.replace('/api/semantier-proxy/', ''),
      )
      console.log(init.method, target.pathname.split('/')[4], response.status)
      expect(response.status).toBe(200)
      return response
    }
    const signal = new AbortController().signal
    const load = async () =>
      await loadSignedGeo(
        {
          key: 'signed',
          project: {
            logical_project_id: process.env.TEST_PROJECT!,
            binding_revision: 1,
          },
          isCurrent: () => true,
        },
        process.env.TEST_SIGNED_SCOPE!,
        signal,
        true,
        request,
      )
    const initial = await load()
    expect(initial.cases.length).toBe(1)
    const id = initial.cases[0].id
    const data = await initial.read(id, signal)
    expect(data.observations[0].answer).toBe('Answer\n回答')
    expect(data.observations[0]).toMatchObject({
      cohort: 'intent',
      occurrence: { unit: 'unicode-codepoint', start: 7, end: 9, quote: '回答' },
      mentioned: null,
    })
    expect(data.reference.text).toBe('Synthetic test reference')
    const updated = await initial.review!(
      id,
      {
        decision: 'draft',
        channel: 'editorial',
        note: '用于回环验收，不发送。',
        selected: data.observations[0].id,
      },
      signal,
    )
    const reopened = await (await load()).read(id, signal)
    expect(updated.files.length).toBeGreaterThan(data.files.length)
    expect(reopened.files.map((f) => f.id)).toEqual(
      updated.files.map((f) => f.id),
    )
    const artifact = reopened.files.find(
      (f) => !data.files.some((d) => d.id === f.id) && f.kind === 'draft',
    )!
    const body = await (
      await request(artifact.presentation!.contentUrl, { method: 'GET' })
    ).arrayBuffer()
    expect(await sha256Hex(body)).toBe(artifact.id)
    expect(new TextDecoder().decode(body)).toContain('用于回环验收')
  },
  30000,
)
