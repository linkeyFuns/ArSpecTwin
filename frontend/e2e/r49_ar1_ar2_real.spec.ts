import { readFile } from 'node:fs/promises'
import { expect, test } from '@playwright/test'

const endpoint = '/api/scene-lab/virtual/coupled-cr/research'

test('R4.9.1 registered candidate matches CLI and supports archive and scan', async ({ page, request }, testInfo) => {
  const path = process.env.ARSPECTWIN_R491_CLI_RESULT
  test.skip(!path, 'requires independently generated CLI result and local R4.9.1 asset')
  test.setTimeout(240_000)
  const cli = JSON.parse(await readFile(path!, 'utf-8'))
  const catalog = await request.get('/api/scene-lab/virtual/coupled-cr/models')
  expect(catalog.ok()).toBe(true)
  const { models, default_model_id: defaultModel } = await catalog.json()
  expect(defaultModel).toBe('crv12_306state')
  expect(models.find((model: { model_id: string }) => model.model_id === cli.model_id)).toMatchObject({
    role: 'explicit_research_candidate', availability: 'available', dataset_sha256: cli.dataset_sha256,
  })

  await page.goto('/')
  await expect(page.getByText('后端已连接')).toBeVisible()
  await page.locator('select[name="model"]').selectOption(cli.model_id)
  await page.locator('select[name="te"]').selectOption(String(cli.input.te_eV))
  await page.locator('input[name="ne"]').fill(String(cli.input.ne_m3))
  await page.locator('input[name="total"]').fill(String(cli.input.total_ar_m3))
  await page.locator('input[name="min"]').fill(String(cli.input.min_nm))
  await page.locator('input[name="max"]').fill(String(cli.input.max_nm))
  await page.getByText('仪器模拟与输出选项', { exact: true }).click()
  await page.locator('select[name="forward_mode"]').selectOption('observe')
  await page.locator('input[name="pixels"]').fill(String(cli.input.pixel_count))

  const calculation = page.waitForResponse(response =>
    new URL(response.url()).pathname === endpoint && response.request().method() === 'POST',
  )
  await page.getByRole('button', { name: '计算理论光谱', exact: true }).click()
  const resultResponse = await calculation
  expect(resultResponse.ok(), `research endpoint HTTP ${resultResponse.status()}`).toBe(true)
  await page.getByRole('button', { name: '粒子分数与关键线', exact: true }).click()
  await expect(page.getByText('新增跨价态过程通量（m⁻³ s⁻¹）', { exact: true })).toBeVisible()
  const download = page.waitForEvent('download')
  await page.getByRole('button', { name: '下载结果 JSON' }).click()
  const resultPath = testInfo.outputPath('r491-browser-result.json')
  await (await download).saveAs(resultPath)
  const result = JSON.parse(await readFile(resultPath, 'utf-8'))
  expect(result.applicability_status).toBe('VARIANT_OR_MODEL_HAS_NO_DOMAIN_EVIDENCE')
  expect(result.lines).toHaveLength(87519)
  expect(Object.keys(result.process_fluxes_m3_s)).toHaveLength(9)
  for (const field of ['condition_identity', 'observation_identity', 'dataset_sha256', 'fractions',
    'populations_m3', 'theory_radiance_W_m2_sr_nm', 'instrument_expected_counts', 'process_fluxes_m3_s']) {
    expect(result[field], field).toEqual(cli[field])
  }
  await page.getByRole('tab', { name: '虚拟仪器谱' }).click()
  await expect(page.getByRole('img', { name: '仪器期望计数' })).toBeVisible()

  const saving = page.waitForResponse(response =>
    new URL(response.url()).pathname === `${endpoint}/runs` && response.request().method() === 'POST',
  )
  await page.getByRole('button', { name: '保存到结果', exact: true }).click()
  const saved = await saving
  expect(saved.ok(), `archive endpoint HTTP ${saved.status()}`).toBe(true)
  await expect(page.getByText(/已完整归档到受控本地运行目录/)).toBeVisible()
  const { runs } = await (await request.get(`${endpoint}/runs`)).json()
  const run = runs.find((item: { observation_identity: string }) =>
    item.observation_identity === cli.observation_identity,
  )
  expect(run?.run_id).toMatch(/^[0-9a-f]{12}$/)
  const replay = await request.post(`${endpoint}/runs/${run.run_id}/verify`)
  expect(replay.ok(), await replay.text()).toBe(true)
  expect(await replay.json()).toMatchObject({ verified: true, provenance_matched: true })

  await page.getByRole('button', { name: '转到参数扫描与模型对照', exact: true }).click()
  await page.getByRole('button', { name: 'Te / ne 参数扫描', exact: true }).click()
  await page.locator('textarea[name="scan-values"]').fill('1.25, 1.5')
  await page.getByRole('button', { name: '运行 2 点扫描', exact: true }).click()
  await expect(page.getByText('扫描完成', { exact: true })).toBeVisible({ timeout: 120_000 })
  await expect(page.getByTestId('cr-scan-table').locator('tbody tr')).toHaveCount(2)
  const scanDownload = page.waitForEvent('download')
  await page.getByRole('button', { name: '导出扫描记录 JSON', exact: true }).click()
  const scanPath = testInfo.outputPath('r491-scan.json')
  await (await scanDownload).saveAs(scanPath)
  const scan = JSON.parse(await readFile(scanPath, 'utf-8'))
  expect(scan.base_request.model_id).toBe(cli.model_id)
  expect(scan.requests.map((entry: { te_eV: number }) => entry.te_eV)).toEqual([1.25, 1.5])

  await page.getByRole('button', { name: '同工况模型对照', exact: true }).click()
  const checked = page.locator('fieldset input[type="checkbox"]:checked')
  while (await checked.count()) await checked.first().uncheck()
  await page.getByRole('checkbox', { name: /R4.9.1 Ar I \/ Ar II research candidate/ }).check()
  await page.getByRole('checkbox', { name: /R4.4 Top-25 Ar II internal-network control/ }).check()
  await page.getByRole('button', { name: '运行模型对照（2 个）' }).click()
  await expect(page.getByRole('heading', { name: '模型对照指标表（2 完成 / 0 失败）' }))
    .toBeVisible({ timeout: 120_000 })
  await expect(page.getByRole('img', { name: '同工况多模型光谱叠加' })).toBeVisible()
})
