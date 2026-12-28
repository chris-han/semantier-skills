import { expect, it } from 'vitest'
import { exactRange } from './contract'
import { makeGeoFixture } from '../../../previews/geo-workbench/service'

it('binds an exact selected answer span and refuses stale, absent or invalid coordinates', async () => {
  const source = makeGeoFixture('zh', null)
  const { observations } = await source.read('A', new AbortController().signal)
  const row = observations[0]
  expect(exactRange(row)?.quote).toBe('仅支持导出 PDF')
  expect(exactRange({ ...row, answer: null })).toBeNull()
  expect(exactRange({ ...row, answer: ' ' + row.answer })).toBeNull()
  for (const start of [-1, 0.5, Infinity, NaN, row.answer!.length])
    expect(
      exactRange({ ...row, occurrence: { ...row.occurrence!, start } }),
    ).toBeNull()
  expect(observations.find((r) => r.answer === null)?.mentioned).toBeNull()
})

import { matchedPredecessor, type Observation } from './contract'

it('converts declared Unicode codepoint spans to UTF-16 without relocating a repeated quote', async () => {
  const row = (
    await makeGeoFixture('zh', null).read('A', new AbortController().signal)
  ).observations[0]
  const answer = '🙂北🚀京。北🚀京'
  const occurrence = {
    unit: 'unicode-codepoint' as const,
    start: 5,
    end: 8,
    quote: '北🚀京',
  }
  const span = exactRange({ ...row, answer, occurrence })!
  expect(span).toEqual({ start: 7, end: 11, quote: '北🚀京' })
  expect(answer.slice(span.start, span.end)).toBe(occurrence.quote)
  expect(
    exactRange({ ...row, answer, occurrence: { ...occurrence, start: 4 } }),
  ).toBeNull()
  expect(
    exactRange({
      ...row,
      answer,
      occurrence: { ...occurrence, unit: 'utf16' as never },
    }),
  ).toBeNull()
})
it('requires distinct ordered revisions and exact dimensions before comparing mentions', async () => {
  const row = (
    await makeGeoFixture('zh', null).read('A', new AbortController().signal)
  ).observations[0]
  expect(matchedPredecessor(row)).toBe(false)
  const current: Observation = {
    ...row,
    id: 'a'.repeat(64),
    mentioned: true,
    previousMention: false,
    provenance: {
      observed: '2026-12-24T00:00:00Z',
      answer: 'c'.repeat(64),
      inspection: 'd'.repeat(64),
      collector: 'a',
      witness: 'b',
    },
    predecessor: {
      revision: 'b'.repeat(64),
      engine: row.engine,
      mode: row.mode,
      cohort: row.cohort,
      question: row.question,
      observed: '2026-12-23T00:00:00Z',
      mentioned: false,
    },
  }
  expect(matchedPredecessor(current)).toBe(true)
  for (const change of [
    { engine: 'other' },
    { mode: 'other' },
    { question: 'other' },
    { cohort: 'intent' },
    { revision: current.id },
    { observed: '2026-12-26T00:00:00Z' },
    { mentioned: true },
  ])
    expect(
      matchedPredecessor({
        ...current,
        predecessor: { ...current.predecessor!, ...change },
      }),
    ).toBe(false)
})
