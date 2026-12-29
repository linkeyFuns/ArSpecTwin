import { createHash } from 'node:crypto'
import { expect, test } from '@playwright/test'

const virtual = '/api/scene-lab/virtual'
const researchPath = `${virtual}/coupled-cr/research`
const modelsPath = `${virtual}/coupled-cr/models`
const runsPath = `${virtual}/coupled-cr/research/runs`

type CatalogModel = {
  model_id: string
  version_label: string
  role: string
  availability: string
  supported_modes: string[]
  temperature_nodes_eV: number[] | null
  temperature_bounds_eV: number[] | null
  temperature_domain_eV: number[] | null
  model_scope: string
  dataset_sha256: string
}

function fixtureModel(modelId: string, role = 'historical_control', scope = 'full_coupled_cr'): Record<string, unknown> {
  return {
    model_id: modelId,
    version_label: `Fixture ${modelId}`,
    role,
    scientific_meaning: 'synthetic chart rendering fixture',
    dataset_sha256: createHash('sha256').update(modelId).digest('hex'),
    level_count: 306,
    process_count: 1000,
    ar1_level_count: 100,
    research_only: true,
    production_admission: false,
    asset_id: null,
    availability: 'available',
    availability_detail: 'synthetic rendering fixture only',
    resolution_mode: 'synthetic_fixture',
    license_access: 'synthetic fixture; not a scientific result',
    source_summary: null,
    evidence_summary: null,
    evidence_status: 'synthetic_chart_fixture',
    temperature_domain_eV: [1.0, 2.0],
    temperature_bounds_eV: [1.0, 4.5],
    temperature_nodes_eV: null,
    supported_modes: ['fixed_ne', 'quasineutral'],
    scientific_warnings: ['Synthetic chart rendering fixture only; no physics computed in browser.'],
    applicability_basis: 'synthetic_fixture',
    model_scope: scope,
    derived_from_model_id: null,
  }
}

function linspace(start: number, stop: number, count: number): number[] {
  const values = new Array<number>(count)
  const step = (stop - start) / (count - 1)
  for (let index = 0; index < count; index += 1) values[index] = start + step * index
  return values
}

function syntheticSpectrum(size: number, peakScale: number): Array<number | null> {
  const data = new Array<number | null>(size).fill(0)
  data[Math.floor(size * 0.13)] = 0
  data[Math.floor(size * 0.27)] = null
  data[Math.floor(size * 0.52)] = peakScale
  data[Math.floor(size * 0.78)] = peakScale * 1e-3
  return data
}

function fixtureResult(
  input: Record<string, unknown>,
  model: CatalogModel,
  size: number,
  x: number[],
  peakScale: number,
): Record<string, unknown> {
  const observedX = x.slice(0, Math.min(256, x.length))
  const data = syntheticSpectrum(size, peakScale)
  return {
    input,
    model_id: model.model_id,
    model_version: `Fixture ${model.model_id}`,
    model_scope: 'full_coupled_cr',
    dataset_sha256: model.dataset_sha256,
    dataset_schema_version: 'synthetic-chart-fixture/1',
    asset_resolution_mode: 'synthetic_fixture',
    snapshot_id: 'synthetic-fixture',
    condition_identity: 'a'.repeat(64),
    observation_identity: createHash('sha256').update(`${model.model_id}:${size}:${peakScale}`).digest('hex'),
    applicability_status: 'SCANNED_RESTRICTED_WITH_EXPLICIT_ERROR_BOUNDS',
    applicability_basis: 'synthetic chart rendering fixture only',
    temperature_evaluation: 'legacy_rate_tables',
    fractions: { ArI: 0.1, ArII: 0.9, ArIII: 0.0 },
    line_count: 4,
    key_lines: [],
    main_lines: [{ transition_id: 't-peak', upper_level_id: 'u1', lower_level_id: 'l1', wavelength_nm: 600.0, wavelength_medium: 'vacuum', radiance_W_m2_sr: peakScale }],
    lines: null,
    populations_m3: { 'ArI:1': 1e16, 'ArII:1': 1e15 },
    theory_wavelength_nm: x,
    theory_radiance_W_m2_sr_nm: data,
    instrument_pixel_nm: observedX.map((_, index) => 300 + (600 * index) / Math.max(1, observedX.length - 1)),
    instrument_expected_counts: observedX.map((_, index) => (index === 50 ? peakScale : 0)),
    instrument_saturated_pixels: 0,
    full_line_radiance_W_m2_sr: 1,
    visible_line_radiance_W_m2_sr: 1,
    ne_m3: 1e18,
    solver_acceptance: { full_matrix_residual_ok: true, nonnegative_ok: true, particle_number_conservation_ok: true, charge_neutrality_ok: null },
    full_matrix_normalized_residual: 1e-9,
    total_density_relative_error: 1e-10,
    failed_criteria: [],
    truncation_passed: null,
    adjacent_update_passed: null,
    observed_truncation_differences: null,
    observed_net_flux_abs_differences_m3_s: null,
    warnings: ['Synthetic chart rendering fixture only.'],
    source_versions: { 'synthetic-fixture': '1' },
    timings_s: { fixture: 0.001 },
  }
}

test('renders 300001-point spectrum and three-model 144003-point overlay without stack or RangeError failures', async ({ page }) => {
  test.setTimeout(120_000)
  const errors: string[] = []
  page.on('pageerror', (error) => errors.push(error.message))
  const models = [
    fixtureModel('crv12_306state', 'current_research_candidate'),
    fixtureModel('crv1_164state', 'historical_control'),
    fixtureModel('crv13_m10_explicit_560', 'explicit_research_candidate'),
    fixtureModel('crv13_mcelroy250_internal_ar2', 'internal_comparison_only', 'internal_ar2_fixed_density_comparison'),
  ] as Array<Record<string, unknown> & CatalogModel>
  const catalog = {
    default_model_id: 'crv12_306state', research_only: true, production_admission: false, models,
  }
  const x = linspace(300, 900, 300_001)
  const x3 = x.slice(0, 144_003)
  let researchCalls = 0
  await page.route(`**${modelsPath}`, async (route) => {
    await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(catalog) })
  })
  await page.route(`**${researchPath}`, async (route) => {
    if (new URL(route.request().url()).pathname !== researchPath) {
      await route.fallback()
      return
    }
    const body = route.request().postDataJSON() as Record<string, unknown>
    const model = models.find((item) => item.model_id === body.model_id)!
    researchCalls += 1
    const size = researchCalls === 1 ? 300_001 : 144_003
    const axis = size === 300_001 ? x : x3
    const payload = fixtureResult(body, model, size, axis, 100 + researchCalls)
    await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(payload) })
  })

  await page.goto('/')
  await expect(page.getByText('后端已连接')).toBeVisible()
  await page.locator('select[name="model"] option[value="crv12_306state"]').waitFor({ state: 'attached' })
  const responsePromise = page.waitForResponse((value) => new URL(value.url()).pathname === researchPath && value.request().method() === 'POST')
  await page.getByRole('button', { name: '计算理论光谱', exact: true }).click()
  expect((await responsePromise).ok()).toBe(true)
  await expect(page.getByRole('heading', { name: '氩 CR 理论光谱', exact: true })).toBeVisible()
  const chart = page.getByTestId('spectrum-chart')
  await expect(chart).toBeVisible()
  const renderedSingle = Number(await chart.getAttribute('data-rendered-points'))
  expect(renderedSingle).toBeGreaterThan(0)
  expect(renderedSingle).toBeLessThan(6000)
  const svg = page.getByRole('img', { name: '理论源谱' })
  await expect(svg).toBeVisible()
  await svg.hover({ position: { x: 500, y: 150 } })
  await expect(page.getByTestId('spectrum-hover-readout')).toContainText('λ =')
  await page.getByRole('button', { name: '切换为对数纵轴' }).click()
  await expect(page.getByRole('button', { name: '切换为线性纵轴' })).toBeVisible()
  await expect(page.getByText(/对数轴仅显示正强度点，非正值已跳过/)).toBeVisible()
  await page.getByRole('button', { name: '切换为线性纵轴' }).click()

  await page.getByRole('button', { name: '转到参数扫描与模型对照', exact: true }).click()
  await expect(page.getByRole('heading', { name: '参数扫描与模型对照', exact: true })).toBeVisible()
  await page.getByRole('checkbox', { name: /Fixture crv13_m10_explicit_560/ }).check()
  await expect(page.getByRole('checkbox', { name: /Fixture crv13_mcelroy250_internal_ar2/ })).toBeDisabled()
  await expect(page.getByText(/不可与已选模型混用：model_scope=internal_ar2_fixed_density_comparison/)).toBeVisible()
  await expect(page.getByRole('button', { name: /运行模型对照（3 个）/ })).toBeEnabled()
  const compareResponses: number[] = []
  page.on('response', (response) => {
    if (new URL(response.url()).pathname === researchPath && response.request().method() === 'POST') {
      compareResponses.push(response.status())
    }
  })
  await page.getByRole('button', { name: /运行模型对照（3 个）/ }).click()
  await expect(page.getByTestId('cr-comparison-table').locator('tbody tr')).toHaveCount(3, { timeout: 90_000 })
  await expect(page.getByRole('img', { name: '同工况多模型光谱叠加' })).toBeVisible()
  expect(compareResponses).toEqual([200, 200, 200])
  const overlay = page.getByTestId('spectrum-chart')
  const renderedOverlay = Number(await overlay.getAttribute('data-rendered-points'))
  expect(renderedOverlay).toBeGreaterThan(0)
  expect(renderedOverlay).toBeLessThan(9000)
  const legendButtons = page.getByRole('button', { name: /^隐藏曲线 / })
  await expect(legendButtons).toHaveCount(3)
  await legendButtons.nth(1).click()
  await expect(page.getByRole('button', { name: /^显示曲线 / })).toHaveCount(1)
  const renderedAfterHide = Number(await overlay.getAttribute('data-rendered-points'))
  expect(renderedAfterHide).toBeLessThan(renderedOverlay)
  await page.getByRole('button', { name: /^显示曲线 / }).click()
  expect(errors).toEqual([])
})

test('quasineutral Te scan uses backend-returned ne, exact high-precision requests and full scan export', async ({ page, request }) => {
  const catalog = await (await request.get(`${modelsPath}`)).json()
  const model = catalog.models.find((item: CatalogModel) => item.model_id === 'crv12_306state' && item.availability === 'available')
  test.skip(!model, 'crv12_306state backend model is unavailable on this host')
  await page.goto('/')
  await expect(page.getByText('后端已连接')).toBeVisible()
  await page.locator(`select[name="model"] option[value="crv12_306state"]`).waitFor({ state: 'attached' })
  await page.locator('select[name="model"]').selectOption('crv12_306state')
  await page.locator('select[name="mode"]').selectOption('quasineutral')
  await page.locator('input[name="te"]').fill('1.5')
  await page.locator('input[name="total"]').fill('1e18')
  await page.locator('input[name="min"]').fill('690')
  await page.locator('input[name="max"]').fill('711')
  await page.getByText('仪器模拟与输出选项', { exact: true }).click()
  await page.locator('select[name="forward_mode"]').selectOption('legacy')
  await page.locator('input[name="pixels"]').fill('64')
  await page.getByRole('checkbox', { name: '返回完整谱线表' }).uncheck()

  await page.getByRole('button', { name: '转到参数扫描与模型对照', exact: true }).click()
  await page.getByRole('button', { name: 'Te / ne 参数扫描', exact: true }).click()
  await expect(page.locator('select[name="scan-axis"] option[value="ne_m3"]')).toBeDisabled()
  await expect(page.getByText(/当前为准中性模式：开放 Te 扫描/)).toBeVisible()
  const values = page.locator('textarea[name="scan-values"]')
  await values.fill('1.2345678901234567, 1.734567890123456')
  const preview = page.getByTestId('cr-scan-plan-preview')
  await expect(preview).toContainText('Te=1.2345678901234567')
  await expect(preview).toContainText('Te=1.734567890123456')
  const bodies: Record<string, unknown>[] = []
  page.on('request', (req) => {
    if (new URL(req.url()).pathname === researchPath && req.method() === 'POST') {
      bodies.push(req.postDataJSON() as Record<string, unknown>)
    }
  })
  await page.getByRole('button', { name: '运行 2 点扫描', exact: true }).click()
  await expect(page.getByText('扫描完成', { exact: true })).toBeVisible({ timeout: 90_000 })
  expect(bodies).toHaveLength(2)
  for (const body of bodies) {
    expect(body.mode).toBe('quasineutral')
    expect(body.ne_m3).toBeNull()
  }
  expect(bodies[0].te_eV).toBe(1.2345678901234567)
  expect(bodies[1].te_eV).toBe(1.734567890123456)
  await expect(page.getByTestId('cr-scan-table').locator('tbody tr')).toHaveCount(2)
  await expect(page.getByTestId('cr-scan-relationship-chart')).toBeVisible()
  const downloadPromise = page.waitForEvent('download')
  await page.getByRole('button', { name: '导出扫描记录 JSON', exact: true }).click()
  const download = await downloadPromise
  const path = await download.path()
  const record = JSON.parse(await (await import('node:fs/promises')).readFile(path!, 'utf-8'))
  expect(record.schema_version).toBe('cr-scan-record/1.0.0')
  expect(record.status).toBe('valid')
  expect(record.axis).toBe('te_eV')
  expect(record.base_request.mode).toBe('quasineutral')
  expect(record.requests).toHaveLength(2)
  expect(record.requests[0].te_eV).toBe(1.2345678901234567)
  expect(record.requests[0].ne_m3).toBeNull()
  expect(record.points).toHaveLength(2)
  expect(record.points[0].status).toBe('completed')
  expect(record.points[0].ne_m3).toBeGreaterThan(0)
  expect(record.points[0].condition_identity).toMatch(/^[0-9a-f]{64}$/)
  expect(record.points[0].observation_identity).toMatch(/^[0-9a-f]{64}$/)
})

test('model switch preserves old result context and a reproduce mismatch never overwrites the archived result', async ({ page, request }) => {
  const catalog = await (await request.get(`${modelsPath}`)).json()
  const available = catalog.models.filter((item: CatalogModel) => item.availability === 'available' && item.supported_modes.includes('fixed_ne'))
  const first = available.find((item: CatalogModel) => item.model_id === 'crv12_306state') ?? available[0]
  const other = available.find((item: CatalogModel) => item.model_id !== first?.model_id)
  test.skip(!first || !other, 'requires two available fixed_ne backend models')
  await page.goto('/')
  await expect(page.getByText('后端已连接')).toBeVisible()
  await page.locator('select[name="model"]').selectOption(first.model_id)
  await page.locator('select[name="mode"]').selectOption('fixed_ne')
  if (first.temperature_nodes_eV?.length) await page.locator('select[name="te"]').selectOption('1.5')
  else await page.locator('input[name="te"]').fill('1.5')
  await page.locator('input[name="ne"]').fill('1e17')
  await page.locator('input[name="total"]').fill('1e18')
  await page.locator('input[name="min"]').fill('690')
  await page.locator('input[name="max"]').fill('711')
  await page.getByText('仪器模拟与输出选项', { exact: true }).click()
  await page.locator('select[name="forward_mode"]').selectOption('legacy')
  await page.locator('input[name="pixels"]').fill('64')
  await page.getByRole('checkbox', { name: '返回完整谱线表' }).uncheck()
  const calculate = page.waitForResponse((value) => new URL(value.url()).pathname === researchPath && value.request().method() === 'POST')
  await page.getByRole('button', { name: '计算理论光谱', exact: true }).click()
  const resultResponse = await calculate
  expect(resultResponse.ok(), await resultResponse.text()).toBe(true)
  const originalResult = await resultResponse.json()
  await expect(page.getByTestId('cr-result-context')).toContainText(first.model_id)
  await page.locator('select[name="model"]').selectOption(other.model_id)
  await expect(page.getByText(/结果条件与当前草稿不同（保留显示）/)).toBeVisible()
  await expect(page.getByTestId('cr-result-context')).toContainText(first.model_id)
  await expect(page.getByTestId('cr-result-context')).not.toContainText(`模型标识 ${other.model_id}`)
  await expect(page.getByRole('img', { name: '理论源谱' })).toBeVisible()

  const saveResponsePromise = page.waitForResponse((value) => new URL(value.url()).pathname === runsPath && value.request().method() === 'POST')
  await page.getByRole('button', { name: '保存到结果', exact: true }).click()
  const saveResponse = await saveResponsePromise
  expect(saveResponse.ok(), await saveResponse.text()).toBe(true)
  const saved = await saveResponse.json()
  await page.getByRole('button', { name: '数据与结果', exact: true }).click()
  await expect(page.getByTestId('cr-saved-runs-table').getByText(saved.run_id, { exact: false }).first()).toBeVisible()
  await page.route(`**${runsPath}/${saved.run_id}/verify`, async (route) => {
    const archived = saved
    const identity = {
      model_id: archived.model_id, model_version: archived.model_version,
      dataset_sha256: archived.dataset_sha256, dataset_schema_version: archived.dataset_schema_version,
      snapshot_id: archived.snapshot_id, condition_identity: archived.condition_identity,
      observation_identity: archived.observation_identity, input: archived.input,
      model_scope: 'full_coupled_cr', temperature_evaluation: archived.temperature_evaluation,
      asset_resolution_mode: archived.asset_resolution_mode,
    }
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({
        run_id: archived.run_id, verified: false, identity_matched: true, numerical_matched: false,
        quality_matched: true, provenance_matched: true, identity_mismatches: [],
        numerical_mismatches: ['fractions', 'theory_radiance_W_m2_sr_nm'], quality_mismatches: [],
        provenance_mismatches: [], archived_identity: identity, recomputed_identity: identity,
        archived_result_content_sha256: archived.result_content_sha256,
        recomputed_result_content_sha256: 'different-content-hash',
        archived_asset_resolution_mode: archived.asset_resolution_mode,
        recomputed_asset_resolution_mode: archived.asset_resolution_mode,
      }),
    })
  })
  await page.getByRole('button', { name: '复算验证', exact: true }).click()
  const anomaly = page.getByTestId('cr-reproduction-anomaly')
  await expect(anomaly).toBeVisible()
  await expect(anomaly).toContainText('异常复算记录（独立保存，未写入已验证运行记录')
  await expect(anomaly).toContainText('数值不一致字段：fractions、theory_radiance_W_m2_sr_nm')
  await expect(page.getByRole('button', { name: '下载结果 JSON', exact: true })).toBeVisible()
  await expect(page.getByText(/复算通过（身份\\+数值\\+质量）/)).toHaveCount(0)
  const downloadPromise = page.waitForEvent('download')
  await page.getByRole('button', { name: '下载结果 JSON', exact: true }).click()
  const download = await downloadPromise
  const path = await download.path()
  const downloaded = JSON.parse(await (await import('node:fs/promises')).readFile(path!, 'utf-8'))
  expect(downloaded.observation_identity).toBe(originalResult.observation_identity)
})

test('failed scan point selection shows the failure itself and never borrows the last successful spectrum', async ({ page, request }) => {
  const catalog = await (await request.get(`${modelsPath}`)).json()
  const model = catalog.models.find((item: CatalogModel) => item.model_id === 'crv12_306state' && item.availability === 'available')
  test.skip(!model, 'crv12_306state backend model is unavailable on this host')
  await page.route(`**${researchPath}`, async (route) => {
    if (new URL(route.request().url()).pathname !== researchPath) {
      await route.fallback()
      return
    }
    const body = route.request().postDataJSON() as Record<string, unknown>
    if (body.te_eV === 1.75) {
      await route.fulfill({ status: 422, contentType: 'application/json', body: JSON.stringify({ detail: 'synthetic point failure' }) })
      return
    }
    await route.continue()
  })
  await page.goto('/')
  await expect(page.getByText('后端已连接')).toBeVisible()
  await page.locator('select[name="model"] option[value="crv12_306state"]').waitFor({ state: 'attached' })
  await page.locator('select[name="model"]').selectOption('crv12_306state')
  await page.locator('select[name="mode"]').selectOption('fixed_ne')
  await page.locator('input[name="te"]').fill('1.5')
  await page.locator('input[name="ne"]').fill('1e17')
  await page.locator('input[name="total"]').fill('1e18')
  await page.locator('input[name="min"]').fill('690')
  await page.locator('input[name="max"]').fill('711')
  await page.getByText('仪器模拟与输出选项', { exact: true }).click()
  await page.locator('select[name="forward_mode"]').selectOption('legacy')
  await page.locator('input[name="pixels"]').fill('64')
  await page.getByRole('checkbox', { name: '返回完整谱线表' }).uncheck()
  await page.getByRole('button', { name: '转到参数扫描与模型对照', exact: true }).click()
  await page.getByRole('button', { name: 'Te / ne 参数扫描', exact: true }).click()
  await page.locator('textarea[name="scan-values"]').fill('1.5, 1.75')
  await page.getByRole('button', { name: '运行 2 点扫描', exact: true }).click()
  await expect(page.getByText('存在失败点', { exact: true })).toBeVisible({ timeout: 90000 })
  const rows = page.getByTestId('cr-scan-table').locator('tbody tr')
  await expect(rows).toHaveCount(2)
  await expect(rows.nth(0)).toContainText('已完成')
  await expect(rows.nth(1)).toContainText('失败')
  await rows.nth(1).click()
  await expect(page.getByText(/扫描值 1\.75 计算失败：synthetic point failure/)).toBeVisible()
  await expect(page.getByRole('heading', { name: '所选扫描点光谱', exact: true })).toHaveCount(0)
  await expect(rows.nth(0)).not.toHaveClass(/bg-\[#e8f2f2\]/)
  await expect(rows.nth(1)).toHaveClass(/bg-\[#e8f2f2\]/)
})
