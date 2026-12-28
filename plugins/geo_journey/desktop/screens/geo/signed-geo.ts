import { z } from 'zod'
import { sha256Hex } from '@/lib/sha256'
import type { GeoPort, Observation } from './contract'
import { absentCaseStatus } from './case-status-projection'

const digest = z.string().regex(/^[a-f0-9]{64}$/)
const scope = z.object({
  actor_id: z.string(),
  organization_id: z.string(),
  workspace_id: z.string(),
})
const binding = z.object({
  logical_project_id: z.string(),
  session_ref: z.string().min(1),
  revision: z.number().int().positive(),
  project_binding_revision: z.number().int().positive(),
})
const entry = z.object({ binding, label: z.string(), version: digest })
const receipt = z.object({
  question: z
    .object({
      platform: z.string(),
      query: z.string(),
      cohort: z.enum(['brand', 'intent']),
      alias: z.string().min(1),
      positioning: z.string().min(1),
      sha256: digest,
    })
    .nullish(),
  platform: z.string(),
  query: z.string(),
  answer: z.string().min(1),
  answer_sha256: digest,
  observation_sha256: digest,
  inspection_sha256: digest,
  collector_sha256: digest,
  status: z.enum(['complete', 'partial']),
  observed_at: z.string().datetime({ offset: true }),
  tool_call_id: z.string().min(1),
  inspection_call_id: z.string().min(1),
  citation_status: z.string().nullable(),
  citations: z.array(
    z.object({
      title: z.string().nullish(),
      url: z.string().nullish(),
      classification: z.string(),
      locator: z.string().nullish(),
    }),
  ),
  model_label: z.string().nullish(),
  search_mode: z.string().nullish(),
})
const catalog = z.object({ scope, cases: z.array(entry) })
const review = z.object({
  version: digest,
  selected: digest,
  decision: z.enum(['draft', 'observe', 'gather']),
  channel: z.enum(['website', 'community', 'editorial']).nullable(),
  documents: z.array(
    z.object({ kind: z.enum(['report', 'draft']), sha256: digest }),
  ),
})
const packet = z.object({
  scope,
  binding,
  version: digest,
  observations: z.array(receipt).min(1),
  reviews: z.array(review).default([]),
})
type Capture = {
  key: string
  project: { logical_project_id: string; binding_revision: number }
  isCurrent: () => boolean
}
type Read = (path: string, init: RequestInit) => Promise<Response>
export async function loadSignedGeo(
  capture: Capture,
  signedScope: string,
  signal: AbortSignal,
  zh: boolean,
  request: Read = fetch,
): Promise<GeoPort> {
  const t = (cn: string, en: string) => (zh ? cn : en)
  const project = capture.project.logical_project_id
  const revision = capture.project.binding_revision
  const checkOwner = (s: z.infer<typeof scope>) => {
    if (
      !capture.isCurrent() ||
      JSON.stringify([s.actor_id, s.workspace_id, s.organization_id]) !==
        signedScope
    )
      throw Error('GEO_SCOPE_CHANGED')
  }
  const check = (s: z.infer<typeof scope>, b: z.infer<typeof binding>) => {
    checkOwner(s)
    if (
      b.logical_project_id !== project ||
      b.project_binding_revision !== revision
    )
      throw Error('GEO_SCOPE_CHANGED')
  }
  const read = async (
    path: string,
    params: Record<string, string>,
    abort: AbortSignal,
    body?: unknown,
  ) => {
    if (!capture.isCurrent()) throw Error('GEO_SCOPE_CHANGED')
    const response = await request(
      '/api/semantier-proxy/api/plugins/geo_journey/v1/' +
        (body ? 'geo.review/' : 'geo.read/') +
        path +
        '?' +
        new URLSearchParams({ project, revision: String(revision), ...params }),
      {
        method: body ? 'POST' : 'GET',
        ...(body
          ? {
              headers: {
                'content-type': 'application/json',
                'x-semantier-csrf': '1',
              },
              body: JSON.stringify(body),
            }
          : {}),
        credentials: 'same-origin',
        cache: 'no-store',
        signal: abort,
        redirect: 'error',
      },
    )
    if (!response.ok) throw Error('GEO_UNAVAILABLE')
    const data = await response.json()
    abort.throwIfAborted()
    if (!capture.isCurrent()) throw Error('GEO_SCOPE_CHANGED')
    return data
  }
  const c = catalog.parse(await read('cases', {}, signal))
  checkOwner(c.scope)
  const cases = c.cases.map(({ binding: b, version, label }) => {
    check(c.scope, b)
    return {
      id: b.session_ref,
      task: b.session_ref,
      project,
      version,
      label: label + ' · ' + b.session_ref,
    }
  })
  const port: GeoPort = {
    scope: JSON.stringify([signedScope, capture.key]),
    synthetic: false,
    cases,
    async review(id, input, abort) {
      const expected = c.cases.find((x) => x.binding.session_ref === id)
      if (!expected) throw Error('GEO_CASE_UNAVAILABLE')
      const result = review.parse(
        await read(
          'reviews',
          { session: id, task_revision: String(expected.binding.revision) },
          abort,
          { ...input, version: expected.version },
        ),
      )
      if (
        result.version !== expected.version ||
        result.selected !== input.selected ||
        result.decision !== input.decision ||
        result.channel !== input.channel
      )
        throw Error('GEO_REVIEW_CHANGED')
      const updated = await port.read(id, abort)
      if (
        !result.documents.every((d) =>
          updated.files.some((f) => f.id === d.sha256),
        )
      )
        throw Error('GEO_REVIEW_UNCONFIRMED')
      return updated
    },
    async read(id, abort) {
      const index = cases.findIndex((x) => x.id === id)
      if (index < 0) throw Error('GEO_CASE_UNAVAILABLE')
      const expected = c.cases[index]
      const response = packet.parse(
        await read(
          'observations',
          { session: id, task_revision: String(expected.binding.revision) },
          abort,
        ),
      )
      check(response.scope, response.binding)
      if (
        response.binding.session_ref !== id ||
        response.binding.revision !== expected.binding.revision ||
        response.version !== expected.version
      )
        throw Error('GEO_REVISION_CHANGED')
      const records = response.observations.sort(
        (a, b) => Date.parse(b.observed_at) - Date.parse(a.observed_at),
      )
      const observations: Observation[] = await Promise.all(
        records.map(async (r) => {
          if (
            r.tool_call_id === r.inspection_call_id ||
            (await sha256Hex(new TextEncoder().encode(r.answer))) !==
              r.answer_sha256
          )
            throw Error('GEO_ANSWER_MISMATCH')
          const q = r.question
          if (q && (q.query !== r.query || q.platform !== r.platform))
            throw Error('GEO_QUESTION_MISMATCH')
          // A literal occurrence is inspectable, not an entity judgment.
          const offset = q ? r.answer.indexOf(q.alias) : -1
          const start = Array.from(
            r.answer.slice(0, Math.max(offset, 0)),
          ).length
          return {
            id: r.observation_sha256,
            occurrence:
              q && offset >= 0 && offset === r.answer.lastIndexOf(q.alias)
                ? {
                    unit: 'unicode-codepoint' as const,
                    start,
                    end: start + Array.from(q.alias).length,
                    quote: q.alias,
                  }
                : undefined,
            engine: r.platform,
            mode:
              [r.model_label, r.search_mode].filter(Boolean).join(' / ') ||
              t('模式待核', 'Mode unknown'),
            question: r.query,
            cohort: q?.cohort ?? ('unknown' as const),
            answer: r.answer,
            citation:
              r.citations
                .map((x) =>
                  [x.classification, x.locator, x.title, x.url]
                    .filter(Boolean)
                    .join(' · '),
                )
                .join('\n') || null,
            citationKnown:
              r.status === 'complete' && r.citation_status === 'observed',
            accurate: null,
            mentioned: null,
            previousMention: null,
            recommended: null,
            gap:
              r.status === 'partial'
                ? t('部分记录，需复核', 'Partial observation')
                : t(
                    '已核对回答，品牌归属待核',
                    'Answer verified, brand attribution pending',
                  ),
            provenance: {
              observed: r.observed_at,
              answer: r.answer_sha256,
              inspection: r.inspection_sha256,
              collector: r.tool_call_id,
              witness: r.inspection_call_id,
            },
          }
        }),
      )
      abort.throwIfAborted()
      if (!capture.isCurrent()) throw Error('GEO_SCOPE_CHANGED')
      return {
        ...cases[index],
        goal: expected.label,
        criterion: t(
          '仅展示已核对的回答。引文不证明事实，未知项不计入分母。',
          'Verified answers only. Citations do not establish facts. Unknown values are excluded.',
        ),
        reference:
          records[0].question &&
          records.every(
            (r) => r.question?.sha256 === records[0].question?.sha256,
          )
            ? {
                title: t(
                  '项目问题与定位材料',
                  'Project question and positioning',
                ),
                version: records[0].question.sha256,
                text: records[0].question.positioning,
              }
            : {
                title: t('品牌基准未绑定', 'Brand reference unbound'),
                version: '—',
                text: t(
                  '需要核对主体及原始材料版本。',
                  'Verify the entity and source revision.',
                ),
              },
        observed: records[0].observed_at,
        previous: '—',
        next: null,
        run: id,
        // Logical-folder/session binding is not semantic Project authority.
        // Until the owner issues an exact association, never guess an ID or fetch.
        caseStatus: absentCaseStatus(),
        observations,
        savedChoice: response.reviews
          .filter((x) => x.version === expected.version)
          .at(-1)?.decision,
        alternatives: [
          {
            id: 'observe',
            kind: 'observe',
            name: t('暂不行动', 'Take no action'),
            tradeoff: t(
              '保留核查报告，暂不干预。',
              'Retain this review without intervention.',
            ),
          },
          {
            id: 'gather',
            kind: 'gather',
            name: t('补充证据', 'Gather evidence'),
            tradeoff: t(
              '复核原文和主体后再作决定，不触发采集。',
              'Check the source and entity first. No collection is triggered.',
            ),
          },
          {
            id: 'draft',
            kind: 'draft',
            name: t('撰写内部草稿', 'Prepare an internal draft'),
            tradeoff: t(
              '先核实事实和渠道权限，再决定是否另行提交。',
              'Check facts and channel permissions before any separate submission.',
            ),
          },
        ],
        actions: [],
        files: response.reviews
          .flatMap((record) =>
            record.documents.map((doc) => {
              const title =
                doc.kind === 'report'
                  ? t('观察核查报告', 'Observation review')
                  : {
                      website: t('官网草稿', 'Website draft'),
                      editorial: t('编辑核实函', 'Editorial inquiry'),
                      community: t('社区答复', 'Community reply'),
                    }[record.channel ?? 'website']
              const sourceIdentityRef = 'geo:' + doc.sha256
              return {
                id: doc.sha256,
                kind: doc.kind,
                version: doc.sha256.slice(0, 12),
                title,
                text: '',
                presentation: {
                  sourceIdentityRef,
                  documentName: title + '.md',
                  readOnly: true as const,
                  contentUrl:
                    '/api/semantier-proxy/api/plugins/geo_journey/v1/geo.read/reviews/' +
                    doc.sha256 +
                    '?' +
                    new URLSearchParams({
                      project,
                      revision: String(revision),
                      session: id,
                      task_revision: String(expected.binding.revision),
                    }),
                  source: {
                    sourceIdentityRef,
                    tenantId: c.scope.organization_id,
                    workspaceId: c.scope.workspace_id,
                    sourceHash: 'sha256:' + doc.sha256,
                    sourceVersion: record.version,
                    mediaType: 'text/markdown' as const,
                  },
                },
              }
            }),
          )
          .filter((f, i, all) => all.findIndex((x) => x.id === f.id) === i)
          .reverse(),
      }
    },
  }
  return port
}
