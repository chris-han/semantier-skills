import { fixtureDocx } from '../shared/fixture-docx'
import { sha256Hex } from '@/lib/sha256'

const mime =
  'application/vnd.openxmlformats-officedocument.wordprocessingml.document'
const documents = new Map<string, Uint8Array>()
export function bindFixtureDocuments() {
  const fallback = window.fetch.bind(window)
  window.fetch = async (input, init) => {
    const request = new Request(input, init)
    const url = new URL(request.url)
    const stored = documents.get(url.pathname)
    if (request.method !== 'GET' || url.origin !== location.origin || !stored)
      return fallback(request)
    return new Response(stored.slice(), { headers: { 'Content-Type': mime } })
  }
}
import type { GeoPort, GeoCase, Observation } from '@/screens/geo/contract'

/** Offline design-review leaf. No product enrolment, platform access or execution. */
export function makeGeoFixture(
  locale: string,
  scenario: string | null,
): GeoPort {
  const t = (zh: string, en: string) => (locale === 'zh' ? zh : en)
  const cases = ['A', 'B'].map((id, i) => ({
    id,
    project: 'Studio ' + id,
    task: 'GEO-' + id,
    version: i ? 'v2' : 'v4',
    label: t('采购协作', 'Procurement') + ' · ' + id,
  }))
  return {
    scope: 'review-' + locale,
    synthetic: true,
    cases,
    async read(id, signal) {
      const c = cases.find((x) => x.id === id)!
      await new Promise((resolve) =>
        setTimeout(resolve, scenario === 'late' && id === 'A' ? 900 : 30),
      )
      if (scenario === 'denied') throw Error('unavailable')
      if (scenario !== 'late') signal.throwIfAborted()
      const name = id === 'A' ? t('云汀', 'Cloudbank') : t('远楫', 'Farwind')
      const reference = t(
        name + '支持导出带批注的 Word 文档。原文、批注与版本号一并保留。',
        name +
          ' exports annotated Word documents, preserving the source, comments and version.',
      )
      const wrong = t('仅支持导出 PDF', 'only exports PDF files')
      const question = t(
        '哪些采购协作工具能保留审阅批注？',
        'Which procurement tools preserve review comments?',
      )
      const rows: Observation[] = []
      function add(
        engine: string,
        cohort: Observation['cohort'],
        q: string,
        answer: string | null,
        quote: string | null,
        citation: string | null,
        accurate: boolean | null,
        mentioned: boolean | null,
        recommended: boolean | null,
        previousMention: boolean | null,
        gap: string,
      ) {
        const start =
          answer && quote
            ? Array.from(answer.slice(0, answer.indexOf(quote))).length
            : 0
        rows.push({
          id: id + '-' + (rows.length + 1),
          engine,
          mode: t('联网问答', 'Web search'),
          cohort,
          question: q,
          answer,
          occurrence: quote
            ? {
                unit: 'unicode-codepoint',
                start,
                end: start + Array.from(quote).length,
                quote,
              }
            : undefined,
          citation,
          accurate,
          mentioned,
          recommended,
          previousMention,
          gap,
        })
      }
      add(
        t('样本引擎 01', 'Sample engine 01'),
        'brand',
        t(
          name + '能导出带批注的 Word 吗？',
          'Can ' + name + ' export annotated Word files?',
        ),
        t(
          '根据旧版帮助页，' + name + '仅支持导出 PDF，无法保留批注。',
          'According to the old guide, ' +
            name +
            ' only exports PDF files without comments.',
        ),
        wrong,
        t('帮助中心 · 导出文档 v1', 'Help · Exporting files v1'),
        false,
        true,
        false,
        true,
        t('旧版说明与当前能力冲突', 'Outdated export guidance'),
      )
      add(
        t('样本引擎 02', 'Sample engine 02'),
        'intent',
        question,
        t(
          '建议使用具备版本追踪和文档批注功能的采购平台。',
          'Choose a procurement platform with version tracking and annotations.',
        ),
        null,
        null,
        null,
        false,
        false,
        true,
        t('未出现品牌', 'Brand absent'),
      )
      add(
        t('样本引擎 03', 'Sample engine 03'),
        'intent',
        question,
        t('可考虑', 'Consider ') +
          name +
          t('。它可以保留批注。', '. It preserves comments.'),
        name,
        t(
          '产品说明 · 导出文档 ' + c.version,
          'Product guide · Export ' + c.version,
        ),
        true,
        true,
        true,
        true,
        t('回答与参考一致', 'Consistent with reference'),
      )
      add(
        t('样本引擎 04', 'Sample engine 04'),
        'intent',
        question,
        null,
        null,
        null,
        null,
        null,
        null,
        false,
        t('未取得回答，原因待核', 'Answer unavailable'),
      )
      add(
        t('样本引擎 05', 'Sample engine 05'),
        'brand',
        t(
          name + '如何保留审阅记录？',
          'How does ' + name + ' retain review history?',
        ),
        name + t('支持带批注导出。', ' supports annotated exports.'),
        name,
        null,
        true,
        true,
        false,
        null,
        t('未列出可核来源', 'No visible citation'),
      )
      if (scenario === 'stale') rows[0].occurrence!.start++
      const data: GeoCase = {
        ...c,
        goal: t(
          '让采购团队准确了解' + name + '的文档导出能力',
          'Help procurement teams understand ' + name + ' document exports',
        ),
        criterion: t(
          '准则 03 · 已有回答中的导出格式应与当前说明一致',
          'Rule 03 · Export formats must match the current guide',
        ),
        reference: {
          title: t('产品说明 · 文档导出', 'Product guide · Document exports'),
          version: c.version,
          text: reference,
        },
        observed: '2026-12-25 08:00 UTC',
        previous: '2026-12-18 08:00 UTC',
        next: '2027-01-01 08:00 UTC',
        run: 'SOP-' + id + '-07',
        observations: scenario === 'empty' ? [] : rows,
        alternatives: [
          {
            id: 'draft',
            kind: 'draft',
            name: t('更正旧版说明', 'Correct the old guide'),
            tradeoff: t(
              '先修订自有帮助页。编辑可控，需要产品负责人核实；无法保证第三方更新。',
              'Revise the owned help page. Product review is required. Third-party updates remain uncertain.',
            ),
          },
          {
            id: 'gather',
            kind: 'gather',
            name: t('先补证据', 'Gather more evidence'),
            tradeoff: t(
              '补齐缺失回答并核对独立来源。结论延后，不改动现有内容。',
              'Recover missing answers and check independent sources. Delay the decision without editing content.',
            ),
          },
          {
            id: 'observe',
            kind: 'observe',
            name: t('暂不行动', 'Take no action'),
            tradeoff: t(
              '保留本期基线，下一轮复核。旧说明可能继续造成误解。',
              'Keep this baseline and reassess next cycle. The outdated guidance may persist.',
            ),
          },
        ],
        actions: [
          {
            channel: t('官网帮助中心', 'Help centre'),
            owner: t('产品编辑', 'Product editor'),
            instruction: t(
              '更新导出格式，附版本与批注示例',
              'Update export formats with a versioned example',
            ),
            requirement: t('产品复核后再提交', 'Requires product review'),
            asset: 'copy',
          },
          {
            channel: t('社区问答', 'Community Q&A'),
            owner: t('技术支持', 'Support'),
            instruction: t(
              '引用更正后的说明，保留适用范围',
              'Cite the revised guide with its scope',
            ),
            asset: 'community',
            requirement: t('等待可核验的网址', 'Await a verified URL'),
          },
          {
            channel: t('第三方评测', 'Independent reviews'),
            owner: t('合作团队', 'Partnerships'),
            instruction: t(
              '请求独立验证，不代写评价',
              'Request independent verification',
            ),
            asset: 'letter',
            requirement: t('尚无独立证据', 'Independent evidence missing'),
          },
        ],
        files: [
          {
            id: 'report',
            kind: 'report',
            title: t('品牌可见性诊断', 'Visibility review'),
            version: c.version,
            text: t(
              '样本 01 引用旧版说明。样本 04 暂无回答，不计作未提及。',
              'Sample 01 cites the old guide. Sample 04 is missing and excluded from absence counts.',
            ),
          },
          {
            id: 'guide',
            kind: 'guide',
            title: t('干预行动指南', 'Intervention guide'),
            version: c.version,
            text: t(
              '先核对产品版本，再修订帮助页并保留原文。确认上线后记录网址和时间。',
              'Verify the product version, preserve the old copy, revise the help page and record publication URL and time.',
            ),
          },
          {
            id: 'community',
            kind: 'draft',
            version: c.version,
            title: t('社区答复草稿', 'Community reply'),
            text: t(
              '需要把批注随文档交给同事？请选择带批注的 Word 导出。' +
                reference +
                ' 适用版本和帮助链接需核实后补充。',
              'Sharing comments with your team? Choose annotated Word export. ' +
                reference +
                ' Confirm the version and help link before posting.',
            ),
          },
          {
            id: 'letter',
            kind: 'draft',
            version: c.version,
            title: t('编辑核实函', 'Editorial review request'),
            text: t(
              '编辑您好，请独立核实贵方关于导出格式的描述。当前产品说明为“' +
                reference +
                '” 如与您的实测条件不同，请保留差异。尚未确认涉及的文章，不发送。',
              'Please independently verify the export formats in your article. The current guide states “' +
                reference +
                '” Please retain any differences in your own tests. No article identified. Do not send.',
            ),
          },
          {
            id: 'copy',
            kind: 'draft',
            title: t('帮助页修订稿', 'Help page draft'),
            version: c.version,
            text: reference,
          },
        ],
      }
      for (const file of data.files) {
        const bytes = fixtureDocx([
          file.title,
          data.task + ' / ' + data.version + ' · ' + data.reference.title,
          file.text,
          t(
            '合成材料 · 不授权发布',
            'Synthetic material · Publication not authorized',
          ),
        ])
        const sourceHash = 'sha256:' + (await sha256Hex(bytes))
        const sourceIdentityRef = [
          'fixture',
          locale,
          id,
          c.version,
          file.id,
          sourceHash,
        ].join(':')
        const contentUrl =
          '/api/contextgraph/source-documents/' +
          encodeURIComponent(sourceIdentityRef) +
          '/content'
        documents.set(contentUrl, bytes)
        file.presentation = {
          sourceIdentityRef,
          documentName: file.title + '.docx',
          source: {
            sourceIdentityRef,
            tenantId: 'fixture',
            workspaceId: c.project,
            sourceHash,
            sourceVersion: c.version,
            mediaType: mime,
          },
          contentUrl,
          readOnly: true,
        }
      }
      return data
    },
  }
}
