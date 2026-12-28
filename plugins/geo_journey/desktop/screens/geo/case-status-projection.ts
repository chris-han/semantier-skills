/** Presentation-only readback for the existing GEO workbench. No Case store or solver. */
import type { EvolutionRunV1, EvolutionScopeV1 } from '@/contracts/state-evolution'
import type { ArtifactPinSchema } from '@/contracts/ontology-workbench-read-model'

export type ReplayPin = (typeof ArtifactPinSchema)['_output']
type CaseIdentity = { project: string; task: string; version: string; projectBindingRevision: number; taskRevision: number }

/**
 * This is an input from an independently authorized owner, never inferred from
 * GEO logical-folder/session IDs or accepted from user-entered text. The
 * currently shipped signed GEO port has no such owner association.
 */
export type CaseOwnerAssociation = CaseIdentity & {
  signedScope: string
  semanticProject: string
  selectedHead: ReplayPin
  workId?: string
}

export type ReplayCheckpoint = {
  id: string
  kind: 'PROJECT_REVISION' | 'WORK_STATUS_OBSERVATION'
  observedAt: string
  status: string
  workWitness?: { id: string; requestHash: string; checkpoint: number; createdAt: string }
  sources: readonly ReplayPin[]
}

export type NativeCaseReadback = {
  state: 'PROJECT_OWNER_REPLAY'
  goal: string
  goalOutcome: 'UNKNOWN'
  selectedHead: ReplayPin
  currentHead: ReplayPin
  currentPointerObservedAt: string
  timeline: readonly ReplayCheckpoint[]
}

export type ModeledTimeline = {
  mode: 'HYPOTHETICAL' | 'CLIENT_PREVIEW'
  scenarioId: string
  runId: string
  basisHash: string
  events: readonly {
    id: string
    kind: string
    lane: 'MODEL'
    order: number
    microstep: number
    modelTime: number | null
    sources: readonly ReplayPin[]
  }[]
}

type AssessmentState = 'outside' | 'satisfied' | 'required' | 'unknown' | 'conflict'
export type ReadinessCondition = {
  id: string
  slot: number
  label: string
  state: AssessmentState
  definition: ReplayPin
  evidence: readonly ReplayPin[]
}
export type ReadinessStage = {
  id: string
  order: number
  label: string
  join: 'AND' | 'OR'
  // Owner-projected disposition, never derived by the layout.
  disposition: 'UNKNOWN' | 'HOLD' | 'ELIGIBLE'
  basis: ReplayPin
  conditions: readonly ReadinessCondition[]
}
/** Ephemeral mapping of an existing owner decision projection, not a new wire/authority. */
export type ReadinessSnapshot = {
  basis: ReplayPin
  scenarioId: string
  mode: 'HYPOTHETICAL' | 'HISTORICAL_OWNER_READBACK'
  stages: readonly ReadinessStage[]
}
export type CaseStatusProjection = {
  actual:
    | { state: 'UNKNOWN'; reason: 'SEMANTIC_PROJECT_BINDING_REQUIRED' | 'OWNER_REPLAY_UNAVAILABLE' }
    | NativeCaseReadback
  planned: ModeledTimeline | null
  readiness: { current: ReadinessSnapshot; previous?: ReadinessSnapshot } | null
}

export function absentCaseStatus(): CaseStatusProjection {
  return { actual: { state: 'UNKNOWN', reason: 'SEMANTIC_PROJECT_BINDING_REQUIRED' },
    planned: null, readiness: null }
}

const exactHash = /^sha256:[0-9a-f]{64}$/
const projectRef = /^project:[0-9a-f]{32}$/
const workRef = /^[A-Za-z0-9_.:-]{1,128}$/
function fail(): never { throw Error('GEO_CASE_REPLAY_UNAVAILABLE') }
function obj(value: unknown): Record<string, unknown> {
  if (!value || typeof value !== 'object' || Array.isArray(value)) return fail()
  return value as Record<string, unknown>
}
function text(value: unknown): string {
  return typeof value === 'string' && value.length > 0 ? value : fail()
}
function array(value: unknown): unknown[] {
  return Array.isArray(value) ? value : fail()
}
function pin(value: unknown, kind?: string): ReplayPin {
  const r = obj(value)
  const p = { artifact_kind: text(r.artifact_kind), artifact_ref: text(r.artifact_ref), artifact_hash: text(r.artifact_hash) }
  if (!exactHash.test(p.artifact_hash) || (kind !== undefined && p.artifact_kind !== kind)) return fail()
  return p
}
export function replayPinKey(p: ReplayPin): string {
  return JSON.stringify([p.artifact_kind, p.artifact_ref, p.artifact_hash])
}
function same(a: ReplayPin, b: ReplayPin): boolean { return replayPinKey(a) === replayPinKey(b) }
function pins(input: unknown, kind?: string): ReplayPin[] {
  const out = array(input).map(v => pin(v, kind))
  if (!out.length || new Set(out.map(p => JSON.stringify([p.artifact_kind, p.artifact_ref]))).size !== out.length) fail()
  return out
}
function samePins(a: ReplayPin[], b: ReplayPin[]) {
  return a.length === b.length && a.every((p, i) => same(p, b[i]))
}
function ownerScope(signedScope: string): [string, string, string] {
  const scope = JSON.parse(signedScope) as unknown
  const values = array(scope)
  if (values.length !== 3) fail()
  return [text(values[0]), text(values[1]), text(values[2])]
}
function owner(record: Record<string, unknown>, scope: [string, string, string], actorKey = 'owner_actor_id') {
  if (record[actorKey] !== scope[0] || record.workspace_id !== scope[1] || record.organization_id !== scope[2]) fail()
}
function timestamp(value: unknown): string {
  const s = text(value)
  if (!/(?:Z|[+-]\d\d:\d\d)$/.test(s) || !Number.isFinite(Date.parse(s))) fail()
  return s
}
function at(value: string) { return Date.parse(value) }
function validRevision(value: number): boolean { return Number.isSafeInteger(value) && value > 0 }

/** Defense-in-depth on the exact signed native Project/Work response, not authentication. */
export function decodeProjectCaseReadback(wire: unknown, association: CaseOwnerAssociation): CaseStatusProjection {
  const scope = ownerScope(association.signedScope)
  if (!projectRef.test(association.semanticProject) || !validRevision(association.projectBindingRevision) ||
      !validRevision(association.taskRevision)) fail()
  const expectedHead = pin(association.selectedHead, 'project_semantic_head')
  const r = obj(wire)
  if (r.case_scope !== 'DEVELOPMENT_PROJECT_ONLY' || r.source_authority !== 'HISTORICAL_OWNER_REPLAY') fail()
  const h = obj(r.head), d = obj(r.decision), binding = obj(r.case_work_binding)
  owner(h, scope); owner(d, scope, 'actor_id'); owner(binding, scope)
  if (binding.schema_ref !== 'semantier.project_case_work_binding.v1' ||
      h.project_ref !== association.semanticProject || binding.project_ref !== association.semanticProject) fail()
  const selected = pin(h, 'project_semantic_head'), current = pin(r.current_head, 'project_semantic_head')
  const decided = pin(d, 'decision_record'), graph = pin(h.graph, 'context_graph')
  const chain = pins(binding.head_chain, 'project_semantic_head')
  if (!same(selected, expectedHead) || !same(selected, pin(binding.head)) ||
      !same(selected, chain[chain.length - 1]) || chain.length > 64 || h.revision !== chain.length ||
      (chain.length === 1 ? h.parent !== null : !same(pin(h.parent), chain[chain.length - 2])) ||
      !same(decided, pin(binding.decision)) || !same(decided, pin(h.decision)) ||
      !same(graph, pin(binding.graph)) || !same(graph, pin(d.context)) || d.purpose !== 'EVALUATION') fail()
  const evidence = pins(h.evidence, 'evidence')
  if (!samePins(evidence, pins(binding.evidence, 'evidence')) || !samePins(evidence, pins(d.evidence, 'evidence'))) fail()
  const recorded = timestamp(h.recorded_at), pointer = timestamp(r.current_head_observed_at)
  if (timestamp(d.recorded_at) !== recorded || at(pointer) < at(recorded)) fail()
  const timeline: ReplayCheckpoint[] = [
    { id: replayPinKey(selected), kind: 'PROJECT_REVISION', observedAt: recorded,
      status: 'RECORDED_DECISION', sources: [selected, decided, ...evidence] },
  ]
  if (association.workId !== undefined) {
    const w = obj(r.work_observation)
    const created = timestamp(w.created_at), observed = timestamp(w.observed_at)
    if (!workRef.test(association.workId) || w.work_id !== association.workId ||
        !/^[0-9a-f]{64}$/.test(text(w.request_hash)) || w.effect !== 'NOT_MEASURED' ||
        w.goal_outcome !== 'UNKNOWN' || typeof w.checkpoint_version !== 'number' ||
        !Number.isSafeInteger(w.checkpoint_version) || w.checkpoint_version < 0 ||
        !['scheduled', 'paused', 'waiting_for_owner', 'waiting_for_peer', 'ready', 'running',
          'completed', 'cancelled', 'failed'].includes(text(w.status)) ||
        at(created) < at(recorded) || at(observed) < at(created) || at(observed) > at(pointer)) fail()
    timeline.push({ id: 'work:' + association.workId + ':' + w.checkpoint_version,
      kind: 'WORK_STATUS_OBSERVATION', observedAt: observed, status: text(w.status),
      workWitness: { id: association.workId, requestHash: text(w.request_hash), checkpoint: w.checkpoint_version, createdAt: created }, sources: [selected] })
  } else if ('work_observation' in r) fail()
  return { actual: { state: 'PROJECT_OWNER_REPLAY', selectedHead: selected, currentHead: current,
    currentPointerObservedAt: pointer, timeline, goal: text(h.goal), goalOutcome: 'UNKNOWN' },
    planned: null, readiness: null }
}

/** No request until an actual scope-bound owner association is supplied. */
export async function loadOwnerProjectCaseStatus(
  association: CaseOwnerAssociation | null, identity: CaseIdentity, signedScope: string,
  isCurrent: () => boolean, signal: AbortSignal,
  request: (path: string, init: RequestInit) => Promise<Response>,
): Promise<CaseStatusProjection> {
  if (association === null) return absentCaseStatus()
  signal.throwIfAborted()
  if (!isCurrent() || association.signedScope !== signedScope ||
      association.project !== identity.project || association.task !== identity.task ||
      association.version !== identity.version || association.projectBindingRevision !== identity.projectBindingRevision ||
      association.taskRevision !== identity.taskRevision || !validRevision(identity.projectBindingRevision) ||
      !validRevision(identity.taskRevision) || !projectRef.test(association.semanticProject) ||
      (association.workId !== undefined && !workRef.test(association.workId))) fail()
  ownerScope(signedScope)
  const head = pin(association.selectedHead, 'project_semantic_head')
  const query = new URLSearchParams({ hash: head.artifact_hash, include_case_binding: 'true' })
  if (association.workId !== undefined) query.set('case_work_id', association.workId)
  const response = await request('/api/semantier-proxy/api/workbench/projects/' +
    encodeURIComponent(association.semanticProject) + '/heads/' + encodeURIComponent(head.artifact_ref) + '?' + query,
    { method: 'GET', credentials: 'same-origin', cache: 'no-store', redirect: 'error', signal })
  if (!response.ok) fail()
  const body = await response.json()
  signal.throwIfAborted()
  if (!isCurrent()) fail()
  return decodeProjectCaseReadback(body, association)
}

/** Render only structural native-model timing. Never interpret event categories as executed facts. */
export function modeledTimeline(run: EvolutionRunV1, scenarioId: string): ModeledTimeline {
  if ((run.status !== 'SIMULATED' && run.status !== 'CLIENT_PREVIEW') ||
      new Set(run.events.map(e => e.id)).size !== run.events.length) fail()
  return {
    mode: run.status === 'SIMULATED' ? 'HYPOTHETICAL' : 'CLIENT_PREVIEW',
    scenarioId: text(scenarioId), runId: run.runId, basisHash: run.basisHash,
    events: run.events.map(e => ({ id: e.id, kind: e.kind, lane: 'MODEL',
      order: e.order, microstep: e.microstep, modelTime: e.semanticTime,
      sources: e.sourceRefs.map(p => pin(p)) })),
  }
}

/** Reuse the incumbent state-evolution wire verifier. Structural validity is not actual authority. */
export async function readModeledCaseTimeline(
  runWire: unknown, planWire: unknown, scope: EvolutionScopeV1,
): Promise<ModeledTimeline> {
  const { verifyEvolutionPlan, verifyEvolutionRun } = await import('@/contracts/state-evolution')
  const plan = await verifyEvolutionPlan(planWire)
  const run = await verifyEvolutionRun(runWire, plan, scope)
  return modeledTimeline(run, plan.scenario.id)
}

export function compareCondition(previous?: ReadinessCondition, current?: ReadinessCondition) {
  if (!previous) return 'ADDED'
  if (!current) return 'REMOVED_NOT_RELEASED'
  if (previous.id !== current.id || previous.slot !== current.slot ||
      !same(previous.definition, current.definition)) return 'DEFINITION_CHANGED'
  if (previous.state === current.state) return 'UNCHANGED'
  if (current.state === 'unknown') return 'NOW_UNKNOWN'
  if (current.state === 'required' || current.state === 'conflict') return 'NOW_BLOCKING'
  if (current.state === 'satisfied') return previous.state === 'required' ? 'BLOCKING_CONDITION_MET' : 'NEWLY_ESTABLISHED'
  return 'OUTSIDE_REASSESSMENT'
}

/** No predicates are solved here; stable display slots and equal absolute branch angle only. */
export function layoutReadinessSpine(snapshot: ReadinessSnapshot) {
  const Y = 112, LEN = 48, GAP = 224
  if (!snapshot.scenarioId || !['HYPOTHETICAL', 'HISTORICAL_OWNER_READBACK'].includes(snapshot.mode) ||
      !snapshot.stages.length || snapshot.stages.length > 12) fail()
  pin(snapshot.basis)
  const ordered = [...snapshot.stages].sort((a, b) => a.order - b.order)
  const stageIds = new Set<string>(), conditionIds = new Set<string>()
  const branches: {id: string; stageId: string; condition: ReadinessCondition;
    from: {x: number; y: number}; to: {x: number; y: number}}[] = []
  const stages = ordered.map((stage, i) => {
    if (stage.order !== i || !stage.id || stageIds.has(stage.id) || !stage.label ||
        !['AND','OR'].includes(stage.join) || !['UNKNOWN','HOLD','ELIGIBLE'].includes(stage.disposition) ||
        stage.conditions.length > 4) fail()
    stageIds.add(stage.id);pin(stage.basis)
    const slots = new Set<number>(), x = 120 + i * GAP
    for (const c of [...stage.conditions].sort((a,b) => a.slot-b.slot)) {
      if (!c.id || conditionIds.has(c.id) || !c.label || !Number.isSafeInteger(c.slot) ||
          c.slot < 0 || c.slot > 3 || slots.has(c.slot) ||
          !['outside','satisfied','required','unknown','conflict'].includes(c.state)) fail()
      conditionIds.add(c.id);slots.add(c.slot);pin(c.definition);c.evidence.forEach(p => pin(p))
      const joint = x - 22 + (c.slot % 2) * 60
      branches.push({ id: c.id, stageId: stage.id, condition: c,
        from: { x: joint - LEN, y: Y + (c.slot < 2 ? -LEN : LEN) }, to: { x: joint, y: Y } })
    }
    return { id: stage.id, x, y: Y, label: stage.label, join: stage.join, disposition: stage.disposition }
  })
  const goal = { x: stages[stages.length-1].x + 155, y: Y, outcome: 'UNKNOWN' as const }
  return { width: goal.x + 105, height: 220, spine: {x1: 20,x2: goal.x,y: Y}, stages, branches, goal }
}

/** Malformed optional projection is UNKNOWN, never a partial diagram. */
export function safeReadinessDiagram(snapshot?: ReadinessSnapshot) {
  try { return snapshot ? layoutReadinessSpine(snapshot) : null } catch { return null }
}

/** Delta is meaningful only on the same scenario and stable shared layout. */
export function compatibleReadiness(previous: ReadinessSnapshot, current: ReadinessSnapshot): boolean {
  if (!safeReadinessDiagram(previous) || !safeReadinessDiagram(current) ||
      previous.scenarioId !== current.scenarioId || previous.mode !== current.mode ||
      previous.stages.length !== current.stages.length) return false
  const sameTopology = (a: ReadinessSnapshot, b: ReadinessSnapshot) => a.stages.every(stage => {
    const peer = b.stages.find(s => s.id === stage.id)
    if (!peer) return false
    return peer.order === stage.order && peer.join === stage.join && stage.conditions.every(c => {
      const sameCondition = peer.conditions.find(x => x.id === c.id)
      return sameCondition ? sameCondition.slot === c.slot : !peer.conditions.some(x => x.slot === c.slot)
    })
  })
  return sameTopology(previous,current) && sameTopology(current,previous)
}

export function caseStatusRenderKey(status: CaseStatusProjection): string {
  return JSON.stringify([
    status.actual.state,
    status.actual.state === 'PROJECT_OWNER_REPLAY' ? replayPinKey(status.actual.selectedHead) : null,
    status.actual.state === 'PROJECT_OWNER_REPLAY' ? replayPinKey(status.actual.currentHead) : null,
    status.planned?.runId, status.readiness?.current?.basis?.artifact_hash, status.readiness?.previous?.basis?.artifact_hash,
  ])
}

export function caseStatusPins(status: CaseStatusProjection): ReplayPin[] {
  const all: ReplayPin[] = []
  if (status.actual.state === 'PROJECT_OWNER_REPLAY') {
    status.actual.timeline.forEach(row => all.push(...row.sources))
    all.push(status.actual.currentHead)
  }
  status.planned?.events.forEach(row => all.push(...row.sources))
  for (const snapshot of [status.readiness?.previous, status.readiness?.current]) {
    if (!snapshot || !safeReadinessDiagram(snapshot)) continue
    all.push(snapshot.basis)
    snapshot.stages.forEach(stage => {
      all.push(stage.basis)
      stage.conditions.forEach(c => all.push(c.definition, ...c.evidence))
    })
  }
  return [...new Map(all.map(p => [replayPinKey(p), p])).values()]
}
