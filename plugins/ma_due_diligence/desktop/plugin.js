import { createElement as h, useEffect, useMemo, useRef, useState } from 'react'
import {
  AllocationPlot, PendingComparison, ReviewSummary, useSourceInspection, Button, Input, Textarea, getTaskPanes, host, useI18n, useValue,
  PALETTE_AREA, ROUTES_AREA, SIDEBAR_NAV_AREA,
} from '@hermes/plugin-sdk'

const path = '/ma-due-diligence'
const title = ['M&A due diligence', '跨境并购尽调']
const group = { display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap' }
const stack = { display: 'grid', gap: 9, minWidth: 0, alignContent: 'start', gridTemplateColumns: 'minmax(0, 1fr)' }
const secondary = { color: 'var(--ui-text-secondary, inherit)', fontSize: 12 }
const border = '1px solid var(--ui-stroke-secondary, color-mix(in srgb,currentColor 18%,transparent))'
const header = { ...group, justifyContent: 'space-between', padding: '8px 14px', minHeight: 40 }
const block = { ...stack, paddingBlock: 14, borderTop: border }
const heading = { fontSize: 14, fontWeight: 600, lineHeight: 1.5 }
const body = { fontSize: 13, lineHeight: 1.55, overflowWrap: 'anywhere', minWidth: 0, fontVariantNumeric: 'tabular-nums' }
const selectStyle = { width: '100%', minWidth: 0, fontSize: 12, background: 'var(--ui-bg-primary, Canvas)', color: 'inherit', minHeight: 29, border, paddingInline: 6 }
const action = (label, onClick, props = {}) => h(Button, {
  variant: 'outline', size: 'sm', type: 'button', onClick, ...props,
}, label)
const section = (label, ...children) => h('section', { style: block }, h('h3', { style: heading }, label), ...children)
const field = (label, child, key) => h('label', { style: { ...stack, gap: 4 }, key }, h('span', { style: secondary }, label), child)
const short = pin => pin?.slice(-10)
const brief = text => h('p', { style: secondary }, text)
const cells = { display: 'grid', gridTemplateColumns: 'repeat(auto-fit,minmax(min(100%,154px),1fr))', gap: '10px 14px' }

function option(label, hint, active, click, key, disabled) {
  return h('button', {
    key, type: 'button', 'aria-pressed': active, disabled, onClick: click,
    style: {
      ...stack, gap: 2, textAlign: 'left', fontSize: 13, padding: '8px 9px', width: '100%',
      background: active ? 'var(--ui-control-active-background, var(--ui-bg-quaternary))' : undefined,
      cursor: disabled ? 'default' : 'pointer', borderRadius: 3,
    },
  }, h('span', { style: { fontWeight: active ? 600 : 500 } }, label),
  hint && h('span', { style: secondary }, hint))
}

function formControl(spec, value, edit, t, disabled) {
  const { id, label, choices, min, max, step, unit } = spec
  const caption = t(label) + (unit ? ' (' + t(unit) + ')' : '')
  const props = { disabled, value: value ?? '', onChange: e => edit(id, e.target.value), 'aria-label': caption }
  return field(caption, choices
    ? h('select', { ...props, style: selectStyle }, ...choices.map(([code, text]) =>
        h('option', { key: code, value: code }, t(text))))
    : h(Input, { ...props, style: { width: '100%', minWidth: 0 }, type: spec.type || 'text', min, max, step, maxLength: 350 }), id)
}

function openLink(source, t, preview) {
  return source.url && !preview && h('a', {
    href: source.url, 'data-workspace-source-link': 'true',
    target: '_blank', rel: 'noopener noreferrer', style: { textDecoration: 'underline', fontSize: 12 },
  }, t('Official source', '官方原文'))
}

const answers = [
  ['unknown', ['Unresolved', '待核实']],
  ['required', ['Required for external control', '对外转让控制权需要同意']],
  ['disputed', ['Disputed interpretation', '条款解释有争议']],
]
const ratings = [
  ['open', ['Open', '待核实']], ['high', ['High', '高']], ['medium', ['Medium', '中']], ['low', ['Low', '低']],
]
const choice = (opts, id, t) => t(opts.find(([key]) => key === id)?.[1] ?? id)

function Judgment({ review, t, inspect }) {
  const labels = [
    ['finding', ['Finding', '审阅意见']], ['rationale', ['Reason', '判断依据']],
    ['qualification', ['Qualifications', '适用条件']], ['recommendation', ['Follow-up', '后续建议']],
  ]
  const byline = review.reviewer + ' · ' + review.at
  return h('div', { style: stack, 'data-review-pin': review.pin },
    h('strong', null, choice(answers, review.answer, t), ' · ', t('Risk', '风险'), ' · ', choice(ratings, review.rating, t)),
    ...labels.map(([key, label]) => h('div', { key },
      h('span', { style: secondary }, t(label)), h('p', { style: { whiteSpace: 'pre-wrap' } }, review[key]))),
    inspect ? h('div', null, action(byline, inspect,
      { id: 'ma-review-' + review.pin, size: 'inline', variant: 'textStrong', style: { whiteSpace: 'normal', textAlign: 'left' } })) : brief(byline))
}

function ReviewEditor({ t, record, draft, change, save, disabled, historical }) {
  const pending = record.status !== 'reviewed'
  const edit = (id, value) => change({ ...draft, [id]: value })
  const labels = {
    finding: t('Finding', '审阅意见'), rationale: t('Reason for assessment', '判断依据'),
    qualification: t('Qualifications', '适用条件'), recommendation: t('Follow-up', '后续建议'),
  }
  return h('div', { style: stack },
    brief(t('Hypothetical contract exercise', '假设合同演练')),
    h('strong', null, t(record.question)),
    h(ReviewSummary, {
      proposal: h('p', null, t('Proposed', '建议意见'), ' · ', t(record.proposal)),
      judgment: record.review && h('div', { style: stack },
        h('strong', null, pending ? t('Open review', '待核实的审阅') : t('Recorded', '已记录')),
        h(Judgment, { t, review: record.review })),
      previous: record.previous && [
        h('summary', { key: 'label', style: { cursor: 'pointer' } }, t('Superseded assessment', '原有审阅已失效')),
        h('p', { key: 'reason', style: secondary }, t('Earlier evidence only. Excluded from this memo.', '仅适用于早期证据，未纳入本次备忘录。')),
        h(Judgment, { key: 'prior', t, review: record.previous })],
      status: pending && t(record.reason),
    }),
    !historical && record.can_review && h('details', { open: pending || undefined },
      h('summary', { style: { cursor: 'pointer', paddingBottom: 8 } }, t('Review this clause', '审阅此条款')),
      h('div', { style: stack },
        formControl({ id: 'answer', label: ['Written consent', '书面同意'], choices: answers }, draft.answer, edit, t, disabled),
        ...Object.entries(labels).map(([id, label]) => field(label, h(Textarea, {
          rows: id === 'finding' ? 3 : 2, disabled, maxLength: 1200,
          value: draft[id] || '', onChange: e => edit(id, e.target.value),
        }), id)),
        formControl({ id: 'rating', label: ['Risk', '风险'], choices: ratings }, draft.rating, edit, t, disabled),
        (draft.answer !== 'required' || draft.rating === 'open') &&
          brief(t('This will stay open in coverage.', '这条记录将保留在待核实事项中。')),
        h('div', null, action(t('Record review', '记录审阅'), save, {
          variant: 'default', disabled: disabled || Object.keys(labels).some(k => !draft[k]?.trim()),
        })))))
}

function Ownership({ target, t }) {
  const names = { state: t('Foreign state', '外国政府'), buyer: t('Buyer', '买方'), vehicle: t('Acquisition vehicle', '收购主体') }
  const chain = target.trace?.ownership
  if (!chain?.length) return null
  return h('div', null, brief(t('Assumed voting interests', '假设表决权结构')),
    h('p', null, names[chain[0].from], ...chain.map(link => ' → ' + (link.voting_bp / 100) + '% ' + (names[link.to] || link.to))))
}

function MaterialCoverage({ record, t }) {
  if (!record.routing) return null
  const kinds = {
    agreement: ['Agreement', '协议'], amendment: ['Amendment', '修订'], correspondence: ['Correspondence', '往来函件'],
    policy: ['Policy', '政策'], index: ['Index', '目录'],
  }
  return h('details', null,
    h('summary', { style: { cursor: 'pointer' } }, t('Material scope and routing', '材料范围与分类')),
    ...record.routing.map(item => h('div', { key: item.id, style: { paddingBlock: 5 } },
      h('p', null, item.scope === 'group' ? t('Group', '集团') : item.scope === 'named' ?
        item.entities.join(' / ') : t('Unresolved entity', '实体待核实'), ' · ', item.date),
      brief(item.inaccessible ? t('Unavailable file', '文件不可访问') : item.unreadable_pages.length ?
        t('Unreadable page ', '无法读取的页码 ') + item.unreadable_pages.join(', ') :
        item.ranked_types.map(value => t(kinds[value])).join(' / ')),
      brief(!item.selected ? t('Withheld from assessment', '不作为审阅依据') : item.section === 'transfer_conditions' ?
        t('Contracts · Consent', '合同 · 同意条款') : t('Coverage only', '仅反映覆盖情况')))))
}

function ScenarioTerms({ data, t, changesOnly = false }) {
  const base = data.comparison
  const display = (spec, val) => spec.choices ? choice(spec.choices, val, t) :
    val ? val + (spec.unit ? ' ' + t(spec.unit) : '') : '—'
  const controls = data.controls.filter(s => !changesOnly || base?.changed.includes(s.id))
  if (changesOnly && !base) return null
  return h('details', { open: changesOnly && controls.length > 0 || undefined },
    h('summary', { style: { cursor: 'pointer', fontWeight: 600, paddingBottom: 5 } },
      changesOnly ? t('Changes from saved scenario', '相对已保存情景的变化') + ' · ' + short(base.from_pin)
        : t('Scenario assumptions', '情景假设')),
    ...controls.map(spec => h('div', { key: spec.id, style: { ...group, justifyContent: 'space-between', paddingBlock: 2 } },
      h('span', { style: secondary }, t(spec.label)),
      h('span', null, changesOnly && display(spec, base.terms[spec.id]) + ' → ', display(spec, data.terms[spec.id])))),
    !controls.length && brief(t('Same inputs. Check the latest reviews.', '输入未变。请核实最新审阅。')))
}

function TermsTable({ active, data, t }) {
  const saved = data.comparison?.targets[active.id]
  const baseline = saved?.identity === active.identity ? saved : undefined
  const cell = { paddingBlock: 6, paddingInlineEnd: 8, textAlign: 'right', borderBottom: border, verticalAlign: 'top' }
  const line = (key, label, before, now, title = false) => {
    const tag = title ? 'th' : 'td'
    return h('tr', { key },
      h('th', { scope: title ? 'col' : 'row', style: { ...cell, textAlign: 'left', fontWeight: title ? 600 : 400 } }, label),
      baseline && h(tag, { style: cell }, before),
      h(tag, { style: { ...cell, fontWeight: title || (baseline && now !== before) ? 600 : 400 } }, now))
  }
  const finance = active.finance
  return h('div', { style: stack },
    data.comparison && !baseline && brief(t('New in this comparison.', '本次比较新增的候选企业。')),
    h('table', { style: { width: '100%', tableLayout: 'fixed' }, 'aria-label': t('Scenario comparison', '情景对照') },
      h('thead', null, line('title', active.id, t('Baseline', '基准情景'), data.historical ? t('Saved', '已保存') : t('Current', '当前情景'), true)),
      h('tbody', null,
        ...active.rows.map(row => line(row.id, t(row.title), t(baseline?.rows[row.id] || '—'), t(row.status))),
        ...finance.lines.map(([label, value], i) => line('money' + i, t(label), t(baseline?.finance.lines[i]?.[1] ?? '—'), t(value))))),
    brief(t(finance.note)))
}

function Comparison({ data, select, t, current }) {
  return h('div', { style: { ...stack, gap: 0 } },
    ...data.targets.map(item => h('button', {
      type: 'button', key: item.id, onClick: () => select(item.id),
      'aria-pressed': item.id === current, style: {
        ...group, padding: '10px 6px', borderBottom: border, cursor: 'pointer',
        textAlign: 'left', justifyContent: 'space-between', gap: 4,
        background: item.id === current ? 'var(--ui-control-active-background)' : undefined,
      },
    }, h('span', { style: { flex: '1 1 155px', fontWeight: 600 } }, item.name),
    h('span', { style: { flex: '1 1 130px' } }, item.finance.consideration),
    h('span', { style: { flex: '1 1 140px' } }, t(item.verdict)))),
    brief(t('Illustrative consideration in each reporting currency. No FX ranking.', '对价按各自报告币种估算，未进行汇率折算排名。')))
}

function MemoReference({ pin, t }) {
  const [status, setStatus] = useState('')
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(pin)
      setStatus('copied')
    } catch {
      setStatus('manual')
    }
  }
  return h('div', { style: group },
    action(t('Copy reference for Chat', '复制引用到对话'), copy, { size: 'sm' }),
    h('span', { role: 'status', style: secondary },
      status === 'copied' ? t('Copied. Paste in this Workspace’s Chat.', '已复制，请粘贴到本工作区的对话中。')
        : status === 'manual' ? t('Select the reference above to copy it.', '请选择上面的引用并复制。')
        : t('Copies the memo ID only.', '仅复制备忘录编号。')))
}

function DecisionInspector({ active, condition, pick, t, dirty }) {
  const choices = active.rows.map(row => [row.id, row.title])
  const sources = condition.sources.map(id => active.sources.find(item => item.id === id))
  const next = active.questions.find(q => q.sources?.some(ref => condition.sources.includes(ref))) || active.questions[0]
  return h('div', { style: stack },
    formControl({ id: 'condition', label: ['Condition', '适用条件'], choices }, condition.id, (_, id) => pick(id), t, false),
    dirty && h('strong', { role: 'status' }, t('Previous result. Compare to refresh.', '当前为上次结果，请比较以更新。')),
    h('strong', null, t(condition.status)),
    h('p', null, t(condition.detail)),
    condition.id === 'funds' && brief(t(active.finance.note)),
    next && section(t('What to verify next', '优先核实'), h('p', null, t(next.text)), brief(t(next.reason))),
    brief(t('Source versions', '来源版本')),
    ...sources.map(source => h('div', { key: source.id, style: { ...stack, gap: 2 } },
      h('p', null, t(source.title) + ' · ' + source.date), brief(source.version || t(source.locator)))))
}

function FundingPlot({ finance, baseline, t }) {
  const label = t('New equity horizontally, cash vertically, both from 0 to 100 percent', '横轴为新增权益，纵轴为现金，范围均为 0 至 100%')
  const grid = { display: 'grid', gridTemplateColumns: 'max-content minmax(0, 360px)', gap: 6, padding: '9px 12px 2px 0' }
  return h('div', { style: { ...secondary, ...grid } },
    h('span', { 'aria-hidden': true }, '100%'),
    h('div', { style: { ...stack, gap: 5 } },
      h(AllocationPlot, { label, vertices: finance.vertices, x: finance.equity_bp, y: finance.cash_bp,
        baseline: baseline && [baseline.equity_bp, baseline.cash_bp] }),
      h('div', { style: { ...group, justifyContent: 'space-between' }, 'aria-hidden': true },
        h('span', null, '0'), h('span', null, '100%'))))
}

export function Diligence({ request, preview = false }) {
  const { locale } = useI18n()
  const zh = locale.startsWith('zh')
  const t = (en, cn) => Array.isArray(en) ? en[zh ? 1 : 0] : (zh && cn ? cn : en)
  const panes = getTaskPanes()
  const { narrow } = useValue(host.state.viewport)
  const [data, show] = useState(null)
  const [draft, setDraft] = useState({})
  const [notes, setNotes] = useState({})
  const [why, reason] = useState('')
  const [selected, choose] = useState('')
  const [view, setView] = useState('review')
  const [sourceId, focus] = useState(null)
  const [conditionId, chooseCondition] = useState('filing')
  const [previous, remember] = useState('review')
  const [busy, wait] = useState(false)
  const [error, fail] = useState('')
  const [notice, tell] = useState('')
  const generation = useRef(0)
  const scroll = useRef(null)
  const positions = useRef({})
  const frame = useRef(0)
  const retry = useRef(null)
  const active = data?.targets.find(item => item.id === selected) || data?.targets[0]
  const inspection = useSourceInspection(data?.basis || '', () => scroll.current)
  const record = active?.contract
  const condition = active?.rows.find(row => row.id === conditionId) || active?.rows[0]
  const designing = view === 'design' || (view === 'original' && previous === 'design')
  const selectedSource = sourceId || (designing ? condition?.sources[0] : record?.source)
  const matches = active?.sources.filter(item => item.id === selectedSource)
  const source = matches?.length === 1 ? matches[0] : null
  const historical = !!data?.historical
  const dirty = !!data && Object.keys(draft).some(k => draft[k] !== data.terms[k])
  const reviewKey = record && [active.id, record.basis, record.review?.at, locale].join('/')
  const note = notes[reviewKey] || (record && {
    answer: record.review?.answer || 'unknown', rating: record.review?.rating || 'open', finding: record.review?.finding || t(record.proposal),
    rationale: record.review?.rationale || '', qualification: record.review?.qualification || '',
    recommendation: record.review?.recommendation || '',
  })
  const disabled = busy || dirty || historical
  const change = (id, value) => { setDraft({ ...draft, [id]: value }); tell(''); fail('') }
  const showCanvas = () => panes?.reveal('canvas')
  const position = (id, tab) => tab === 'memo' ? 'memo' : [id, tab].join('/')
  const switchView = (next, id = active?.id, reset = false) => {
    if (next !== 'original') inspection.discard()
    if (reset) positions.current = {}
    else if (scroll.current) positions.current[position(active?.id, view)] = scroll.current.scrollTop
    if (next === 'design' && view !== 'original') focus(null)
    setView(next)
    showCanvas()
    cancelAnimationFrame(frame.current)
    frame.current = requestAnimationFrame(() => {
      if (!scroll.current) return
      scroll.current.scrollTop = positions.current[position(id, next)] || 0
      scroll.current.focus({ preventScroll: true })
    })
  }
  const select = id => {
    choose(id)
    focus(null)
    switchView(view === 'original' ? 'review' : view, id)
  }
  const inspect = (id, entity = active.id) => {
    const links = data.targets.find(item => item.id === entity)?.sources.filter(item => item.id === id)
    if (links?.length !== 1) {
      fail(t('Source unavailable or ambiguous.', '来源不可用或无法唯一确定。'))
      return
    }
    inspection.open(links[0].pin, () => {
      if (view !== 'original') remember(view)
      choose(entity)
      if (view === 'design' && !condition?.sources.includes(id)) {
        const linked = active.rows.find(row => row.sources.includes(id))
        if (linked) chooseCondition(linked.id)
      }
      focus(id)
      switchView('original', entity)
    })
  }
  const back = () => inspection.restore(() => {
    cancelAnimationFrame(frame.current)
    setView(previous)
    showCanvas()
  })
  async function run(action, fields = {}, repeat) {
    const rev = ++generation.current
    wait(true); fail(''); tell('')
    const command = repeat || { action, ...fields,
      ...(data?.comparison && ['review','evaluate','save'].includes(action) ? { against: data.comparison.from_pin } : {}),
      ...(data && action !== 'open' ? { basis: data.basis } : {}),
      ...(action === 'review' || action === 'save' ? { request_id: crypto.randomUUID() } : {}) }
    retry.current = command
    try {
      const next = await request(command)
      if (rev !== generation.current) return
      if (!next || !Array.isArray(next.targets)) throw Error('missing result')
      show(next); setDraft(next.terms)
      const id = next.targets.find(item => item.id === next.selected)?.id ||
        next.targets.find(item => item.id === selected)?.id || next.targets[0]?.id
      choose(id)
      if (['reopen','open','evaluate','resume'].includes(action)) focus(null)
      if (action === 'reopen' || action === 'save') {
        reason(next.memo.rationale)
        switchView('memo', id, true)
      } else if (action === 'resume' || action === 'open') {
        reason(''); switchView('review', id, true)
      } else if (action === 'review') tell(t('Review recorded', '已记录审阅'))
      else if (action === 'evaluate') {
        tell(t('Comparison updated', '已更新比较'))
        switchView(view === 'design' ? view : 'review', id)
      }
    } catch (e) {
      if (rev !== generation.current) return
      const denied = [401, 403].includes(e.status)
      if (e.status === 409) retry.current = null
      if (denied) { show(null); setDraft({}); setNotes({}); reason(''); retry.current = null }
      fail(denied ? t('Sign in to an authorized Workspace.', '请登录已获授权的工作区。')
        : e.status === 409 ? t('The evidence changed. Reopen the latest review before saving.', '证据已变化，请重新打开最新审阅后保存。')
        : e.status === 422 ? t('Check the dates, figures and required fields.', '请检查日期、数字和必填项。')
        : t('The review could not be loaded. Retry to recover the same request.', '暂时无法加载，重试可恢复本次请求。'))
    } finally { if (rev === generation.current) wait(false) }
  }
  useEffect(() => {
    run('open')
    return () => { generation.current++; cancelAnimationFrame(frame.current) }
  }, [request])
  const alert = error && h('div', { role: 'alert', style: { ...group, padding: 12 } }, error,
    !retry.current && dirty ? action(t('Edit assumptions', '编辑假设'), () => panes?.reveal('sidebar'))
      : action(retry.current ? t('Retry', '重试') : t('Reopen', '重新打开'), () => run(retry.current?.action || 'open', {}, retry.current), { disabled: busy }))
  if (!data || !panes) return h('div', { style: { ...body, padding: 18 }, role: 'status' },
    !panes ? t('Task panes unavailable', '当前环境无任务面板') : alert || t('Opening diligence…', '正在打开尽调…'))
  const control = spec => formControl(spec, draft[spec.id], change, t, busy || historical)
  const evaluate = () => {
    // Percent inputs have two decimal places. Keep a precise integer sum in the feedback.
    if (Math.round(Number(draft.cash) * 100) + Math.round(Number(draft.equity) * 100) > 10000) {
      retry.current = null
      fail(t('New equity and buyer cash cannot exceed 100% together.', '新增权益与买方现金之和不能超过 100%。'))
      panes.reveal('canvas')
      return
    }
    if (draft.pre && draft.votes && Number(draft.pre) >= Number(draft.votes)) {
      retry.current = null
      fail(t('Votes after the purchase must exceed votes before it.', '收购后表决权应高于收购前。'))
      panes.reveal('canvas')
      return
    }
    return run('evaluate', { terms: draft, selected: active?.id })
  }
  const inputs = area => data.controls.filter(spec => spec.area === area).map(control)
  const companies = section(t('Companies', '候选企业') + ' · ' + data.targets.length,
    ...data.targets.map(item => option(item.name, item.country + ' · ' + item.revenue, active?.id === item.id, () => select(item.id), item.id, busy)),
    !active && brief(t('No matches in this public sample.', '公开样本中无匹配结果。')))
  const rail = h(panes.Rail, { title: t(title) },
    h('div', { style: { ...stack, ...body, padding: 12 } },
      preview && h('strong', null, t('Simulation · sample data', '模拟预览 · 示例数据')),
      designing && active ? h('div', { style: stack, key: 'design' },
        h('h2', { style: heading }, t('Transaction assumptions', '交易假设')),
        brief(active.name),
        ...inputs('deal'),
        section(t('Funding', '融资'), ...inputs('funding')),
        section(t('Contract evidence', '合同依据'), ...inputs('evidence')),
        narrow && !historical && action(t('Compare', '比较'), evaluate, { variant: 'default', disabled: busy }),
        companies) : h('div', { style: stack, key: 'search' },
        ...inputs('mandate'),
        !historical && h('div', null, action(t('Find companies', '查找企业'), evaluate, { disabled: busy, variant: 'secondary' })),
        companies),
      section(t('Recent reviews', '最近审阅'),
        !data.history.length && brief(t('Saved memos appear here.', '已保存的备忘录将在此显示。')),
        ...data.history.map(row => option(row.label, row.at.slice(0, 16).replace('T', ' ') + ' UTC · ' + short(row.pin),
          data.pin === row.pin, () => run('reopen', { pin: row.pin }), row.pin, busy || dirty))),
      historical && action(t('New comparison', '新建比较'), () => run('open'), { disabled: busy })))
  if (!active) return h('div', { style: { ...body, padding: 24 } }, rail, alert,
    h('h2', { style: heading }, t('No matching companies', '未找到匹配企业')),
    brief(t('Change the geography or search term to explore the sample.', '请更改地区或关键词以检索样本。')),
    action(t('Show all', '查看全部'), () => run('evaluate', {
      terms: { ...draft, search: '', region: 'all', ...('focus' in draft ? { focus: 'any' } : {}) },
    }), { disabled: busy }))
  if (!source) return h('div', { style: { ...body, padding: 24 } }, rail,
    h('p', { role: 'alert' }, t('Source unavailable or ambiguous.', '来源不可用或无法唯一确定。')),
    action(t('Review', '审阅'), () => select(active.id)))
  const sourceList = active.sources.map(item => option(t(item.title), t(item.locator), item.id === source.id,
    () => inspect(item.id), item.id, busy))
  const inspector = h(panes.Inspector, { revealOnMount: !narrow },
    h('div', { style: { ...stack, ...body } },
      h('h2', { style: heading }, designing ? t('Conditions and evidence', '条件与证据') : t('Review and references', '审阅记录与参考材料')),
      h('p', null, active.name),
      designing && h(DecisionInspector, {
        active, condition, t, dirty, pick: id => { chooseCondition(id); focus(null) },
      }),
      (!designing || !condition.sources.includes(source.id)) && brief(t(source.title) + ' · ' + source.date),
      h('div', { style: group },
        action(t('View original', '查看原文'), () => inspect(source.id)), openLink(source, t, preview)),
      !designing && h('div', { style: block }, h(ReviewEditor, {
        key: reviewKey, draft: note, change: value => setNotes({ ...notes, [reviewKey]: value }),
        record, t, disabled, historical,
        save: () => run('review', { terms: data.terms, selected: active.id, review: note, evidence: record.basis }),
      })),
      section(t('Reference material', '参考材料'), ...sourceList),
      h('details', null, h('summary', null, t('Assurance scope', '验证范围')), brief(t(data.assurance)))))
  const review = h('div', { style: stack },
    h('h2', { style: { fontSize: 18, fontWeight: 600 } }, active.name),
    brief(active.identity + ' · ' + active.period + ' · ' + t(active.sector)),
    h('div', { style: group },
      h('strong', null, t(active.verdict)),
      action(record.can_review ? t('Review this clause', '审阅此条款') : t('Check missing evidence', '查看证据缺口'), () => { focus(record.source); panes.reveal('inspector') })),
    h('p', null, t(active.summary)),
    h(Ownership, { target: active, t }),
    record.status === 'stale' && h('div', { role: 'status', style: stack },
      h('strong', null, t('Review reopened', '需重新审阅')), brief(t(record.reason))),
    section(t('What to verify next', '优先核实'),
      ...active.questions.map((q, i) => h('div', { key: i, style: { ...stack, gap: 2 } },
        h('p', null, q.mandatory === false && t('Next · ', '后续 · '), t(q.text)), brief(t(q.reason))))),
    section(t('Screening', '投资筛查'),
      ...active.rows.map(row => h('div', { key: row.id, style: { ...stack, gap: 4, paddingBottom: 6 } },
        h('div', { style: { ...group, justifyContent: 'space-between' } },
          h('strong', null, t(row.title)), h('span', null, t(row.status))),
        h('p', null, t(row.detail)),
        h('div', { style: group }, ...row.sources.map(id => action(t(active.sources.find(x => x.id === id).title),
          () => inspect(id), { id: 'ma-row-' + row.id + '-' + id, key: id, variant: 'textStrong', size: 'inline', style: { whiteSpace: 'normal', textAlign: 'left' } })))))),
    section(t('Public financial evidence', '公开财务证据'),
      ...active.facts.map(f => h('div', { key: f.id, style: { ...group, justifyContent: 'space-between' } },
        t(f.label), action(f.value, () => inspect(f.source), { id: 'ma-fact-' + f.id, size: 'inline', variant: 'textStrong' })))),
    section(t('Contract coverage', '合同覆盖情况'), h('p', null, t(record.question)), brief(t(record.reason)),
      h(MaterialCoverage, { record, t }), brief(t(active.coverage))),
    brief(t(data.limits)))
  const original = h('article', { style: stack },
    h('div', { style: group },
      action(t('Back to selection', '返回所选内容'), back),
      openLink(source, t, preview)),
    h('h2', { style: heading }, t(source.title)),
    brief(t(source.authority) + ' · ' + source.date + ' · ' + active.name),
    ...source.spans.map((span, i) => h('div', { key: i, style: block },
      h('strong', null, t(span.locator)),
      h('blockquote', { style: { whiteSpace: 'pre-wrap', fontSize: 15 } },
        h('mark', { style: { color: 'inherit', background: 'color-mix(in srgb, var(--ui-text-primary, currentColor) 12%, transparent)' } }, span.text)))),
    h('details', null, h('summary', null, t('Version and location', '查看版本与定位凭据')),
      brief(t(source.locator)), source.version && brief(source.version), brief(source.pin), brief(t(source.note)),
      source.upstream && brief('SHA-256 · ' + source.upstream.sha256)))
  const finance = active.finance
  const saved = data.comparison?.targets[active.id]
  const baseline = saved?.identity === active.identity ? saved.finance : undefined
  const model = h('div', { style: stack },
    h('div', { style: { ...group, justifyContent: 'space-between' } },
      h('h2', { style: heading }, t('Decision design', '决策推演') + ' · ' + active.name),
      action(t('Transaction assumptions', '交易假设'), () => panes.reveal('sidebar'), { size: 'sm' })),
    h('p', null, data.terms.thesis),
    h(Ownership, { target: active, t }),
    brief(t(data.assumptions)),
    dirty && brief(t('Compare to refresh funding and conditions.', '请比较以更新融资与条件。')),
    !dirty && h('div', { style: stack },
      h(ScenarioTerms, { data, t, changesOnly: true }),
      section(t('Comparison', '候选方案比较'), h(Comparison, { data, current: active.id, select, t })),
      section(t('Funding mix', '资金构成'),
        h('div', { style: { ...cells, gridTemplateColumns: 'repeat(auto-fit, minmax(min(100%,220px),1fr))', alignItems: 'center' } },
          h(FundingPlot, { finance, baseline, t }),
          h('div', { style: stack },
            h('strong', null, '● ', t('New equity', '新增权益'), ' ', data.terms.equity, '% · ', t('Cash', '现金'), ' ', data.terms.cash, '%'),
            baseline && h('div', null, '□ ', t('Baseline', '基准情景'), ' · ', baseline.equity_bp / 100, '% / ', baseline.cash_bp / 100, '%'),
            brief(t(finance.slice)),
            finance.accepted !== undefined && action(finance.accepted ? t('Equity floor met', '符合权益下限') : t('Below the equity floor', '低于权益下限'),
              () => inspect('mandate'), { variant: 'textStrong', size: 'inline' })))),
      section(t('Financial and regulatory comparison', '财务与监管比较'),
        h(TermsTable, { active, data, t }),
        !data.comparison && brief(t('Save a memo and continue from it to compare two scenarios.', '保存备忘录后，基于该版本继续推演即可对照两个情景。'))),
      section(t('Conditions and open items', '适用条件与待核实事项'),
        ...active.rows.map(row => h('div', { key: row.id },
          action(t(row.title), () => inspect(row.sources[0]), { id: 'ma-design-' + row.id, variant: 'textStrong', size: 'inline' }),
          ' · ', t(row.status), h('p', null, t(row.detail))))),
      brief(t(data.assurance)), brief(t(data.limits))))
  const memo = h('article', { style: stack },
    h('h2', { style: { fontSize: 18, fontWeight: 600 } }, t('Comparative investment memo', '投资比较备忘录')),
    historical && brief(data.memo.at + ' · ' + data.pin),
    historical && !preview && h(MemoReference, { key: data.pin, pin: data.pin, t }),
    historical && data.memo.scenario && h('details', null,
      h('summary', { style: { cursor: 'pointer' } }, t('Scenario and sources', '情景与来源')),
      brief(t('Scenario', '情景') + ' · ' + data.memo.scenario),
      brief(t('Source pack', '来源包') + ' · ' + data.pack),
      brief(t('Rule plan', '规则方案') + ' · ' + data.plan)),
    h('p', null, data.terms.thesis),
    brief(t(data.assumptions)),
    h(ScenarioTerms, { data, t }),
    h(ScenarioTerms, { data, t, changesOnly: true }),
    h(Comparison, { data, current: active.id, select, t }),
    ...data.targets.map(item => {
      const finding = historical ? data.memo.findings.find(f => f.entity === item.id)?.review
        : item.contract.status === 'reviewed' ? item.contract.review : null
      return h('section', { key: item.id, style: block, 'data-memo-entity': item.id },
        h('h3', { style: heading }, item.name + ' · ' + item.period),
        brief(item.identity), h(Ownership, { target: item, t }),
        h('p', null, t(item.summary)),
        ...item.facts.map(f => h('div', { key: f.id }, t(f.label), ' · ',
          action(f.value, () => inspect(f.source, item.id), { id: 'ma-fact-' + item.id + '-' + f.id, variant: 'textStrong', size: 'inline' }))),
        h('details', null,
          h('summary', { style: { cursor: 'pointer' } }, t('Financial and regulatory comparison', '财务与监管比较')),
          h(TermsTable, { active: item, data, t })),
        ...item.rows.map(row => h('p', { key: row.id },
          action(t(row.title), () => inspect(row.sources[0], item.id), { id: 'ma-row-' + item.id + '-' + row.id, variant: 'textStrong', size: 'inline' }),
          ' · ', h('strong', null, t(row.status)), ' · ', t(row.detail))),
        finding && h('div', { style: stack },
          h('strong', null, t('Reviewed finding · hypothetical', '已审阅结论 · 假设材料')),
          h(Judgment, { t, review: finding, inspect: () => inspect(item.contract.source, item.id) })),
        h('strong', null, t('Coverage and open questions', '覆盖情况与待核实事项')),
        !finding && h('div', null,
          h('p', null, t('Proposed', '建议意见'), ' · ', t(item.contract.proposal)),
          action(t(item.contract.reason), () => inspect(item.contract.source, item.id),
            { size: 'inline', variant: 'textStrong', style: { whiteSpace: 'normal', textAlign: 'left' } })),
        ...item.questions.map((q, i) => h('p', { key: i }, t(q.text))),
        brief(t(item.coverage)))
    }),
    brief(t(data.limits)), brief(t(data.assurance)),
    field(t('Reason for this scenario', '情景选择理由'), h(Textarea, {
      maxLength: 1200, rows: 3, value: why, disabled: historical || busy, onChange: e => reason(e.target.value),
    })))
  const pages = { review, original, design: model, memo }
  const labels = { review: t('Review', '审阅'), original: t('Original', '原文'), design: t('Decision design', '决策推演'), memo: t('Memo', '备忘录') }
  return h('div', { style: { ...body, height: '100%', minHeight: 0, display: 'flex', flexDirection: 'column' }, 'data-testid': 'ma-diligence' },
    rail, inspector,
    h('div', { style: header },
      h('nav', { 'aria-label': t('Review views', '审阅视图'), 'data-line-tab-list': 'true', style: { ...group, gap: 15, '--line-tab-underline-height': '3px' } }, ...['review', 'original'].map(key =>
        h('button', { key, type: 'button', 'aria-current': view === key, style: { cursor: 'pointer', fontWeight: 500, borderRadius: 0 },
          onClick: () => key === 'original' ? inspect(source.id) : switchView(key) }, h('span', { 'data-slot': 'line-tab-label',
            style: { display: 'block', paddingBlock: 5, boxShadow: view === key && window.hermesDesktop ? 'inset 0 -3px var(--primary)' : 'none' } }, labels[key])))),
      h('strong', { style: { ...secondary, overflowWrap: 'anywhere' } }, active.id + ' · ' + t(historical ? ['Saved scenario', '已保存情景'] : ['Hypothetical', '假设交易']))),
    alert,
    h(PendingComparison, { pending: dirty }, h('div', { style: header }, t('Edits pending. Displayed results use the previous inputs.', '更改待比较，当前显示的是上次结果。'),
      view !== 'design' && action(t('Compare', '比较'), evaluate, { disabled: busy }))),
    h('main', { tabIndex: -1, ref: scroll, onKeyDown: e => { if (e.key === 'Escape' && view === 'original') { e.stopPropagation(); back() } },
      style: { flex: '1 1 auto', overflowY: 'auto', minHeight: 0, padding: '10px 18px 20px' } },
    h('div', { style: { width: '100%', maxWidth: 910, margin: 'auto' } }, pages[view])),
    h('footer', { style: { ...header, borderTop: border, paddingBlock: 6 } },
      h('div', { style: group },
        ...['design','memo'].map(key => action(labels[key], () => switchView(key),
          { key, 'aria-pressed': view === key, variant: view === key ? 'secondary' : 'ghost' })),
        action(t('Inspector', '审阅记录'), () => panes.reveal('inspector'), { variant: 'text' })),
      h('span', { style: secondary, role: 'status' }, busy ? t('Working…', '处理中…') : notice),
      view === 'design' && !historical && h('div', { style: group },
        action(t('Reset', '重置'), () => { setDraft(data.terms); fail(''); tell('') }, { disabled: busy || !dirty }),
        action(t('Compare', '比较'), evaluate, { variant: 'default', disabled: busy || !dirty })),
      view === 'memo' && !historical && action(t('Save memo', '保存备忘录'), () =>
        run('save', { terms: data.terms, selected: active.id, rationale: why }), { variant: 'default', disabled: disabled || !why.trim() }),
      historical && action(t('Continue', '继续推演'), () => run('resume', { pin: data.pin }), { disabled: busy })))
}

// A browser registration receives an inventory-bound REST door. In Electron
// use the selected signed Workspace even while Chat runs on a local profile.
function requestFor(ctx, connection) {
  let bound
  return async command => {
    try {
      const desktop = window.hermesDesktop
      if (!desktop) return await ctx.rest('/v1', { method: 'POST', body: command })
      const registry = await desktop.connections.list()
      const registered = registry.connections.filter(s => s.transport === 'semantier-workspace-http')
      const source = registered.find(s => s.id === connection)
        || registered.find(s => s.id === registry.primary)
        || (registered.length === 1 && registered[0])
      if (!source?.url) throw Object.assign(Error(), { status: 401 })
      const origin = new URL(source.url).origin
      const identity = await desktop.workspace.identity(origin)
      const scope = { userId: identity.user?.user_id, workspaceId: identity.workspace?.id, organizationId: identity.organization_id }
      const owner = JSON.stringify([origin, scope])
      if (!identity.authenticated || (bound && bound !== owner)) throw Object.assign(Error(), { status: 403 })
      bound = owner
      return await desktop.workspace.maDueDiligence(origin, scope, command)
    } catch (error) {
      const message = String(error?.message || '')
      const status = /scope has ended|workspace changed|AUTHENTICATED_SCOPE/.test(message)
        ? 403 : error?.status || error?.statusCode || Number(message.match(/failed \((\d{3})\)/)?.[1])
      throw Object.assign(Error(), { status })
    }
  }
}

function Application({ ctx }) {
  const connection = useValue(host.state.connectionId)
  const profile = useValue(host.state.profile)
  const [revision, refresh] = useState(0)
  useEffect(() => window.hermesDesktop?.workspace?.onIdentityChanged?.(() => refresh(n => n + 1)), [])
  const session = JSON.stringify([connection, profile, revision])
  const request = useMemo(() => requestFor(ctx, connection), [ctx, session])
  return h(Diligence, { request, key: session })
}

export default {
  id: 'ma_due_diligence',
  name: 'M&A due diligence',
  description: 'Explore acquisition terms and review evidence in a signed Semantier development Workspace.',
  defaultEnabled: true,
  register(ctx) {
    ctx.i18n.register({ en: { title: title[0] }, zh: { title: title[1] } })
    ctx.registerMany([{ id: 'page', area: ROUTES_AREA, data: { path }, render: () => h(Application, { ctx }) }])
    const labels = () => ctx.registerMany([
      { id: 'nav', area: SIDEBAR_NAV_AREA, data: { icon: 'law', label: ctx.i18n.t('title'), path } },
      { id: 'open', area: PALETTE_AREA, data: { id: 'ma_due_diligence.open', label: ctx.i18n.t('title'),
        keywords: ['investment', 'acquisition', 'diligence', '并购'], run: () => host.navigate(path) } },
    ])
    let dispose = labels()
    ctx.i18n.onLocaleChange(() => { dispose(); dispose = labels() })
  },
}
