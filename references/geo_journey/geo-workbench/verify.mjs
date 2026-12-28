import { chromium } from 'playwright'
import assert from 'node:assert/strict'
import { mkdir } from 'node:fs/promises'
const out = process.env.GEO_SHOTS || 'dist/geo-shots'
await mkdir(out, { recursive: true })
const browser = await chromium.launch({ executablePath: process.env.CHROMIUM })
const origin = 'http://127.0.0.1:3000'
const errors = []
async function open(width, lang = 'zh', scenario = '') {
  const p = await browser.newPage({
    viewport: { width, height: width < 600 ? 844 : 900 },
  })
  p.setDefaultTimeout(12000)
  p.on('pageerror', (e) => errors.push(String(e)))
  await p.route('**/*', (r) => {
    const req = r.request()
    if (new URL(req.url()).origin !== origin || req.method() !== 'GET') {
      errors.push(req.method() + ' ' + req.url().split('?')[0])
      return r.abort()
    }
    return r.continue()
  })
  await p.addInitScript(
    (theme) => localStorage.setItem('hermes-theme', theme),
    lang === 'en' ? 'semantier-light' : 'semantier',
  )
  await p.goto(origin + '/desktop/geo/?lang=' + lang + '&scenario=' + scenario)
  if (scenario !== 'denied' && scenario !== 'late')
    await p.getByTestId('geo-workbench').waitFor({ timeout: 35000 })
  return p
}
async function shot(p, name) {
  await p.waitForTimeout(400)
  await p.screenshot({ path: out + '/' + name + '.png' })
  assert(
    await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth),
  )
}
async function view(p, name) {
  await p.getByTestId('geo-view').click()
  await p.getByRole('menuitemradio', { name, exact: true }).waitFor()
  assert.equal(await p.getByRole('menuitemradio').count(), 5)
  await p.getByRole('menuitemradio', { name, exact: true }).click()
  await p
    .getByTestId('geo-workbench')
    .getByRole('heading', { name, exact: true })
    .waitFor()
}
async function checkDocument(p, sample) {
  const mount = p
    .getByTestId('geo-document')
    .locator(
      '[data-flyfish-module-state="ready"][data-document-state="ready"] [data-flyfish-mount-point]',
    )
  await mount.waitFor({ timeout: 35000 })
  await p.waitForTimeout(900)
  console.log('Flyfish', (await mount.innerText()).slice(0, 90))
  await mount
    .getByText(sample, { exact: false })
    .first()
    .waitFor({ timeout: 12000 })
}
async function checkReturn() {
  const p = await open(1430, 'zh', 'late')
  const change = async (id) => {
    await p.getByRole('button', { name: '案例' }).click()
    await p.getByRole('menuitemradio', { name: '采购协作 · ' + id }).click()
    await p
      .getByTestId('geo-workbench')
      .getByText(new RegExp('GEO-' + id + ' /'))
      .waitFor()
  }
  await p.getByText('正在核对版本…').waitFor({ timeout: 35000 })
  await change('B')
  await p.waitForTimeout(1000)
  assert(!(await p.locator('body').innerText()).includes('云汀'))
  await shot(p, 'late-B')
  await change('A')
  await view(p, '诊断分析')
  await p.getByRole('button', { name: '样本引擎 03', exact: true }).click()
  await p.getByText('A-3', { exact: false }).first().waitFor()
  await change('B')
  await change('A')
  await p
    .getByTestId('geo-workbench')
    .getByRole('heading', { name: '诊断分析' })
    .waitFor()
  assert.equal(
    await p
      .getByRole('button', { name: '样本引擎 03', exact: true })
      .getAttribute('aria-pressed'),
    'true',
  )
  await shot(p, 'return-A')
  await p.getByRole('button', { name: '应用', exact: true }).click()
  await p.waitForTimeout(300)
  await shot(p, 'application-menu')
  await p.getByRole('menuitem', { name: 'GEO 品牌优化' }).click()
  await p.getByRole('button', { name: '暗色', exact: true }).click()
  await shot(p, 'dark')
  await p.getByText('Browser', { exact: true }).first().click()
  await view(p, '决策')
  await shot(p, 'override')
  assert.equal(
    await p.getByText('查看交付物', { exact: true }).isVisible(),
    false,
  )
  await p.getByText('Inspector', { exact: true }).first().click()
  await p.getByText('查看交付物', { exact: true }).click()
  await p
    .getByText(/品牌可见性诊断 · v4/)
    .first()
    .click()
  await p.getByRole('heading', { name: /品牌可见性诊断/ }).waitFor()
  await checkDocument(p, '样本 01 引用旧版说明')
  await shot(p, 'report')
  await p.getByText('← 决策', { exact: true }).click()
  await p.getByRole('heading', { name: '决策', exact: true }).waitFor()
  await p.close()
}
try {
  const suite = process.env.GEO_SUITE || 'all'
  assert(['all', 'zh', 'en', 'workflow', 'return'].includes(suite))
  for (const lang of ['zh', 'en'].filter((l) => suite === 'all' || suite === l))
    for (const width of [390, 560, 1280, 1430]) {
      const p = await open(width, lang),
        zh = lang === 'zh'
      if (await p.locator('[data-narrow-overlay=sessions]').isVisible()) {
        await shot(p, lang + width + '-drawer')
        await p
          .getByRole('button', { name: /隐藏侧边栏|Hide sidebar/i })
          .first()
          .click()
        await p
          .locator('[data-narrow-overlay=sessions]')
          .waitFor({ state: 'hidden' })
      }
      await shot(p, lang + width + '-dashboard')
      for (const name of zh
        ? ['诊断分析', '决策', '干预行动', '效果评估', 'SOP Dashboard']
        : [
            'Diagnosis',
            'Decision',
            'Intervention Actions',
            'Reassessment',
            'SOP Dashboard',
          ]) {
        await view(p, name)
        await shot(p, lang + width + '-' + name)
      }
      console.log(
        lang,
        width,
        await p.evaluate(() => document.documentElement.dataset.theme),
      )
      await p.close()
    }
  if (suite === 'all' || suite === 'workflow') {
    const p = await open(1430)
    await p.getByRole('button', { name: '模拟暂停', exact: true }).click()
    await p.getByRole('button', { name: '模拟恢复', exact: true }).click()
    await view(p, '诊断分析')
    await p.getByText('核对依据', { exact: true }).click()
    await p.locator('mark').filter({ hasText: '仅支持导出 PDF' }).waitFor()
    await shot(p, 'evidence')
    await view(p, '决策')
    await p.getByText('暂不行动', { exact: true }).click()
    await p.getByText('模拟选择并查看行动', { exact: true }).click()
    assert.equal(await p.getByText('查看修订稿').count(), 0)
    await shot(p, 'no-action')
    await view(p, '决策')
    await p.getByText('更正旧版说明', { exact: true }).click()
    await p.getByText('模拟选择并查看行动', { exact: true }).click()
    await p.getByText('查看修订稿', { exact: true }).first().click()
    await p.getByRole('heading', { name: /帮助页修订稿/ }).waitFor()
    await checkDocument(p, '云汀支持导出带批注的 Word')
    await shot(p, 'draft')
    for (const [title, sample] of [
      ['社区答复草稿', '需要把批注'],
      ['编辑核实函', '编辑您好'],
    ]) {
      await p.getByRole('button', { name: new RegExp(title + ' · v4') }).click()
      await checkDocument(p, sample)
      await shot(p, title)
    }
    await p.close()
    for (const scenario of ['stale', 'denied', 'empty']) {
      const p = await open(1280, 'zh', scenario)
      if (scenario === 'stale') {
        await view(p, '诊断分析')
        await p.getByText('核对依据', { exact: true }).click()
        await p.getByText(/位置与原文不符/).waitFor()
        assert.equal(await p.locator('mark').count(), 0)
      } else
        await p
          .getByText(
            scenario === 'empty' ? /暂无可核验样本/ : /没有可读取的 GEO/,
          )
          .waitFor()
      await shot(p, scenario)
      await p.close()
    }
  }
  if (suite === 'all' || suite === 'return') await checkReturn()
  assert.deepEqual(errors, [])
} finally {
  console.log(errors.slice(0, 6))
  await browser.close()
}
