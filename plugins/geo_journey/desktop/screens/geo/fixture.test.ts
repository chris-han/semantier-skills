// @vitest-environment jsdom
import { expect, it, vi } from 'vitest'
import { createHash } from 'node:crypto'
import {
  bindFixtureDocuments,
  makeGeoFixture,
} from '../../../previews/geo-workbench/service'
import { SourceDocumentPresentationSchema } from '@/contracts/source-document'

it('keeps versioned synthetic Word bytes isolated and delegates non-document reads to the sandbox', async () => {
  const fallback = vi.fn(async () => new Response(null, { status: 403 }))
  vi.stubGlobal('fetch', fallback)
  try {
    bindFixtureDocuments()
    const scope = makeGeoFixture('zh', null)
    const seen = new Set<string>()
    for (const c of scope.cases) {
      const value = await scope.read(c.id, new AbortController().signal)
      expect(value.files.filter((x) => x.kind === 'draft')).toHaveLength(3)
      for (const f of value.files) {
        const doc = SourceDocumentPresentationSchema.parse(f.presentation)
        expect(doc.source.workspaceId).toBe(c.project)
        expect(doc.source.sourceVersion).toBe(c.version)
        const url = new URL(doc.contentUrl, location.origin).href
        const bytes = await (await fetch(url)).arrayBuffer()
        expect(new TextDecoder().decode(bytes.slice(0, 2))).toBe('PK')
        expect(
          'sha256:' +
            createHash('sha256').update(new Uint8Array(bytes)).digest('hex'),
        ).toBe(doc.source.sourceHash)
        seen.add(doc.source.sourceHash)
        expect((await fetch(url, { method: 'POST' })).status).toBe(403)
        expect(
          (await fetch('https://outside.invalid' + doc.contentUrl)).status,
        ).toBe(403)
      }
    }
    expect(seen.size).toBe(10)
    expect(fallback).toHaveBeenCalledTimes(20)
  } finally {
    vi.unstubAllGlobals()
  }
})
