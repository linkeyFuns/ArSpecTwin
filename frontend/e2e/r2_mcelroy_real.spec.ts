import { readFile } from 'node:fs/promises'
import { isDeepStrictEqual } from 'node:util'
import { expect, test } from '@playwright/test'

const virtual = '/api/scene-lab/virtual'
const MODEL_ID = 'crv13_mcelroy45_explicit_560'
const EXPECTED_SHA = '19ad000b716b056a3e6a378cee3394cb5bcbd249d7995cb9134c5a578a3bf477'
const INTERNAL_MODEL_ID = 'crv13_mcelroy250_internal_ar2'
const INTERNAL_SHA = '79663419585fe603288ca23ca4b231e3478c4110dc78f974b7dcb13b6a4c4179'
const cliResultPath = process.env.ARSPECTWIN_R2_CLI_RESULT

function mismatchedScientificFields(left: Record<string, unknown>, right: Record<string, unknown>) {
  return [...new Set([...Object.keys(left), ...Object.keys(right)])].filter(
    (key) => key !== 'timings_s' && !isDeepStrictEqual(left[key], right[key]),
  )
}

test('real McElroy45 catalog selection, workbench spectrum and API consistency', async ({ page, request }) => {
  if (cliResultPath) test.setTimeout(180_000)
  const catalogResponse = await request.get(`${virtual}/coupled-cr/models`)
  expect(catalogResponse.ok()).toBe(true)
  const catalog = await catalogResponse.json()
  const model = catalog.models.find((item: { model_id: string }) => item.model_id === MODEL_ID)
  test.skip(!cliResultPath && (!model || model.availability !== 'available'), 'local McElroy45 asset is not available on this host')
  expect(model?.availability).toBe('available')
  if (cliResultPath) expect(model.resolution_mode).toBe('explicit_asset_root')
  expect(model.role).toBe('explicit_research_candidate')
  expect(model.dataset_sha256).toBe(EXPECTED_SHA)
  expect(model.supported_modes).toContain('fixed_ne')
  expect(model.temperature_nodes_eV).toHaveLength(15)

  await page.goto('/')
  await expect(page.getByText('后端已连接')).toBeVisible()
  const select = page.locator('select[name="model"]')
  await expect(select.locator(`option[value="${MODEL_ID}"]`)).toHaveCount(1)
  await select.selectOption(MODEL_ID)
  await expect(page.locator('strong').filter({ hasText: 'McElroy 2024 Ar II internal-collision single-factor' })).toBeVisible()
  await page.getByText('模型身份、来源与完整警告', { exact: true }).click()
  await expect(page.getByText(new RegExp(EXPECTED_SHA)).first()).toBeVisible()
  const teSelect = page.locator('select[name="te"]')
  await expect(teSelect.locator('option')).toHaveCount(15)
  await expect(teSelect.locator('option[value="1.3"]')).toHaveCount(0)
  await teSelect.selectOption('1.5')
  await page.locator('input[name="ne"]').fill('1e17')
  await page.locator('input[name="total"]').fill('1e18')

  const responsePromise = page.waitForResponse(
    (response) => new URL(response.url()).pathname === `${virtual}/coupled-cr/research`
      && response.request().method() === 'POST',
  )
  await page.getByRole('button', { name: '计算理论光谱', exact: true }).click()
  const browserResponse = await responsePromise
  expect(browserResponse.ok()).toBe(true)
  const requestBody = browserResponse.request().postDataJSON()
  expect(requestBody).toMatchObject({
    model_id: MODEL_ID, mode: 'fixed_ne', te_eV: 1.5, ne_m3: 1e17, total_ar_m3: 1e18,
  })
  const apiResponse = await request.post(`${virtual}/coupled-cr/research`, { data: requestBody })
  expect(apiResponse.ok(), await apiResponse.text()).toBe(true)
  const apiResult = await apiResponse.json()

  await expect(page.getByText(/ArI 分数/)).toBeVisible()
  await expect(page.getByText(/ArII 分数/)).toBeVisible()
  await expect(page.getByText('关键谱线', { exact: true })).toBeVisible()
  await expect(page.getByRole('img', { name: '理论源谱' })).toBeVisible()
  await page.getByRole('tab', { name: '虚拟仪器谱' }).click()
  await expect(page.getByRole('img', { name: '仪器期望计数' })).toBeVisible()
  await page.getByRole('tab', { name: '理论源谱' }).click()
  await expect(page.getByText(new RegExp(EXPECTED_SHA)).first()).toBeVisible()
  await expect(page.getByText(/受限\/探索性|域外探索|无模型专属适用域证据/).first()).toBeVisible()
  const downloadPromise = page.waitForEvent('download')
  await page.getByRole('button', { name: '下载结果 JSON' }).click()
  const download = await downloadPromise
  expect(download.suggestedFilename()).toContain(`${MODEL_ID}-`)
  const downloadPath = await download.path()
  expect(downloadPath).toBeTruthy()
  const browserResult = JSON.parse(await readFile(downloadPath!, 'utf-8'))
  expect(browserResult.dataset_sha256).toBe(EXPECTED_SHA)
  expect(browserResult.lines).toHaveLength(86260)
  expect(mismatchedScientificFields(browserResult, apiResult)).toEqual([])
  if (cliResultPath) {
    expect(browserResult.asset_resolution_mode).toBe('explicit_asset_root')
    const cliResult = JSON.parse(await readFile(cliResultPath, 'utf-8'))
    expect(mismatchedScientificFields(browserResult, cliResult)).toEqual([])
  }
  expect(browserResult.key_lines.length).toBe(4)
  expect(browserResult.warnings.some((item: string) => /Restricted, exploratory|适用域|truncation/i.test(item))).toBe(true)

  // Editing a parameter keeps the previous result visible but marks it stale instead of clearing it.
  await page.locator('input[name="ne"]').fill('2e17')
  await expect(page.getByText(/参数已修改：当前结果已标记为“已过期”/)).toBeVisible()
  await expect(page.getByRole('button', { name: '下载结果 JSON' })).toBeVisible()
  await page.locator('input[name="ne"]').fill('1e17')

  if (cliResultPath) {
    const internalResultPath = process.env.ARSPECTWIN_R2_INTERNAL_CLI_RESULT
    if (!internalResultPath) throw new Error('isolated acceptance requires the real internal-model CLI result')
    await select.selectOption(INTERNAL_MODEL_ID)
    await expect(page.getByText('固定 Ar II 密度（m⁻³）', { exact: true })).toBeVisible()
    await teSelect.selectOption('1.5')
    await page.locator('input[name="total"]').fill('3e17')
    const response = page.waitForResponse(
      (value) => new URL(value.url()).pathname === virtual + '/coupled-cr/research'
        && value.request().method() === 'POST',
    )
    await page.getByRole('button', { name: '计算理论光谱', exact: true }).click()
    const internalBrowserResponse = await response
    expect(internalBrowserResponse.ok()).toBe(true)
    const reloaded = await request.post(virtual + '/coupled-cr/research', {
      data: internalBrowserResponse.request().postDataJSON(),
    })
    expect(reloaded.ok()).toBe(true)
    const internalDownload = page.waitForEvent('download')
    await page.getByRole('button', { name: '下载结果 JSON', exact: true }).click()
    const internalPath = await (await internalDownload).path()
    if (!internalPath) throw new Error('missing internal-model download')
    const internalBrowserResult = JSON.parse(await readFile(internalPath, 'utf-8'))
    expect(internalBrowserResult.asset_resolution_mode).toBe('explicit_asset_root')
    expect(internalBrowserResult.dataset_sha256).toBe(INTERNAL_SHA)
    expect(internalBrowserResult.lines).toHaveLength(31118)
    expect(mismatchedScientificFields(internalBrowserResult, await reloaded.json())).toEqual([])
    expect(mismatchedScientificFields(internalBrowserResult, JSON.parse(await readFile(internalResultPath, 'utf-8')))).toEqual([])
    await expect(page.getByText(/ArII 分数/)).toBeVisible()
    await expect(page.getByText(/ArI 分数|ArIII 分数/)).toHaveCount(0)
  }
})

test('strict McElroy45 workbench exports a resolved narrow window', async ({ page, request }, testInfo) => {
  const strictPath = process.env.ARSPECTWIN_R3_STRICT_CLI_RESULT
  test.skip(!strictPath, 'run with the independently restored McElroy45 CLI result')
  test.setTimeout(240_000)
  await page.goto('/')
  await expect(page.getByText('后端已连接')).toBeVisible()
  const select = page.locator('select[name="model"]')
  await expect(select.locator(`option[value="${MODEL_ID}"]`)).toHaveCount(1)
  await select.selectOption(MODEL_ID)
  await expect(page.getByText('560 态 · 260089 个动力学过程', { exact: true })).toBeVisible()
  await page.locator('select[name="te"]').selectOption('1')
  await page.locator('input[name="min"]').fill('690')
  await page.locator('input[name="max"]').fill('711')
  await page.locator('input[name="pixels"]').fill('768')
  await page.locator('input[name="los"]').fill('0.075')
  const response = page.waitForResponse(value =>
    new URL(value.url()).pathname === virtual + '/coupled-cr/research' && value.request().method() === 'POST')
  await page.getByRole('button', { name: '计算理论光谱', exact: true }).click()
  const solved = await response
  expect(solved.ok()).toBe(true)
  const jsonDownload = page.waitForEvent('download')
  await page.getByRole('button', { name: '下载结果 JSON', exact: true }).click()
  const jsonPath = await (await jsonDownload).path()
  const result = JSON.parse(await readFile(jsonPath!, 'utf-8'))
  expect(result.asset_resolution_mode).toBe('explicit_asset_root')
  expect(result.applicability_status).toBe('PRIMARY_APPLICABILITY_DOMAIN_CONVERGED')
  expect(result.input).toMatchObject({ min_nm: 690, max_nm: 711, pixel_count: 768, los_m: 0.075 })
  expect(mismatchedScientificFields(result, JSON.parse(await readFile(strictPath!, 'utf-8')))).toEqual([])
  await page.getByRole('button', { name: '能级布居', exact: true }).click()
  await page.getByText('能级布居（560 态）', { exact: true }).click()
  await expect(page.getByRole('table')).toBeVisible()
  await page.getByText('能级布居（560 态）', { exact: true }).click()
  for (const [label, rows] of [
    ['下载布居 CSV', 560], ['下载谱线 CSV', 86260],
    ['下载源谱 CSV', result.theory_wavelength_nm.length], ['下载仪器谱 CSV', 768],
  ] as const) {
    const download = page.waitForEvent('download')
    await page.getByRole('button', { name: label, exact: true }).click()
    const path = await (await download).path()
    expect((await readFile(path!, 'utf-8')).split('\r\n')).toHaveLength(rows + 1)
  }
  await page.screenshot({ path: testInfo.outputPath('strict-workbench.png'), fullPage: true })

  await page.locator('select[name="mode"]').selectOption('quasineutral')
  await expect(page.locator('input[name="ne"]')).toHaveCount(0)
  const quasiResponse = page.waitForResponse(value =>
    new URL(value.url()).pathname === virtual + '/coupled-cr/research' && value.request().method() === 'POST')
  await page.getByRole('button', { name: '计算理论光谱', exact: true }).click()
  expect((await quasiResponse).ok()).toBe(true)
  await page.getByRole('button', { name: '求解与仪器诊断', exact: true }).click()
  await expect(page.getByRole('row', { name: /电荷中性/ })).toContainText('通过')
  await expect(page.getByText(/有限适用域内/).last()).toBeVisible()
  const quasiPath = process.env.ARSPECTWIN_R3_QUASI_RESULT
  if (quasiPath) {
    const download = page.waitForEvent('download')
    await page.getByRole('button', { name: '下载结果 JSON', exact: true }).click()
    const path = await (await download).path()
    const quasi = JSON.parse(await readFile(path!, 'utf-8'))
    expect(mismatchedScientificFields(quasi, JSON.parse(await readFile(quasiPath!, 'utf-8')))).toEqual([])
  }

  const missing = await request.post(virtual + '/coupled-cr/research', {
    data: { ...result.input, model_id: 'crv1_53state_baseline' },
  })
  expect(missing.status()).toBe(409)
  expect(await missing.json()).toMatchObject({ detail: expect.stringContaining('dataset missing') })
})
