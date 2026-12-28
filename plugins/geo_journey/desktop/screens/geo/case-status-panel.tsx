import * as React from 'react'
import type { CaseStatusProjection, ReplayPin } from './case-status-projection'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { compareCondition, compatibleReadiness, replayPinKey, safeReadinessDiagram } from './case-status-projection'
import { AsimovSlider } from '@/components/ui/asimov-slider'
import { Button } from '@/components/ui/button'

export function GeoCaseStatusPanel({ status, synthetic, zh, onInspect }: {
  status: CaseStatusProjection
  synthetic: boolean
  zh: boolean
  onInspect: (pin: ReplayPin) => void
}) {
  const t = (a: string,b: string) => zh ? a : b
  const [step, select] = React.useState(0)
  const [showPrevious, previous] = React.useState(false)
  const sources = (pins: readonly ReplayPin[]) => pins.map(p =>
    <Button key={replayPinKey(p)} variant="ghost" size="sm"
      aria-label={t('查看版本 ', 'Inspect version ') + p.artifact_ref}
      onClick={() => onInspect(p)}>{p.artifact_kind} · {p.artifact_hash.slice(7,19)}</Button>)
  const modeled = status.planned
  const current = status.readiness?.current
  const prior = status.readiness?.previous
  const comparable = prior && current ? compatibleReadiness(prior,current) : false
  const snapshot = showPrevious && prior ? prior : current
  const diagram = safeReadinessDiagram(snapshot)
  const focus = modeled?.events[Math.min(step, modeled.events.length - 1)]
  const stateLabel = (value: string) => ({
    outside: t('范围外', 'Outside'), satisfied: t('已满足', 'Satisfied'),
    required: t('阻塞', 'Required'), unknown: t('未知', 'Unknown'), conflict: t('冲突', 'Conflict'),
  } as Record<string,string>)[value] ?? value
  const changedLabel = (value: string) => ({
    ADDED: t('新增', 'Added'), REMOVED_NOT_RELEASED: t('移除不代表解除', 'Removed, not released'),
    DEFINITION_CHANGED: t('定义已变', 'Definition changed'), NOW_UNKNOWN: t('现在未知', 'Now unknown'),
    NOW_BLOCKING: t('现在阻塞', 'Now blocking'), BLOCKING_CONDITION_MET: t('阻塞条件已满足', 'Blocking condition met'),
    NEWLY_ESTABLISHED: t('新证实', 'Newly established'), OUTSIDE_REASSESSMENT: t('范围已重评', 'Scope reassessed'),
    UNCHANGED: t('无变化', 'Unchanged'),
  } as Record<string,string>)[value] ?? value
  const disposition = (value: string) => value === 'ELIGIBLE' ? t('可行（非执行）','Eligible (not executed)')
    : value === 'HOLD' ? t('暂缓','Hold') : t('未知','Unknown')
  return <section className="tp-section space-y-3" aria-label={t('案例进度与约束', 'Case progress and constraints')} data-testid="geo-case-status">
    <h3>{t('案例进度与约束', 'Case progress and constraints')}</h3>
    {synthetic && <p role="status">{t('模拟数据 · 不代表真实案例', 'Synthetic data · Not an actual case')}</p>}
    <p><strong>{t('总体目标结果：未知', 'Overall goal outcome: Unknown')}</strong> · {t('没有独立效果验收，不因条件满足或任务完成而认定达成。','No independent outcome verified; condition satisfaction or completed Work does not establish goal achievement.')}</p>
    <p className="tp-meta">{t('独立效果基线 / 量化目标 / 实测：未知','Independent outcome baseline / numeric target / actual: Unknown')}</p>
    {status.actual.state === 'UNKNOWN' ? <p role="status">{t(
      '尚无经核验的语义 Project 与当前 GEO 案例绑定；实际进度未知。未启动采集或执行。',
      'No verified semantic Project binding to this GEO case. Actual progress is unknown. Nothing collected or executed.',
    )}</p> : <>
      <p>{t('历史 Project 回放（非现行权威声明）', 'Historical Project replay (not current authority)')} · {status.actual.goal}</p>
      <p className="tp-meta">{t('所选版本', 'Selected revision')} · {status.actual.selectedHead.artifact_hash.slice(7,19)} · {t('当前指针', 'Current pointer')} · {status.actual.currentHead.artifact_hash.slice(7,19)} · {status.actual.currentPointerObservedAt}</p>
      <Table aria-label={t('实际记录时间线', 'Actual recorded timeline')}>
        <TableHeader><TableRow><TableHead>{t('记录时间','Recorded time')}</TableHead><TableHead>{t('事实状态','Recorded state')}</TableHead><TableHead>{t('证据版本','Evidence versions')}</TableHead></TableRow></TableHeader>
        <TableBody>{status.actual.timeline.map(row => <TableRow key={row.id}>
          <TableCell>{row.observedAt}</TableCell>
          <TableCell>{row.kind === 'PROJECT_REVISION' ? t('授权记录的决策','Recorded owner decision') : t('当前 Work 观察','Current Work observation')}{row.kind === 'WORK_STATUS_OBSERVATION' && ' · ' + row.status}</TableCell>
          <TableCell>{row.workWitness && <div className="break-all tp-meta">{row.workWitness.id} · {row.workWitness.checkpoint} · {row.workWitness.requestHash} · {row.workWitness.createdAt}</div>}{sources(row.sources)}</TableCell>
        </TableRow>)}</TableBody>
      </Table>
    </>}
    <h4>{t('计划 / 假设推演', 'Plan / hypothetical replay')}</h4>
    {modeled ? <>
      <p>{modeled.mode === 'HYPOTHETICAL' ? t('假设模拟，不是实际执行', 'Hypothetical simulation, not execution') : t('客户端预览，非真实记录','Client preview, not actual records')} · {modeled.scenarioId} · {modeled.runId.slice(7,19)}</p>
      {modeled.events.length > 1 && <AsimovSlider variant="snap" aria-label={t('推演检查点','Scenario checkpoint')}
        min={0} max={modeled.events.length - 1} value={Math.min(step, modeled.events.length - 1)} onValueChange={select}/>}
      {focus ? <div><strong>{focus.kind}</strong> · {t('模型次序','Model order')} {focus.order} · {focus.modelTime === null ? t('仅次序','Order only') : focus.modelTime}<div>{sources(focus.sources)}</div></div>
        : <p>{t('没有模型事件','No model events')}</p>}
    </> : <p role="status">{t('尚无经核验的计划推演记录。', 'No verified plan replay available.')}</p>}
    <h4>{t('约束就绪图', 'Constraint readiness')}</h4>
    {diagram && snapshot && current ? <>
      <p>{t('条件与阶段状态来自所选决策投影，不是执行许可。', 'Condition and stage states are supplied by the decision projection, not execution permission.')} · {snapshot.scenarioId} · {snapshot.mode === 'HYPOTHETICAL' ? t('假设','Hypothetical') : t('历史 owner 投影','Historical owner projection')}</p>
      {prior && !comparable && <p role="status">{t('版本或布局不同；不计算释放差异。','Different scenario or layout; no release delta inferred.')}</p>}
      {prior && <Button variant="outline" size="sm" aria-pressed={showPrevious} onClick={() => previous(v => !v)}>
        {showPrevious ? t('查看当前','View current') : t('查看前一版本','View previous')}
      </Button>}
      <div className="overflow-x-auto" tabIndex={0} aria-label={t('约束就绪图滚动区','Readiness graph scroll area')}>
        <svg width={diagram.width} height={diagram.height} viewBox={'0 0 ' + diagram.width + ' ' + diagram.height} role="img" aria-label={t('等角条件主脊至总体目标，目标未知','Equal-angle condition spine toward overall goal, goal unknown')}>
          <line x1={diagram.spine.x1} y1={diagram.spine.y} x2={diagram.spine.x2} y2={diagram.spine.y} stroke="currentColor" strokeWidth={1.5}/>
          {diagram.branches.map(b => {
            const isMet = b.condition.state === 'satisfied'
            const old = prior?.stages.find(s => s.id === b.stageId)?.conditions.find(c => c.id === b.id)
            const newlyMet = !showPrevious && comparable && compareCondition(old, b.condition) === 'BLOCKING_CONDITION_MET'
            return <g key={b.id}><line x1={b.from.x} y1={b.from.y} x2={b.to.x} y2={b.to.y}
              stroke={isMet ? 'var(--asimov-success-fg)' : 'currentColor'} strokeWidth={newlyMet ? 3 : isMet ? 2 : 1}
              strokeDasharray={b.condition.state === 'unknown' ? '4 3' : undefined}/>
              <circle cx={b.from.x} cy={b.from.y} r={newlyMet ? 5 : 3} fill={isMet ? 'var(--asimov-success-fg)' : 'currentColor'}/>
              <text x={b.from.x} y={b.from.y + (b.from.y < b.to.y ? -8 : 16)} textAnchor="middle" fontSize="11" fill="currentColor">{b.condition.slot+1}</text>
            </g>
          })}
          {diagram.stages.map(s => <g key={s.id}><circle cx={s.x} cy={s.y} r={5} fill="currentColor"/>
            <text x={s.x} y={s.y + 20} textAnchor="middle" fontSize="11" fill="currentColor">{s.join}</text></g>)}
          <circle cx={diagram.goal.x} cy={diagram.goal.y} r={7} fill="none" stroke="currentColor" strokeDasharray="3 2"/>
          <text x={diagram.goal.x+14} y={diagram.goal.y-6} fontSize="12" fill="currentColor">{t('总体目标','Goal')}</text>
          <text x={diagram.goal.x+14} y={diagram.goal.y+10} fontSize="11" fill="currentColor">{t('未知','Unknown')}</text>
        </svg>
      </div>
      <Table aria-label={t('阶段与条件详情','Stages and condition details')}>
        <TableHeader><TableRow><TableHead>{t('阶段与条件','Stage and condition')}</TableHead><TableHead>{t('状态与差异','State and delta')}</TableHead><TableHead>{t('证据','Evidence')}</TableHead></TableRow></TableHeader>
        <TableBody>{[...snapshot.stages].sort((a,b) => a.order-b.order).map(s => <TableRow key={s.id}><TableCell>
          <strong>{s.label} · {s.join}</strong>{[...s.conditions].sort((a,b) => a.slot-b.slot).map(c => <div key={c.id}>{c.slot+1}. {c.label}</div>)}
        </TableCell><TableCell><strong>{disposition(s.disposition)}</strong>{[...s.conditions].sort((a,b) => a.slot-b.slot).map(c => {
          const old = prior?.stages.find(x=>x.id===s.id)?.conditions.find(x=>x.id===c.id)
          const delta = !showPrevious && comparable ? compareCondition(old,c) : 'UNCHANGED'
          return <div key={c.id}>{stateLabel(c.state)}{delta !== 'UNCHANGED' && ' · '+changedLabel(delta)}</div>
        })}</TableCell><TableCell>{sources([s.basis])}{[...s.conditions].sort((a,b) => a.slot-b.slot).map(c => <div key={c.id}>{sources([c.definition,...c.evidence])}</div>)}</TableCell></TableRow>)}</TableBody>
      </Table>
      {!showPrevious && comparable && prior && prior.stages.flatMap(s => s.conditions.filter(c =>
        !current.stages.find(x=>x.id===s.id)?.conditions.some(x=>x.id===c.id))).map(c =>
          <p key={c.id}>{c.label} · {changedLabel('REMOVED_NOT_RELEASED')}</p>)}
    </> : <p role="status">{t('尚无经核验的决策约束投影。总体目标保持未知。','No verified decision constraint projection. Overall goal remains unknown.')}</p>}
  </section>
}
