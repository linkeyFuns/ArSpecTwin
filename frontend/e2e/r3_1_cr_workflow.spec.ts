import { expect, test, type APIRequestContext, type Page, type Response } from '@playwright/test'

const virtual = '/api/scene-lab/virtual'
const researchPath = `${virtual}/coupled-cr/research`
const dcmsFixtureModel = 'synthetic_dcms_e2e'
const workspaces = ['氩 CR 模拟', '参数扫描与模型对照', '光谱分析', '数据与结果', '系统与高级功能']

type CatalogModel = {
  model_id: string
  version_label: string
  availability: string
  supported_modes: string[]
  temperature_nodes_eV: number[] | null
  temperature_bounds_eV: number[] | null
}

function fixedNeCandidates(catalog: { models: CatalogModel[] }): CatalogModel[] {
  return catalog.models.filter((model) => model.availability === 'available' && model.supported_modes.includes('fixed_ne'))
}

function supportsTe(model: CatalogModel, te = 1.5): boolean {
  if (model.temperature_nodes_eV && model.temperature_nodes_eV.length > 0) {
    return model.temperature_nodes_eV.some((node) => Math.abs(node - te) <= 1e-9)
  }
  if (model.temperature_bounds_eV) {
    return te >= model.temperature_bounds_eV[0] && te <= model.temperature_bounds_eV[1]
  }
  return true
}

function teSelection(model: CatalogModel, te = 1.5): string {
  if (model.temperature_nodes_eV && model.temperature_nodes_eV.length > 0) {
    const node = model.temperature_nodes_eV.find((value) => Math.abs(value - te) <= 1e-9)
    return String(node ?? model.temperature_nodes_eV[0])
  }
  return String(te)
}

async function configureCondition(
  page: Page,
  model: CatalogModel,
  options: { min: string; max: string; pixels: string },
) {
  const select = page.locator('select[name="model"]')
  await expect(select.locator(`option[value="${model.model_id}"]`)).toHaveCount(1)
  await select.selectOption(model.model_id)
  const te = teSelection(model)
  if (model.temperature_nodes_eV && model.temperature_nodes_eV.length > 0) {
    await page.locator('select[name="te"]').selectOption(te)
  } else {
    await page.locator('input[name="te"]').fill(te)
  }
  await page.locator('select[name="mode"]').selectOption('fixed_ne')
  await page.locator('input[name="ne"]').fill('1e17')
  await page.locator('input[name="total"]').fill('1e18')
  await page.locator('input[name="min"]').fill(options.min)
  await page.locator('input[name="max"]').fill(options.max)
  const mode = page.locator('select[name="forward_mode"]')
  if (!(await mode.isVisible())) await page.getByText('仪器模拟与输出选项', { exact: true }).click()
  await mode.selectOption('legacy')
  await page.locator('input[name="pixels"]').fill(options.pixels)
}

async function downloadJson(page: Page, buttonName: string, fileNamePart: string) {
  const downloadPromise = page.waitForEvent('download')
  await page.getByRole('button', { name: buttonName, exact: true }).click()
  const download = await downloadPromise
  expect(download.suggestedFilename()).toContain(fileNamePart)
  return download.path()
}

test('default CR workspace runs real spectrum, keeps stale results, saves/reproduces and feeds analysis', async ({ page, request }) => {
  const catalog = await (await request.get(`${virtual}/coupled-cr/models`)).json()
  const candidates = fixedNeCandidates(catalog).filter((model) => supportsTe(model, 1.5))
  const requestedModel = process.env.ARSPECTWIN_E2E_CR_MODEL
  test.skip(!requestedModel && candidates.length === 0, 'no available fixed_ne CR research model')
  const model = requestedModel
    ? candidates.find((item) => item.model_id === requestedModel)
    : candidates.find((item) => item.model_id === 'crv12_306state') ?? candidates[0]
  if (!model) throw new Error(`CR model ${requestedModel} is unavailable for the test condition`)
  if (model.model_id === 'crv13_mcelroy45_r494_integrated_research_candidate') {
    expect(model.temperature_nodes_eV).toHaveLength(15)
  }

  await page.goto('/')
  await expect(page.getByText('后端已连接')).toBeVisible()
  const nav = page.getByRole('navigation', { name: '科研工作区' })
  await expect(nav.getByRole('button')).toHaveText(workspaces)
  await expect(page.getByRole('heading', { name: '氩 CR 模拟', exact: true })).toBeVisible()

  await configureCondition(page, model, { min: '690', max: '711', pixels: '256' })
  const responsePromise = page.waitForResponse(
    (response) => new URL(response.url()).pathname === researchPath && response.request().method() === 'POST',
  )
  await page.getByRole('button', { name: '计算理论光谱', exact: true }).click()
  const response = await responsePromise
  expect(response.ok(), `spectrum request returned HTTP ${response.status()}`).toBe(true)

  await expect(page.getByRole('heading', { name: '氩 CR 理论光谱', exact: true })).toBeVisible()
  await expect(page.getByRole('img', { name: '理论源谱' })).toBeVisible()
  await expect(page.getByText(/数据可用性：/).first()).toBeVisible()
  await expect(page.getByText(/数值验收：通过/).first()).toBeVisible()
  await expect(page.getByText(/物理适用性：/).first()).toBeVisible()

  const chart = page.getByRole('img', { name: '理论源谱' })
  const box = await chart.boundingBox()
  expect(box).toBeTruthy()
  await page.mouse.move(box!.x + box!.width * 0.55, box!.y + box!.height * 0.5)
  await expect(page.getByTestId('spectrum-hover-readout')).toContainText('λ =')
  await page.getByRole('button', { name: '切换为对数纵轴' }).click()
  await expect(page.getByRole('button', { name: '切换为线性纵轴' })).toBeVisible()
  await page.getByRole('button', { name: '切换为线性纵轴' }).click()
  await page.getByRole('button', { name: '放大光谱横轴' }).click()
  await expect(page.getByRole('button', { name: '重置光谱视图' })).toBeEnabled()
  await page.getByRole('button', { name: '重置光谱视图' }).click()
  await expect(page.getByRole('button', { name: '重置光谱视图' })).toBeDisabled()

  await page.locator('input[name="min"]').fill('700')
  await expect(page.getByText(/参数已修改：当前结果已标记为“已过期”/)).toBeVisible()
  await expect(page.getByRole('img', { name: '理论源谱' })).toBeVisible()
  const saveResponsePromise = page.waitForResponse(
    (value) => new URL(value.url()).pathname === `${researchPath}/runs` && value.request().method() === 'POST',
  )
  await page.getByRole('button', { name: '保存到结果', exact: true }).click()
  const saveResponse = await saveResponsePromise
  expect(saveResponse.ok(), `archive request returned HTTP ${saveResponse.status()}`).toBe(true)
  const saveBanner = page.getByText(/已完整归档到受控本地运行目录：[0-9a-f]{12}/)
  await expect(saveBanner).toBeVisible()
  const match = (await saveBanner.innerText()).match(/已完整归档到受控本地运行目录：([0-9a-f]{12})/)
  expect(match, 'save status banner did not expose a 12-hex run_id').not.toBeNull()
  const savedRunId = match![1]
  const savedDetail = await request.get(`${researchPath}/runs/${savedRunId}`)
  expect(savedDetail.ok(), `archived detail lookup returned HTTP ${savedDetail.status()}`).toBe(true)
  expect((await savedDetail.json()).summary.model_id).toBe(model.model_id)

  await page.getByRole('button', { name: '数据与结果', exact: true }).click()
  await expect(page.getByRole('heading', { name: '数据与结果', exact: true })).toBeVisible()
  await expect(page.getByTestId('cr-saved-runs-table').getByText(savedRunId, { exact: false }).first()).toBeVisible()
  await expect(page.getByText(/完整结果已在当前会话载入/).first()).toBeVisible()
  const summaryPath = await downloadJson(page, '导出摘要 JSON', `${savedRunId}-summary.json`)
  expect(summaryPath).toBeTruthy()

  // Full archive lives in the controlled backend runs directory; reload only lists summaries and restores without recomputation.
  await page.reload()
  await expect(page.getByText('后端已连接')).toBeVisible()
  await page.getByRole('button', { name: '数据与结果', exact: true }).click()
  await expect(page.getByTestId('cr-saved-runs-table').getByText(savedRunId, { exact: false }).first()).toBeVisible()
  await expect(page.getByText(/完整结果已归档（未载入）/).first()).toBeVisible()
  const verifyResponsePromise = page.waitForResponse(
    (value) => new URL(value.url()).pathname === `${researchPath}/runs/${savedRunId}/verify` && value.request().method() === 'POST',
  )
  await page.getByRole('button', { name: '复算验证', exact: true }).click()
  const verifyResponse = await verifyResponsePromise
  expect(verifyResponse.ok(), `replay request returned HTTP ${verifyResponse.status()}`).toBe(true)
  await expect(page.getByText(/复算通过：身份、数值输出、质量\/证据均逐项一致/)).toBeVisible()
  await expect(page.getByText(/复算通过（身份\+数值\+质量）/).first()).toBeVisible()

  const detailResponsePromise = page.waitForResponse(
    (value) => new URL(value.url()).pathname === `${researchPath}/runs/${savedRunId}` && value.request().method() === 'GET',
  )
  await page.getByRole('button', { name: '加载完整归档结果', exact: true }).click()
  expect((await detailResponsePromise).ok()).toBe(true)
  await expect(page.getByRole('button', { name: '下载结果 JSON', exact: true })).toBeVisible()
  await expect(page.getByText(/完整结果已在当前会话载入/).first()).toBeVisible()

  await page.getByRole('button', { name: '在 CR 工作区打开', exact: true }).click()
  await expect(page.getByRole('heading', { name: '氩 CR 模拟', exact: true })).toBeVisible()
  await expect(page.locator('input[name="min"]')).toHaveValue('690')
  await expect(page.getByRole('img', { name: '理论源谱' })).toBeVisible()

  await page.getByRole('button', { name: '光谱分析', exact: true }).click()
  await expect(page.getByRole('heading', { name: '光谱分析', exact: true })).toBeVisible()
  await expect(page.getByRole('button', { name: 'CR 理论光谱与模型跃迁表', exact: true })).toHaveAttribute('aria-pressed', 'true')
  await expect(page.getByRole('heading', { name: '共享 CR 理论光谱（只读复用）', exact: true })).toBeVisible()
  await expect(page.getByRole('img', { name: 'CR 理论源谱分析' })).toBeVisible()
  await expect(page.getByText(/CR 模型跃迁表（后端返回）/, { exact: false })).toBeVisible()
  await page.getByPlaceholder('跃迁 ID 或能级').fill('Ar')
  await expect(page.getByTestId('cr-line-table').getByRole('table')).toBeVisible()

  await page.getByRole('button', { name: '氩 CR 模拟', exact: true }).click()
  await expect(page.getByRole('img', { name: '理论源谱' })).toBeVisible()
})

test('compares models and scans Te/ne with real endpoints, then enforces preflight constraints', async ({ page, request }) => {
  const catalog = await (await request.get(`${virtual}/coupled-cr/models`)).json()
  const candidates = fixedNeCandidates(catalog).filter((model) => supportsTe(model, 1.5))
  test.skip(candidates.length < 2, 'requires two available fixed_ne CR models for model comparison')
  const first = candidates.find((item) => item.model_id === 'crv12_306state') ?? candidates[0]
  const second = candidates.find((item) => item.model_id !== first.model_id && item.model_id !== 'crv13_mcelroy45_explicit_560')
    ?? candidates.find((item) => item.model_id !== first.model_id)!
  test.skip(!second, 'requires a second available model')

  await page.goto('/')
  await expect(page.getByText('后端已连接')).toBeVisible()
  await configureCondition(page, first, { min: '690', max: '711', pixels: '128' })

  await page.getByRole('button', { name: '参数扫描与模型对照', exact: true }).click()
  await expect(page.getByRole('heading', { name: '参数扫描与模型对照', exact: true })).toBeVisible()
  await expect(page.getByRole('button', { name: '同工况模型对照', exact: true })).toHaveAttribute('aria-pressed', 'true')

  const labels = page.locator('fieldset label')
  const desired = [first.version_label, second.version_label]
  const labelCount = await labels.count()
  for (let index = 0; index < labelCount; index += 1) {
    const label = labels.nth(index)
    const checkbox = label.locator('input[type="checkbox"]')
    if (await checkbox.isDisabled()) continue
    const text = await label.innerText()
    const shouldCheck = desired.some((name) => text.includes(name))
    if ((await checkbox.isChecked()) !== shouldCheck) await checkbox.click()
  }
  const compareButton = page.getByRole('button', { name: /运行模型对照（2 个）/ })
  await expect(compareButton).toBeEnabled()
  const compareResponses: Response[] = []
  const onResponse = (response: Response) => {
    if (new URL(response.url()).pathname === researchPath && response.request().method() === 'POST') {
      compareResponses.push(response)
    }
  }
  page.on('response', onResponse)
  await compareButton.click()
  await expect(page.getByTestId('cr-comparison-table').locator('tbody tr')).toHaveCount(2, { timeout: 60_000 })
  await expect(page.getByRole('img', { name: '同工况多模型光谱叠加' })).toBeVisible()
  page.off('response', onResponse)
  expect(compareResponses).toHaveLength(2)
  for (const item of compareResponses) expect(item.ok(), `CR comparison HTTP ${item.status()}`).toBe(true)
  const comparisonPath = await downloadJson(page, '导出模型对照记录 JSON', 'cr-model-comparison-')
  expect(comparisonPath).toBeTruthy()

  await page.getByRole('button', { name: 'Te / ne 参数扫描', exact: true }).click()
  const scanValues = page.locator('textarea[name="scan-values"]')
  await scanValues.fill('1.5, 1.75')
  await expect(page.getByText(/扫描预检通过：2 个扫描点/)).toBeVisible()
  const scanResponses: Response[] = []
  const onScanResponse = (response: Response) => {
    if (new URL(response.url()).pathname === researchPath && response.request().method() === 'POST') {
      scanResponses.push(response)
    }
  }
  page.on('response', onScanResponse)
  await page.getByRole('button', { name: '运行 2 点扫描', exact: true }).click()
  await expect(page.getByTestId('cr-scan-table').locator('tbody tr')).toHaveCount(2, { timeout: 60_000 })
  await expect(page.getByText('扫描完成', { exact: true })).toBeVisible({ timeout: 60_000 })
  page.off('response', onScanResponse)
  expect(scanResponses).toHaveLength(2)
  for (const item of scanResponses) expect(item.ok(), `CR scan HTTP ${item.status()}`).toBe(true)
  await page.getByTestId('cr-scan-table').locator('tbody tr').nth(1).click()
  await expect(page.getByRole('heading', { name: '所选扫描点光谱', exact: true })).toBeVisible()
  await expect(page.getByRole('img', { name: '扫描点光谱' })).toBeVisible()
  const scanPath = await downloadJson(page, '导出扫描记录 JSON', 'cr-te_eV-')
  expect(scanPath).toBeTruthy()

  await page.getByRole('button', { name: '返回氩 CR 模拟', exact: true }).click()
  await expect(page.getByRole('heading', { name: '氩 CR 模拟', exact: true })).toBeVisible()
  await page.locator('input[name="min"]').fill('850')
  await page.locator('input[name="max"]').fill('700')
  await expect(page.getByRole('list', { name: '参数预检错误' })).toContainText('波段上限必须大于下限')
  await expect(page.getByRole('button', { name: '计算理论光谱', exact: true })).toBeDisabled()
  await page.locator('input[name="min"]').fill('690')
  await page.locator('input[name="max"]').fill('711')
  await expect(page.getByRole('button', { name: '计算理论光谱', exact: true })).toBeEnabled()
})

test('advanced workspace preserves legacy tools without duplicate CR entry and stays responsive', async ({ page }) => {
  await page.goto('/')
  await expect(page.getByText('后端已连接')).toBeVisible()
  await page.getByRole('button', { name: '系统与高级功能', exact: true }).click()
  await expect(page.getByRole('heading', { name: '系统与高级功能', exact: true })).toBeVisible()
  await page.getByRole('button', { name: '高级源谱合成（ScientificModelSpec）', exact: true }).click()
  await expect(page.getByLabel('科研预设模板（快速初始化）')).toBeEnabled()
  await page.getByRole('button', { name: '虚拟实验（高级）', exact: true }).click()
  await expect(page.getByRole('button', { name: '虚拟仪器观测', exact: true })).toBeVisible()
  await expect(page.getByRole('button', { name: '合成耦合 CR', exact: true })).toHaveCount(0)
  await page.getByRole('button', { name: '合成 CR 测试夹具', exact: true }).click()
  await expect(page.getByText('仅合成 E3', { exact: true })).toBeVisible()
  await expect(page.getByText('登记模型的氩理论光谱', { exact: true })).toHaveCount(0)

  await page.getByRole('button', { name: '氩 CR 模拟', exact: true }).click()
  await page.setViewportSize({ width: 390, height: 844 })
  await expect(page.locator('select[name="model"]')).toBeVisible()
  await expect(page.getByRole('heading', { name: '氩 CR 模拟', exact: true })).toBeVisible()
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)
  expect(overflow).toBeLessThanOrEqual(2)
})

async function exerciseOpenBoundaryDcms(page: Page, request: APIRequestContext, requestedModel: string) {
  const catalog = await (await request.get(`${virtual}/coupled-cr/models`)).json()
  const model = fixedNeCandidates(catalog).find((item) => item.model_id === requestedModel && supportsTe(item, 2.0))
  if (!model) throw new Error(`open-boundary DCMS E2E model unavailable: ${requestedModel}`)

  await page.goto('/')
  await expect(page.getByText('后端已连接')).toBeVisible()
  await page.locator('select[name="model"]').selectOption(model.model_id)
  await page.getByText('DCMS 开放边界与自吸收（研究假设）', { exact: true }).click()
  await page.getByRole('button', { name: '载入典型 DCMS 氩工况（0.55 Pa, 400 K, 2.0 eV）' }).click()
  await page.locator('input[name="min"]').fill('740')
  await page.locator('input[name="max"]').fill('825')

  const responsePromise = page.waitForResponse(
    (response) => new URL(response.url()).pathname === researchPath && response.request().method() === 'POST',
  )
  await page.getByRole('button', { name: '计算理论光谱', exact: true }).click()
  const response = await responsePromise
  expect(response.ok(), `open-boundary DCMS request returned HTTP ${response.status()}`).toBe(true)

  await expect(page.getByRole('heading', { name: '氩 CR 理论光谱', exact: true })).toBeVisible()
  await expect(page.getByTestId('cr-result-context')).toContainText('DCMS 开放边界')
  await expect(page.getByTestId('cr-result-context')).toContainText('uniform_slab_isolated_v1')
  await page.getByRole('button', { name: '求解与仪器诊断', exact: true }).click()
  await expect(page.getByTestId('cr-boundary-diagnostics')).toBeVisible()
  await expect(page.getByTestId('cr-boundary-diagnostics')).toContainText('voigt_slab_self_consistent_v1')
  await expect(page.getByTestId('cr-transfer-summary')).toBeVisible()
  await expect(page.getByTestId('cr-transfer-summary')).toContainText('uniform_slab_isolated_v1')

  const savePromise = page.waitForResponse(
    (res) => new URL(res.url()).pathname === `${researchPath}/runs` && res.request().method() === 'POST',
  )
  await page.getByRole('button', { name: '保存到结果', exact: true }).click()
  const saveRes = await savePromise
  expect(saveRes.ok(), `open-boundary save returned HTTP ${saveRes.status()}`).toBe(true)
  const bannerText = await page.getByText(/已完整归档到受控本地运行目录：/).innerText()
  const match = bannerText.match(/[0-9a-f]{12}/)
  expect(match, `missing 12-hex run_id in save banner: ${bannerText}`).not.toBeNull()
  const savedRunId = match![0]
  const detailRes = await request.get(`${researchPath}/runs/${savedRunId}`)
  expect(detailRes.ok(), `GET /runs/${savedRunId} returned HTTP ${detailRes.status()}`).toBe(true)
  const detail = await detailRes.json()
  expect(detail.result.input.boundary.escape_factor_mode).toBe('voigt_slab_self_consistent_v1')
  expect(detail.result.boundary_diagnostics.trapping_converged).toBe(true)
  expect(detail.result.boundary_diagnostics.effective_beta_1s4).toBeLessThan(1)
  expect(detail.result.forward.emissivity_basis).toBe('intrinsic')
  expect(detail.result.forward.transfer_summary.transfer_mode).toBe('uniform_slab_isolated_v1')
  const replay = await request.post(`${researchPath}/runs/${savedRunId}/verify`, { timeout: 120_000 })
  expect(replay.ok(), await replay.text()).toBe(true)
  expect(await replay.json()).toMatchObject({ verified: true, provenance_matched: true })
}

test('open-boundary DCMS calculation, diagnostics and archive replay (synthetic fixture)', async ({ page, request }) => {
  await exerciseOpenBoundaryDcms(page, request, dcmsFixtureModel)
})

test('open-boundary DCMS calculation, diagnostics and archive replay (local research model)', async ({ page, request }) => {
  const modelId = process.env.ARSPECTWIN_E2E_CR_MODEL
  test.skip(!modelId, 'requires an explicit local research model and matching asset root')
  expect(modelId).not.toBe(dcmsFixtureModel)
  test.setTimeout(240_000)
  await exerciseOpenBoundaryDcms(page, request, modelId!)
})
