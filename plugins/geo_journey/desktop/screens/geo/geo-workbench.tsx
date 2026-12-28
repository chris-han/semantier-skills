import { WorkspaceArtifactRequestContext } from '@/components/workspace-artifacts/workspace-artifact-request-context'
import { MarkdownPresentationAdapter } from '@/screens/source-evidence/markdown-presentation-adapter'
import { resolveSourceEvidenceViewerConfig } from '@/server/source-evidence-viewer-config'
import { loadSignedGeo } from './signed-geo'
import {
  useContext,
  useEffect,
  useLayoutEffect,
  useRef,
  useState,
  useSyncExternalStore,
} from 'react'
import { WorkspaceDesktopPanes } from '@/components/workspace-task-panes'
import {
  AsimovCenterRailFooter,
  AsimovCenterRailSelect,
  AsimovCenterRailDivider,
} from '@/components/asimov/asimov-center-rail-footer'
import { Button } from '@/components/ui/button'
import { SearchField } from '@/components/ui/search-field'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
import { caseStatusPins, caseStatusRenderKey, replayPinKey } from './case-status-projection'
import { GeoCaseStatusPanel } from './case-status-panel'
import type { ReplayPin } from './case-status-projection'
import { getLocale } from '@/lib/i18n'
import {
  exactRange,
  matchedPredecessor,
  type GeoCase,
  type GeoPort,
  type Observation,
} from './contract'

const viewerConfig = resolveSourceEvidenceViewerConfig()
type Panes = NonNullable<React.ContextType<typeof WorkspaceDesktopPanes>>
type View = 'dashboard' | 'diagnosis' | 'decision' | 'actions' | 'reassessment'
type UI = {
  view: View
  filter: string
  search: string
  focus?: string
  caseEvidence?: string
  option?: string
  choice?: string
  file?: string
  paused?: boolean
  scroll?: Partial<Record<View, number>>
}
const positions = new WeakMap<GeoPort, Map<string, UI>>()
const active = new WeakMap<GeoPort, string>()
const zh = () => getLocale() === 'zh'
const t = (cn: string, en: string) => (zh() ? cn : en)
const views = () => [
  { value: 'dashboard', label: 'SOP Dashboard' },
  { value: 'diagnosis', label: t('诊断分析', 'Diagnosis') },
  { value: 'decision', label: t('决策', 'Decision') },
  { value: 'actions', label: t('干预行动', 'Intervention Actions') },
  { value: 'reassessment', label: t('效果评估', 'Reassessment') },
]
export function GeoWorkbench({
  port,
  signedScope,
}: {
  port?: GeoPort
  signedScope?: string
}) {
  const panes = useContext(WorkspaceDesktopPanes)
  if (!panes)
    return <p role="alert">{t('请在工作区中打开', 'Open in Workspace')}</p>
  return signedScope ? (
    <SignedCases panes={panes} signedScope={signedScope} />
  ) : (
    <Hosted panes={panes} port={port} />
  )
}
function SignedCases({
  panes,
  signedScope,
}: {
  panes: Panes
  signedScope: string
}) {
  const request = useContext(WorkspaceArtifactRequestContext)
  const project = useSyncExternalStore(
    panes.subscribeHostedProject,
    panes.getHostedProject,
    panes.getHostedProject,
  )
  const [refresh, retry] = useState(0)
  const key = JSON.stringify([
    signedScope,
    project.key,
    project.epoch,
    project.selected,
    project.status,
    project.projects.find((p) => p.logical_project_id === project.selected)
      ?.binding_revision,
    refresh,
  ])
  const [loaded, setLoaded] = useState<{ key: string; port?: GeoPort }>()
  useEffect(() => {
    const capture = panes.captureHostedProject()
    if (!capture) {
      setLoaded({ key })
      return
    }
    const controller = new AbortController()
    loadSignedGeo(capture, signedScope, controller.signal, zh(), request).then(
      (port) => {
        if (!controller.signal.aborted && capture.isCurrent())
          setLoaded({ key, port })
      },
      () => {
        if (!controller.signal.aborted) setLoaded({ key })
      },
    )
    return () => controller.abort()
  }, [panes, key, signedScope, request])
  const port = loaded?.key === key ? loaded.port : undefined
  if (port?.cases.length)
    return (
      <Hosted
        key={key}
        panes={panes}
        port={port}
        refresh={() => retry((x) => x + 1)}
      />
    )
  return (
    <div className="tp tp-host tp-hosted">
      <panes.Rail title={t('GEO 品牌优化', 'GEO Brand Optimization')}>
        <div className="tp tp-rail">
          {t('项目观察', 'Project observations')}
        </div>
      </panes.Rail>
      <main className="tp-canvas">
        <div className="tp-content">
          <h2>GEO</h2>
          <p role="status">
            {loaded?.key !== key
              ? t('正在读取项目…', 'Loading project…')
              : port
                ? t(
                    '最近 50 个会话内没有本项目可读取的观察。未启动采集。',
                    'No observations in the last 50 sessions for this project. No collection started.',
                  )
                : t(
                    '请确认所选项目已绑定且允许读取。',
                    'Check the selected project binding and read access.',
                  )}
          </p>
          <Button variant="outline" onClick={() => retry((x) => x + 1)}>
            {t('刷新', 'Refresh')}
          </Button>
        </div>
      </main>
    </div>
  )
}
function Hosted({
  panes,
  port,
  refresh,
}: {
  panes: Panes
  port?: GeoPort
  refresh?: () => void
}) {
  const request = useContext(WorkspaceArtifactRequestContext)
  const project = useSyncExternalStore(
    panes.subscribeHostedProject,
    panes.getHostedProject,
    panes.getHostedProject,
  )
  const [id, select] = useState(() => port && active.get(port))
  const list =
    port?.cases.filter(
      (item) => port.synthetic || item.project === project.selected,
    ) ?? []
  const chosen = list.find((x) => x.id === id) ?? list[0]
  const key = JSON.stringify([
    port?.scope,
    project.key,
    project.selected,
    chosen?.project,
    chosen?.id,
    chosen?.task,
    chosen?.version,
  ])
  const [loaded, set] = useState<{ key: string; data?: GeoCase }>()
  useEffect(() => {
    if (!port || !chosen) return
    const controller = new AbortController()
    port.read(chosen.id, controller.signal).then(
      (data) => {
        if (!controller.signal.aborted)
          set({
            key,
            data:
              data.project === chosen.project &&
              data.id === chosen.id &&
              data.version === chosen.version &&
              data.task === chosen.task
                ? data
                : undefined,
          })
      },
      () => {
        if (!controller.signal.aborted) set({ key })
      },
    )
    return () => controller.abort()
  }, [key, port, chosen])
  const selector = (
    <>
      {refresh && (
        <Button variant="outline" size="sm" onClick={refresh}>
          {t('刷新', 'Refresh')}
        </Button>
      )}
      {list.length > 1 ? (
        <AsimovCenterRailSelect
          label={t('案例', 'Case')}
          value={chosen.id}
          options={list.map((x) => ({ label: x.label, value: x.id }))}
          onValueChange={(next) => {
            active.set(port!, next)
            select(next)
          }}
        />
      ) : null}
    </>
  )
  if (!port || !chosen || loaded?.key !== key || !loaded.data)
    return (
      <div className="tp tp-host tp-hosted">
        <panes.Rail title={t('GEO 品牌优化', 'GEO Brand Optimization')}>
          <div className="tp tp-rail">{selector}</div>
        </panes.Rail>
        <main className="tp-canvas">
          <div className="tp-content">
            <h2>{t('GEO 品牌优化', 'GEO Brand Optimization')}</h2>
            <p role="status">
              {port && chosen && loaded?.key !== key
                ? t('正在核对版本…', 'Checking revision…')
                : t(
                    '当前项目没有可读取的 GEO 任务。未启动采集。',
                    'No accessible GEO task in this project. Collection has not started.',
                  )}
            </p>
          </div>
        </main>
      </div>
    )
  return (
    <Surface
      key={key}
      scope={key}
      data={loaded.data}
      panes={panes}
      port={port}
      selector={selector}
    />
  )
}
function Surface({
  scope,
  data: original,
  panes,
  port,
  selector,
}: {
  scope: string
  data: GeoCase
  panes: Panes
  port: GeoPort
  selector: React.ReactNode
}) {
  const [data, replaceData] = useState(original)
  const [note, write] = useState('')
  const [channel, choose] = useState('website')
  const [receipt, statusOf] = useState<'idle' | 'saving' | 'unknown' | 'saved'>(
    'idle',
  )
  const saving = useRef<AbortController | null>(null)
  useEffect(() => () => saving.current?.abort(), [])
  const [ui, set] = useState<UI>(
    () =>
      positions.get(port)?.get(scope) ?? {
        view: 'dashboard',
        filter: 'all',
        search: '',
      },
  )
  const patch = (change: Partial<UI>) =>
    set((previous) => ({ ...previous, ...change }))
  const scroll = useRef<HTMLDivElement>(null)
  useLayoutEffect(() => {
    if (!positions.has(port)) positions.set(port, new Map())
    positions.get(port)!.set(scope, ui)
  }, [port, scope, ui])
  useLayoutEffect(() => {
    if (scroll.current)
      scroll.current.scrollTop =
        positions.get(port)?.get(scope)?.scroll?.[ui.view] ?? 0
  }, [port, scope, ui.view, ui.file])
  const cohorts = [
    { value: 'all', label: t('全部', 'All') },
    { value: 'brand', label: t('品牌直问', 'Branded') },
    { value: 'intent', label: t('购买意图', 'Buyer intent') },
  ]
  const rows = data.observations.filter(
    (r) => ui.filter === 'all' || r.cohort === ui.filter,
  )
  const selected = rows.find((r) => r.id === ui.focus) ?? rows[0]
  const range = selected && exactRange(selected)
  const answered = rows.filter((r) => r.answer !== null)
  const errors = rows.filter((r) => r.accurate === false)
  const comparable = answered.filter(matchedPredecessor)
  const count = (f: (r: Observation) => boolean | null) => {
    const known = answered.filter((r) => f(r) !== null)
    return known.length ? known.filter(f).length + ' / ' + known.length : '—'
  }
  const decision = data.alternatives.find(
    (x) => x.id === (port.synthetic ? ui.choice : data.savedChoice),
  )
  async function save() {
    if (
      !port.review ||
      !ui.option ||
      !selected ||
      saving.current ||
      receipt === 'unknown'
    )
      return
    const attempt = new AbortController()
    saving.current = attempt
    statusOf('saving')
    try {
      const updated = await port.review(
        data.id,
        {
          selected: selected.id,
          decision: ui.option,
          channel: ui.option === 'draft' ? channel : null,
          note,
        },
        attempt.signal,
      )
      if (attempt.signal.aborted) return
      replaceData(updated)
      write('')
      statusOf('saved')
      patch({ view: 'actions', file: undefined })
      panes.reveal('files')
    } catch {
      if (!attempt.signal.aborted) statusOf('unknown')
    } finally {
      saving.current = null
    }
  }
  const files =
    data.observations.length === 0
      ? []
      : !port.synthetic
        ? data.files
        : data.files.filter(
            (x) => x.kind === 'report' || decision?.kind === 'draft',
          )
  const file = files.find((x) => x.id === ui.file)
  const open = (view: View) => patch({ view, file: undefined, caseEvidence: undefined })
  const casePins = data.caseStatus ? caseStatusPins(data.caseStatus) : []
  const caseEvidence = casePins.find(pin => replayPinKey(pin) === ui.caseEvidence)
  const inspectCaseEvidence = (pin: ReplayPin) => {
    const key = replayPinKey(pin)
    if (!casePins.some(item => replayPinKey(item) === key)) return
    patch({ caseEvidence: key, file: undefined })
    panes.reveal('inspector')
  }
  const inspect = (id: string) => {
    patch({ focus: id, file: undefined, caseEvidence: undefined })
    panes.reveal('inspector')
  }
  const revealFile = (id: string) => {
    patch({ file: id })
    panes.reveal('files')
  }
  const status = (v: boolean | null) =>
    v === null ? t('未知', 'Unknown') : v ? t('是', 'Yes') : t('否', 'No')
  const title = t('GEO 品牌优化', 'GEO Brand Optimization')
  const caption = port.synthetic
    ? t('模拟数据 · 仅供交互审阅', 'Synthetic data · UX review only')
    : data.project
  const matrix = (
    <Table
      className="min-w-max"
      aria-label={t('观察矩阵', 'Observation matrix')}
    >
      <TableHeader>
        <TableRow>
          {[
            t('观察', 'Observation'),
            t('提及', 'Mention'),
            t('准确', 'Accurate'),
            t('推荐', 'Recommended'),
            t('引证', 'Citation'),
          ].map((h) => (
            <TableHead key={h} className="px-2 py-2 whitespace-nowrap">
              {h}
            </TableHead>
          ))}
        </TableRow>
      </TableHeader>
      <TableBody>
        {rows.map((r) => (
          <TableRow
            key={r.id}
            className={
              r.id === selected?.id ? 'bg-[var(--asimov-recessed)]' : ''
            }
          >
            <TableCell className="px-2 py-1">
              <Button
                size="sm"
                variant="ghost"
                aria-pressed={r.id === selected?.id}
                onClick={() => inspect(r.id)}
              >
                {r.engine}
              </Button>
            </TableCell>
            {[
              r.mentioned,
              r.accurate,
              r.recommended,
              r.answer === null || r.citationKnown === false
                ? null
                : !!r.citation,
            ].map((v, i) => (
              <TableCell
                className="px-2 py-1 text-xs whitespace-nowrap"
                key={i}
              >
                {status(v)}
              </TableCell>
            ))}
          </TableRow>
        ))}
      </TableBody>
    </Table>
  )
  return (
    <div className="tp tp-host tp-hosted" data-testid="geo-workbench">
      <panes.Rail title={title}>
        <div className="tp tp-rail tp-scroll">
          {selector}
          <SearchField
            aria-label={t('搜索材料', 'Search materials')}
            placeholder={t('搜索材料', 'Search materials')}
            value={ui.search}
            onChange={(e) => patch({ search: e.target.value })}
          />
          <div>
            <span className="tp-meta">
              {data.project} · {data.task}
            </span>
            <strong>{data.goal}</strong>
          </div>
          <div className="tp-rows">
            {[data.reference.title, data.reference.text]
              .join(' ')
              .toLowerCase()
              .includes(ui.search.toLowerCase()) && (
              <button
                onClick={() => {
                  open('diagnosis')
                  panes.reveal('inspector')
                }}
              >
                {data.reference.title} · {data.reference.version}
              </button>
            )}
            {rows
              .filter((r) =>
                [r.engine, r.question, r.answer, r.gap]
                  .join(' ')
                  .toLowerCase()
                  .includes(ui.search.toLowerCase()),
              )
              .map((r) => (
                <button
                  key={r.id}
                  aria-pressed={selected?.id === r.id}
                  onClick={() => {
                    open('diagnosis')
                    inspect(r.id)
                  }}
                >
                  <span className="tp-meta">
                    {r.engine} ·{' '}
                    {cohorts.find((x) => x.value === r.cohort)?.label ??
                      t('问题分组待核', 'Unclassified')}
                  </span>
                  {r.gap}
                </button>
              ))}
          </div>
        </div>
      </panes.Rail>
      <main className="tp-canvas">
        <div
          className="tp-scroll flex-1"
          ref={scroll}
          onScroll={(e) => {
            const top = e.currentTarget.scrollTop
            if (!file) patch({ scroll: { ...ui.scroll, [ui.view]: top } })
          }}
        >
          <div className="tp-content">
            <span className="tp-meta">
              {caption} · {data.task} / {data.version}
            </span>
            {file ? (
              <>
                <Button
                  variant="ghost"
                  size="sm"
                  onClick={() => patch({ file: undefined })}
                >
                  ← {views().find((v) => v.value === ui.view)?.label}
                </Button>
                <h2>
                  {file.title} · {file.version}
                </h2>
                <div
                  className="h-[65vh] min-h-0 overflow-hidden"
                  data-testid="geo-document"
                >
                  {file.presentation?.source.mediaType === 'text/markdown' ? (
                    <MarkdownPresentationAdapter
                      key={file.presentation.sourceIdentityRef}
                      allocated
                      zh={zh()}
                      presentation={file.presentation}
                      viewerConfig={viewerConfig}
                    />
                  ) : (
                    <p role="status">
                      {t('文档版本不可用', 'Document revision unavailable')}
                    </p>
                  )}
                </div>
              </>
            ) : (
              <>
                <h2>{views().find((v) => v.value === ui.view)?.label}</h2>
                {rows.length === 0 ? (
                  <p role="status">
                    {t(
                      '暂无可核验样本，不能判定效果。',
                      'No verifiable samples. Outcome unknown.',
                    )}
                  </p>
                ) : (
                  <>
                    {ui.view === 'dashboard' && (
                      <>
                        <strong>{data.goal}</strong>
                        <p>{data.criterion}</p>
                        <section className="tp-section">
                          <div className="tp-actions">
                            <strong>
                              {t('待核偏差', 'Discrepancies')} · {errors.length}
                            </strong>
                            {errors.map((r) => (
                              <Button
                                key={r.id}
                                variant="outline"
                                size="sm"
                                onClick={() => {
                                  patch({ view: 'diagnosis', focus: r.id })
                                }}
                              >
                                {r.gap} →
                              </Button>
                            ))}
                          </div>
                          <div className="tp-actions">
                            {[
                              [
                                t('有效回答', 'Answers'),
                                answered.length + ' / ' + rows.length,
                              ],
                              [
                                t('提及', 'Mentions'),
                                count((x) => x.mentioned),
                              ],
                              [t('准确', 'Accurate'), count((x) => x.accurate)],
                              [
                                t('推荐', 'Recommended'),
                                count((x) => x.recommended),
                              ],
                              [
                                t('引证', 'Citations'),
                                count((x) =>
                                  x.citationKnown === false
                                    ? null
                                    : !!x.citation,
                                ),
                              ],
                            ].map(([label, v]) => (
                              <div className="min-w-24 flex-1" key={label}>
                                <span className="tp-meta">{label}</span>
                                <strong className="text-lg tabular-nums">
                                  {v}
                                </strong>
                              </div>
                            ))}
                          </div>
                        </section>
                        <h3>{t('观察覆盖', 'Observation coverage')}</h3>
                        {matrix}
                        <p>
                          {t(
                            '分母仅含可判定样本。缺失回答单独保留。',
                            'Only known values enter each denominator. Missing answers remain visible.',
                          )}
                        </p>
                        <section className="tp-section">
                          <strong>
                            {data.run} ·{' '}
                            {ui.paused
                              ? t('模拟暂停', 'Simulated pause')
                              : t('最近观察', 'Last observation')}
                          </strong>
                          {data.observed}
                          <p>
                            {t('下次计划', 'Next scheduled')} ·{' '}
                            {ui.paused ? '—' : (data.next ?? '—')}
                          </p>
                          {port.synthetic && (
                            <div>
                              <Button
                                variant="outline"
                                size="sm"
                                onClick={() => patch({ paused: !ui.paused })}
                              >
                                {ui.paused
                                  ? t('模拟恢复', 'Simulate resume')
                                  : t('模拟暂停', 'Simulate pause')}
                              </Button>
                            </div>
                          )}
                        </section>
                      </>
                    )}
                    {ui.view === 'diagnosis' && selected && (
                      <>
                        <p>
                          {selected.provenance?.observed ?? data.observed} ·{' '}
                          {selected.mode}
                        </p>
                        {matrix}
                        <section className="tp-section">
                          <strong>{selected.gap}</strong>
                          {selected.question}
                          <blockquote>
                            {selected.answer ??
                              t('没有有效回答', 'No valid answer')}
                          </blockquote>
                          <div className="tp-actions">
                            <Button
                              variant="outline"
                              onClick={() => inspect(selected.id)}
                            >
                              {t('核对依据', 'Inspect evidence')}
                            </Button>
                            <Button onClick={() => open('decision')}>
                              {t('比较方案', 'Compare options')}
                            </Button>
                          </div>
                        </section>
                      </>
                    )}
                    {ui.view === 'decision' && (
                      <>
                        <p>
                          {data.goal} · {data.reference.version}
                        </p>
                        <h3>{data.reference.title}</h3>
                        <p>
                          {t(
                            '方案针对本期案例，不限于当前筛选范围。',
                            'Options apply to the entire case, across all filters.',
                          )}
                        </p>
                        <div className="tp-rows">
                          {data.alternatives.map((x) => (
                            <button
                              key={x.id}
                              aria-pressed={x.id === ui.option}
                              onClick={() => patch({ option: x.id })}
                            >
                              <strong>{x.name}</strong>
                              <p>{x.tradeoff}</p>
                            </button>
                          ))}
                        </div>
                        {port.review ? (
                          <section className="tp-section">
                            <p>
                              {selected?.engine} · {selected?.question}
                            </p>
                            {ui.option === 'draft' && (
                              <AsimovCenterRailSelect
                                label={t('目标渠道', 'Destination')}
                                value={channel}
                                onValueChange={choose}
                                options={[
                                  {
                                    value: 'website',
                                    label: t('官网', 'Website'),
                                  },
                                  {
                                    value: 'community',
                                    label: t('社区', 'Community'),
                                  },
                                  {
                                    value: 'editorial',
                                    label: t('媒体编辑', 'Editorial'),
                                  },
                                ]}
                              />
                            )}
                            <label>
                              {ui.option === 'draft'
                                ? t(
                                    '内部草稿，未核实内容请注明',
                                    'Internal draft — identify unverified claims',
                                  )
                                : t('核查备注', 'Review note')}
                              <textarea
                                className="block w-full border p-2"
                                rows={5}
                                maxLength={8000}
                                value={note}
                                onChange={(e) => write(e.target.value)}
                                disabled={receipt === 'saving'}
                              />
                            </label>
                            <div>
                              <Button
                                onClick={save}
                                disabled={
                                  !ui.option ||
                                  !selected ||
                                  receipt === 'saving' ||
                                  receipt === 'unknown' ||
                                  (ui.option === 'draft' && !note.trim())
                                }
                              >
                                {t('保存内部核查记录', 'Save internal review')}
                              </Button>
                            </div>
                            <p role="status">
                              {receipt === 'unknown'
                                ? t(
                                    '结果未确认。刷新查看历史，未自动重试。',
                                    'Result unknown. Refresh history. No automatic retry.',
                                  )
                                : t(
                                    '仅保存到当前任务，不发布或启动采集。',
                                    'Saved to this task only. No publication or collection.',
                                  )}
                            </p>
                          </section>
                        ) : port.synthetic ? (
                          <section className="tp-section">
                            <div>
                              <Button
                                disabled={!port.synthetic || !ui.option}
                                onClick={() =>
                                  patch({
                                    choice: ui.option,
                                    view: 'actions',
                                    file: undefined,
                                  })
                                }
                              >
                                {t(
                                  '模拟选择并查看行动',
                                  'Simulate choice and view actions',
                                )}
                              </Button>
                            </div>
                            <p>
                              {t(
                                '仅记录本次演示选择，不授权发布。',
                                'Review only. No publication authority.',
                              )}
                            </p>
                          </section>
                        ) : null}
                      </>
                    )}
                    {ui.view === 'actions' && (
                      <>
                        <h3>
                          {decision?.name ??
                            t('尚未选择方案', 'No option selected')}
                        </h3>
                        {port.review && (
                          <section className="tp-section">
                            <p>{decision?.tradeoff}</p>
                            {files.map((f) => (
                              <div key={f.id}>
                                <Button
                                  variant="outline"
                                  onClick={() => revealFile(f.id)}
                                >
                                  {f.title} · {f.version}
                                </Button>
                              </div>
                            ))}
                          </section>
                        )}
                        {port.review ? null : decision?.kind === 'draft' ? (
                          data.actions.map((x, i) => (
                            <section className="tp-section" key={x.channel}>
                              <strong>
                                {i + 1} · {x.channel} / {x.owner}
                              </strong>
                              {x.instruction}
                              <p>{x.requirement}</p>
                              {x.asset &&
                                files.some((f) => f.id === x.asset) && (
                                  <div>
                                    <Button
                                      variant="outline"
                                      onClick={() => revealFile(x.asset!)}
                                    >
                                      {t('查看修订稿', 'Open draft')}
                                    </Button>
                                  </div>
                                )}
                            </section>
                          ))
                        ) : (
                          <p>{decision?.tradeoff}</p>
                        )}
                        <div className="tp-actions">
                          <Button
                            variant="outline"
                            onClick={() => open('decision')}
                          >
                            {t('返回决策', 'Back to decision')}
                          </Button>
                          <Button onClick={() => open('reassessment')}>
                            {t('查看效果评估', 'Review outcomes')}
                          </Button>
                        </div>
                      </>
                    )}
                    {ui.view === 'reassessment' && (
                      <>
                        {data.caseStatus && <GeoCaseStatusPanel key={caseStatusRenderKey(data.caseStatus)} status={data.caseStatus} synthetic={port.synthetic} zh={zh()} onInspect={inspectCaseEvidence} />}
                        <strong>
                          {t(
                            '仅比较观察结果 · 尚无已核验的干预回执',
                            'Observations only · No verified intervention receipt',
                          )}
                        </strong>
                        <p>
                          {t(
                            '同引擎、模式与问题的可比样本',
                            'Matched engine, mode and question',
                          )}{' '}
                          · {comparable.length} / {rows.length}
                        </p>
                        {[data.previous, data.observed].map((stamp, i) => (
                          <section className="tp-section" key={stamp}>
                            <span>{stamp}</span>
                            <strong>
                              {t('品牌提及', 'Mentions')} ·{' '}
                              {comparable.length
                                ? comparable.filter((x) =>
                                    i ? x.mentioned : x.previousMention,
                                  ).length +
                                  ' / ' +
                                  comparable.length
                                : '—'}
                            </strong>
                          </section>
                        ))}
                        <p>
                          {t(
                            '仅为样本差异，无法归因于行动。',
                            'Sample differences cannot be attributed to an intervention.',
                          )}
                        </p>
                        <div className="tp-actions">
                          <Button
                            variant="outline"
                            onClick={() => open('decision')}
                          >
                            {t('复核决策', 'Revisit decision')}
                          </Button>
                          <Button onClick={() => open('dashboard')}>
                            SOP Dashboard
                          </Button>
                        </div>
                      </>
                    )}
                  </>
                )}
              </>
            )}
          </div>
        </div>
        <AsimovCenterRailFooter>
          <AsimovCenterRailSelect
            label="VIEW"
            aria-label="VIEW"
            data-testid="geo-view"
            options={views()}
            value={ui.view}
            onValueChange={(v) => open(v as View)}
          />
          <AsimovCenterRailDivider />
          <AsimovCenterRailSelect
            label={t('范围', 'Scope')}
            options={cohorts}
            value={ui.filter}
            onValueChange={(filter) =>
              patch({ filter, focus: undefined, file: undefined })
            }
          />
        </AsimovCenterRailFooter>
      </main>
      <panes.Inspector revealOnMount={false}>
        <div className="tp">
          <span className="tp-meta">{caption}</span>
          {caseEvidence && <section className="tp-section" aria-label={t('所选关联版本','Selected lineage version')}>
            <h3>{t('所选关联版本','Selected lineage version')}</h3>
            <p className="break-all">{caseEvidence.artifact_kind} · {caseEvidence.artifact_ref}</p>
            <p className="break-all">{caseEvidence.artifact_hash}</p>
            <p role="status">{t('仅有确切版本引用；未获得经授权的原文定位，不伪造 FlyFish 锚点。','Exact version reference only; an authorized original-source locator is unavailable. No FlyFish anchor inferred.')}</p>
            <Button variant="ghost" size="sm" onClick={() => patch({ caseEvidence: undefined })}>{t('返回观察','Back to observation')}</Button>
          </section>}
          <h3>
            {data.reference.title} · {data.reference.version}
          </h3>
          <blockquote>{data.reference.text}</blockquote>
          {selected && (
            <>
              <h3>
                {selected.engine} · {selected.id}
              </h3>
              <p>{selected.question}</p>
              {range && selected.answer ? (
                <blockquote>
                  {selected.answer.slice(0, range.start)}
                  <mark>{range.quote}</mark>
                  {selected.answer.slice(range.end)}
                </blockquote>
              ) : (
                <p role="status">
                  {selected.occurrence
                    ? t(
                        '位置与原文不符，不作高亮',
                        'Source mismatch. Highlight withheld.',
                      )
                    : t('没有可定位的品牌引文', 'No exact brand quote')}
                </p>
              )}
              <p>
                {selected.citation ?? t('未提供来源', 'Source unavailable')}
              </p>
              <p>{selected.gap}</p>
              {selected.provenance && (
                <details>
                  <summary>{t('核查记录', 'Verification record')}</summary>
                  <p>{selected.provenance.observed}</p>
                  <p>
                    {selected.provenance.collector} /{' '}
                    {selected.provenance.witness}
                  </p>
                  <p>
                    {t('回答', 'Answer')} SHA-256 · {selected.provenance.answer}
                  </p>
                  <p>
                    {t('独立见证', 'Independent witness')} SHA-256 ·{' '}
                    {selected.provenance.inspection}
                  </p>
                </details>
              )}
            </>
          )}
          <Button
            variant="outline"
            size="sm"
            onClick={() => panes.reveal('files')}
          >
            {t('查看交付物', 'View deliverables')}
          </Button>
        </div>
      </panes.Inspector>
      <panes.Files
        scope={scope}
        labels={{
          deliverables: t('交付物', 'Deliverables'),
          projectFiles: t('项目文件', 'Project files'),
        }}
      >
        <div className="tp tp-rail tp-scroll">
          <span className="tp-meta">{caption}</span>
          <div className="tp-rows">
            {files.map((x) => (
              <button
                key={x.id}
                aria-pressed={file?.id === x.id}
                onClick={() => patch({ file: x.id })}
              >
                {x.title} · {x.version}
              </button>
            ))}
          </div>
        </div>
      </panes.Files>
    </div>
  )
}
