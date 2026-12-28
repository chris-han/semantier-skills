import assert from 'node:assert/strict'
import { test } from 'node:test'
import {
  absentCaseStatus, decodeProjectCaseReadback, loadOwnerProjectCaseStatus,
  layoutReadinessSpine, compareCondition, compatibleReadiness, modeledTimeline, caseStatusPins, safeReadinessDiagram, caseStatusRenderKey,
} from '../plugins/geo_journey/desktop/screens/geo/case-status-projection.ts'

const p = (artifact_kind, id) => ({
  artifact_kind, artifact_ref: 'fixture:' + id,
  artifact_hash: 'sha256:' + (id.charCodeAt(0) % 16).toString(16).repeat(64),
})
const selected = p('project_semantic_head', 'a')
const current = p('project_semantic_head', 'b')
const decision = p('decision_record', 'c')
const graph = p('context_graph', 'g')
const ev = p('evidence', 'e')
const org = 'fixture-org', ws = 'fixture-ws', actor = 'fixture-actor'
const scope = JSON.stringify([actor, ws, org])
const project = 'project:' + '1'.repeat(32)
const logical = 'logical-folder-2'
const caseIdentity = { project: logical, task: 'session-3', version: '4'.repeat(64), projectBindingRevision: 2, taskRevision: 3 }
const association = { ...caseIdentity, semanticProject: project, selectedHead: selected, signedScope: scope, workId: 'work-4' }
const at = '2026-01-01T00:00:00Z'
const now = '2026-01-03T00:00:00Z'
const wire = {
  head: { ...selected, project_ref: project, organization_id: org, workspace_id: ws, owner_actor_id: actor,
    revision: 1, parent: null, decision, graph, evidence: [ev], recorded_at: at, goal: 'Synthetic goal' },
  decision: { ...decision, organization_id: org, workspace_id: ws, actor_id: actor, context: graph, evidence: [ev], purpose: 'EVALUATION', recorded_at: at },
  case_work_binding: { schema_ref: 'semantier.project_case_work_binding.v1', project_ref: project,
    organization_id: org, workspace_id: ws, owner_actor_id: actor, head: selected, head_chain: [selected], decision, graph, evidence: [ev] },
  current_head: current, source_authority: 'HISTORICAL_OWNER_REPLAY', case_scope: 'DEVELOPMENT_PROJECT_ONLY',
  current_head_observed_at: now,
  work_observation: { work_id: 'work-4', request_hash: 'a'.repeat(64), created_at: '2026-01-02T00:00:00Z',
    observed_at: now, checkpoint_version: 2, status: 'completed', effect: 'NOT_MEASURED', goal_outcome: 'UNKNOWN' },
}

test('missing owner relation yields explicit unknown, never an empty or successful intervention', () => {
  assert.deepEqual(absentCaseStatus(), { actual: { state: 'UNKNOWN', reason: 'SEMANTIC_PROJECT_BINDING_REQUIRED' }, planned: null, readiness: null })
})

test('native selected historical head, current pointer, Work observation and goal remain distinct', () => {
  const v = decodeProjectCaseReadback(wire, association)
  assert.equal(v.actual.state, 'PROJECT_OWNER_REPLAY')
  assert.deepEqual(v.actual.selectedHead, selected)
  assert.deepEqual(v.actual.currentHead, current)
  assert.equal(v.actual.timeline[0].kind, 'PROJECT_REVISION')
  assert.equal(v.actual.timeline[1].kind, 'WORK_STATUS_OBSERVATION')
  assert.equal(v.actual.timeline[1].status, 'completed')
  assert.equal(v.actual.goalOutcome, 'UNKNOWN')
  assert.deepEqual(caseStatusPins(v), [selected, decision, ev, current])
  for (const mutate of [
    w => w.case_work_binding.organization_id = 'foreign',
    w => w.case_work_binding.project_ref = 'other',
    w => w.head.artifact_hash = current.artifact_hash,
    w => w.case_work_binding.head_chain = [current, selected],
    w => w.decision.artifact_hash = selected.artifact_hash,
    w => w.case_work_binding.evidence = [],
    w => w.case_work_binding.evidence = [ev, ev],
    w => w.work_observation.goal_outcome = 'ACCEPTED',
    w => w.work_observation.effect = 'OBSERVED',
    w => w.work_observation.work_id = 'foreign-work',
    w => w.work_observation.created_at = '2025-12-31T00:00:00Z',
    w => w.work_observation.observed_at = '2026-01-04T00:00:00Z',
    w => w.current_head_observed_at = '2025-12-31T00:00:00Z',
    w => w.source_authority = 'CURRENT_CERTIFIED',
    w => w.case_scope = 'PRODUCTION_CASE',
  ]) {
    const w = structuredClone(wire); mutate(w)
    assert.throws(() => decodeProjectCaseReadback(w, association))
  }
})

test('optional owner read uses exact same origin native GET, refuses missing/foreign/stale mapping before network', async () => {
  const calls = []
  let live = true
  const req = async (url, init) => {
    calls.push({ url, init })
    return Response.json(wire)
  }
  const signal = new AbortController().signal
  assert.equal((await loadOwnerProjectCaseStatus(null, caseIdentity, scope, () => live, signal, req)).actual.state, 'UNKNOWN')
  assert.equal(calls.length, 0)
  for (const a of [
    { ...association, project: 'other-folder' },
    { ...association, task: 'other-session' },
    { ...association, version: '5'.repeat(64) },
    { ...association, projectBindingRevision: 1 },
    { ...association, taskRevision: 2 },
    { ...association, taskRevision: NaN },
    { ...association, signedScope: JSON.stringify(['other', ws, org]) },
    { ...association, semanticProject: logical },
    { ...association, workId: '../forbidden' },
  ]) await assert.rejects(() => loadOwnerProjectCaseStatus(a, caseIdentity, scope, () => live, signal, req))
  assert.equal(calls.length, 0)
  await loadOwnerProjectCaseStatus(association, caseIdentity, scope, () => live, signal, req)
  assert.equal(calls.length, 1)
  const url = new URL(calls[0].url, 'https://workspace.invalid')
  assert.equal(url.origin, 'https://workspace.invalid')
  assert.equal(url.pathname, '/api/semantier-proxy/api/workbench/projects/' + encodeURIComponent(project) + '/heads/' + encodeURIComponent(selected.artifact_ref))
  assert.equal(url.searchParams.get('hash'), selected.artifact_hash)
  assert.equal(url.searchParams.get('include_case_binding'), 'true')
  assert.equal(url.searchParams.get('case_work_id'), 'work-4')
  assert.equal(calls[0].init.method, 'GET')
  assert.equal(calls[0].init.redirect, 'error')
  assert.equal(calls[0].init.cache, 'no-store')
  await assert.rejects(() => loadOwnerProjectCaseStatus(association, caseIdentity, scope, () => false, signal, req))
  await assert.rejects(() => loadOwnerProjectCaseStatus(association, caseIdentity, scope, () => live, signal,
    async () => { live = false; return Response.json(wire) }))
})

test('native modeled events always stay on hypothetical lane regardless of category or observed timestamp', () => {
  const run = { status: 'SIMULATED', runId: 'sha256:' + '1'.repeat(64), basisHash: 'sha256:' + '2'.repeat(64),
    events: [{ id: 'event-1', kind: 'CONDITION_MET', order: 0, microstep: 0, semanticTime: 1, observedAt: now,
      semanticCategory: 'OBSERVATION', sourceRefs: [ev], deltas: [], payload: { accepted: true } }] }
  const x = modeledTimeline(run, 'fixture-scenario')
  assert.equal(x.mode, 'HYPOTHETICAL')
  assert.equal(x.events[0].lane, 'MODEL')
  assert.equal(x.events[0].modelTime, 1)
  assert.equal('observedAt' in x.events[0], false)
  assert.equal('outcome' in x, false)
  assert.equal(modeledTimeline({...run,status:'CLIENT_PREVIEW'}, 'preview').mode, 'CLIENT_PREVIEW')
  assert.throws(() => modeledTimeline({...run,status:'INVALID'}, 'bad'))
  assert.throws(() => modeledTimeline({...run,events:[...run.events,...run.events]},'duplicate'))
})

const def = p('rule_projection', 'r'), basis = p('decision_evidence_view', 'v')
const first = { id: 'c-1', slot: 0, label: 'permit', state: 'required', definition: def, evidence: [ev] }
const second = { id: 'c-2', slot: 2, label: 'closure', state: 'unknown', definition: p('rule_projection', 'q'), evidence: [ev] }
const stage = { id: 'stage-a', order: 0, label: 'Reopening eligibility', join: 'AND', disposition: 'HOLD', basis, conditions: [first, second] }
const stage2 = { id: 'stage-b', order: 1, label: 'Review', join: 'OR', disposition: 'UNKNOWN', basis, conditions: [] }
const snap = { basis, scenarioId: 'test-hypothetical', mode: 'HYPOTHETICAL', stages: [stage,stage2] }

test('all fishbone segments exact uniform mirrored 45 degrees, stable stage and goal geometry', () => {
  const a = layoutReadinessSpine(snap)
  const changed = { ...snap, stages: [{ ...stage, disposition:'ELIGIBLE', conditions: [{...first,state:'satisfied'}, {...second,state:'outside'}] }, stage2] }
  const b = layoutReadinessSpine(changed)
  assert.deepEqual(a.branches.map(x=>[x.id,x.from,x.to]), b.branches.map(x=>[x.id,x.from,x.to]))
  for (const x of a.branches) assert.equal(Math.abs(x.from.x-x.to.x), Math.abs(x.from.y-x.to.y))
  assert.ok(a.branches.some(x=>x.from.y < x.to.y))
  assert.ok(a.branches.some(x=>x.from.y > x.to.y))
  assert.equal(b.goal.outcome, 'UNKNOWN')
  assert.ok(b.goal.x > b.stages.at(-1).x)
  assert.equal(b.stages[0].disposition, 'ELIGIBLE')
  assert.equal(compatibleReadiness(snap,changed),true)
  assert.equal(compatibleReadiness(snap,{...changed,scenarioId:'different'}),false)
  assert.equal(compatibleReadiness(snap,{...changed,mode:'HISTORICAL_OWNER_READBACK'}),false)
  assert.equal(compatibleReadiness(snap,{...changed,stages:[{...stage2,order:0},{...stage,order:1}]}),false)
  assert.equal(compatibleReadiness(snap,{...changed,stages:[{...stage,join:'OR'},stage2]}),false)
  assert.equal(compatibleReadiness(snap,{...changed,stages:[stage]}),false)
  assert.equal(compatibleReadiness(snap,{...changed,stages:[stage,{...stage2,id:'different-stage'}]}),false)
  for (const s of [
    { ...snap, stages: [stage2] },
    { ...snap, stages: [{ ...stage, conditions: [first, {...second,slot:0}] }] },
    { ...snap, stages: [{ ...stage, conditions: [first, {...second,id:first.id}] }] },
    { ...snap, stages: [{ ...stage, conditions: [{...first,slot:8}] }] },
    { ...snap, stages: [{ ...stage, conditions: [{...first,state:'fake'}] }] },
  ]) assert.throws(() => layoutReadinessSpine(s))
})

test('diff distinguishes blocking condition now met, unknown established and definition drift', () => {
  assert.equal(compareCondition(first, {...first,state:'satisfied'}), 'BLOCKING_CONDITION_MET')
  assert.equal(compareCondition(first, {...first,state:'outside'}), 'OUTSIDE_REASSESSMENT')
  assert.equal(compareCondition(second, {...second,state:'satisfied'}), 'NEWLY_ESTABLISHED')
  assert.equal(compareCondition(first, {...first,state:'unknown'}), 'NOW_UNKNOWN')
  assert.equal(compareCondition(first, {...first,definition:p('rule_projection','z'),state:'satisfied'}), 'DEFINITION_CHANGED')
  assert.equal(compareCondition(undefined,first),'ADDED')
  assert.equal(compareCondition(first,undefined),'REMOVED_NOT_RELEASED')
  assert.equal(compareCondition(first,first),'UNCHANGED')
})

test('malformed projection has no graph or inspectable fake pins; exact run/version resets selection', () => {
  const invalid = { ...snap, stages: [{...stage,conditions:[first,{...second,slot:0}]}] }
  assert.equal(safeReadinessDiagram(invalid),null)
  assert.equal(compatibleReadiness(snap,invalid),false)
  const status = {...absentCaseStatus(),readiness:{current:invalid}}
  assert.deepEqual(caseStatusPins(status),[])
  assert.doesNotThrow(() => caseStatusRenderKey({...absentCaseStatus(),readiness:{current:{stages:[]}}}))
  const v1 = {...absentCaseStatus(),planned:{runId:'run-1'}}
  const v2 = {...absentCaseStatus(),planned:{runId:'run-2'}}
  assert.notEqual(caseStatusRenderKey(v1),caseStatusRenderKey(v2))
  assert.notEqual(caseStatusRenderKey({...absentCaseStatus(),readiness:{current:snap}}),
    caseStatusRenderKey({...absentCaseStatus(),readiness:{current:{...snap,basis:p('decision_evidence_view','z')}}}))
})
