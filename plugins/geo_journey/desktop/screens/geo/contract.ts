import type { CaseStatusProjection } from './case-status-projection'
import type { SourceDocumentPresentation } from '@/contracts/source-document'

export type Observation = {
  id: string
  engine: string
  mode: string
  cohort: 'brand' | 'intent' | 'unknown'
  citationKnown?: boolean
  provenance?: {
    observed: string
    answer: string
    inspection: string
    collector: string
    witness: string
  }
  predecessor?: {
    revision: string
    engine: string
    mode: string
    cohort: string
    question: string
    observed: string
    mentioned: boolean
  }
  question: string
  answer: string | null
  occurrence?: {
    unit: 'unicode-codepoint'
    start: number
    end: number
    quote: string
  }
  citation: string | null
  accurate: boolean | null
  mentioned: boolean | null
  recommended: boolean | null
  gap: string
  previousMention: boolean | null
}
export type GeoCase = {
  id: string
  project: string
  task: string
  version: string
  label: string
  goal: string
  criterion: string
  reference: { title: string; version: string; text: string }
  observed: string
  previous: string
  next: string | null
  run: string
  caseStatus?: CaseStatusProjection
  observations: Observation[]
  alternatives: {
    id: string
    name: string
    tradeoff: string
    kind: 'observe' | 'gather' | 'draft'
  }[]
  actions: {
    channel: string
    owner: string
    instruction: string
    requirement: string
    asset?: string
  }[]
  savedChoice?: string
  files: {
    id: string
    title: string
    version: string
    text: string
    presentation?: SourceDocumentPresentation
    kind: 'report' | 'guide' | 'draft'
  }[]
}
export type GeoPort = {
  scope: string
  synthetic: boolean
  cases: Pick<GeoCase, 'id' | 'project' | 'label' | 'task' | 'version'>[]
  read: (id: string, signal: AbortSignal) => Promise<GeoCase>
  review?: (
    id: string,
    input: {
      decision: string
      selected: string
      channel: string | null
      note: string
    },
    signal: AbortSignal,
  ) => Promise<GeoCase>
}
export function exactRange(row: Observation) {
  const { answer, occurrence: r } = row
  if (
    !answer ||
    !r ||
    r.unit !== 'unicode-codepoint' ||
    !Number.isSafeInteger(r.start) ||
    !Number.isSafeInteger(r.end) ||
    r.start < 0 ||
    r.end <= r.start
  )
    return null
  const chars = Array.from(answer)
  if (r.end > chars.length || chars.slice(r.start, r.end).join('') !== r.quote)
    return null
  // Convert to JS UTF-16 boundaries only at render time.
  const start = chars.slice(0, r.start).join('').length
  return { start, end: start + r.quote.length, quote: r.quote }
}
export function matchedPredecessor(row: Observation) {
  const p = row.predecessor
  return (
    !!p &&
    !!row.provenance &&
    row.cohort !== 'unknown' &&
    !!row.mode &&
    row.mentioned !== null &&
    row.previousMention === p.mentioned &&
    /^[a-f0-9]{64}$/.test(p.revision) &&
    /^[a-f0-9]{64}$/.test(row.id) &&
    p.revision !== row.id &&
    p.engine === row.engine &&
    p.mode === row.mode &&
    p.cohort === row.cohort &&
    p.question === row.question &&
    Date.parse(p.observed) < Date.parse(row.provenance.observed)
  )
}
