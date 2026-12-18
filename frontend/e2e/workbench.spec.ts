import { expect, test, type Page, type Response } from '@playwright/test'

const virtual = '/api/scene-lab/virtual'
const sourceEndpoint = `${virtual}/spec/synthesize`
const observationEndpoint = `${virtual}/spec/observe`
const workspaces = ['科学模拟', '光谱分析', '虚拟实验', '数据与结果', '实验与系统']

const responseFor = (page: Page, path: string) => page.waitForResponse(
  (response) => new URL(response.url()).pathname === path && response.request().method() === 'POST',
)

async function checkedJson(response: Response) {
  expect(response.ok(), await response.text()).toBe(true)
  return response.json()
}

async function openN2(page: Page) {
  await page.goto('/')
  await expect(page.getByText('后端已连接')).toBeVisible()
  const nav = page.getByRole('navigation', { name: '科研工作区' })
  await expect(nav.getByRole('button')).toHaveText(workspaces)
  const preset = page.getByLabel('科研预设模板（快速初始化）')
  await expect(preset).toBeEnabled()
  await preset.selectOption('n2_sps')
  const temperature = page.getByLabel('转动温度 T_rot (K)', { exact: true })
  await expect(temperature).toBeVisible()
  return temperature
}

test('keeps a newer real spectrum across an out-of-order response and restores its archive', async ({ page }) => {
  const temperature = await openN2(page)
  const synthesis = page.getByRole('button', { name: '合成物理源谱', exact: true })
  const coupling = page.getByLabel('分子精细结构耦合')
  await coupling.selectOption('exact_3pi_triplet_reference')
  const compatibility = responseFor(page, `${virtual}/spec/check-compatibility`)
  await page.getByRole('button', { name: /预检/ }).click()
  expect((await checkedJson(await compatibility)).compatible).toBe(true)
  await coupling.selectOption('hund_case_b_spin_summed')
  await temperature.fill('640')
  const firstArrived = Promise.withResolvers<void>()
  const releaseFirst = Promise.withResolvers<void>()
  const firstDelivered = Promise.withResolvers<void>()
  let olderDigest = ''
  await page.route(`**${sourceEndpoint}`, async (route) => {
    const response = await route.fetch()
    const payload = await response.json()
    if (route.request().postDataJSON().scientific_spec.population_model.rotational_temperature_K === 640) {
      olderDigest = payload.spectrum_sha256
      firstArrived.resolve()
      await releaseFirst.promise
      await route.fulfill({ response })
      firstDelivered.resolve()
    } else {
      await route.fulfill({ response })
    }
  })
  await synthesis.click()
  try {
    await firstArrived.promise
    await temperature.fill('760')
    await expect(page.getByText(/源谱结果已过期/)).toBeVisible()
    await page.getByRole('checkbox', { name: /归档本次纯物理源谱/ }).check()
    const newerResponse = responseFor(page, sourceEndpoint)
    await synthesis.click()
    const newer = await checkedJson(await newerResponse)
    expect(newer.spectrum_sha256).not.toBe(olderDigest)
    expect(newer.experimental_validation).toBe(false)
    await expect(page.getByText(newer.physics_cache_id, { exact: true })).toBeVisible()
    releaseFirst.resolve()
    await firstDelivered.promise
    await expect(page.getByText(newer.physics_cache_id, { exact: true })).toBeVisible()

    await temperature.fill('820')
    await expect(page.getByRole('heading', { name: /物理源谱结果/ })).toHaveCount(0)
    await page.getByRole('button', { name: '数据与结果', exact: true }).click()
    await page.getByRole('button', { name: `恢复配置 ${newer.run_id}` }).click()
    await expect(page.getByText(`已恢复 ${newer.run_id} 的配置，可重新计算。`)).toBeVisible()
    await page.getByRole('button', { name: '查看恢复的科研配置' }).click()
    await expect(temperature).toHaveValue('760')
    await expect(page.getByRole('heading', { name: /物理源谱结果/ })).toHaveCount(0)
  } finally {
    releaseFirst.resolve()
  }
})

test('edits calibrated fixture provenance, recovers from invalid observe, and scans through the backend', async ({ page, request }) => {
  const id = 'software-fixture-calibration'
  const presets = await (await request.get(`${virtual}/presets`)).json()
  const base = presets.builtin_presets.find((preset: { config_id: string }) => preset.config_id === 'array-standard-v08')
  const config = Object.fromEntries(Object.entries(base).map(([key, value]) => [
    key,
    value && typeof value === 'object' && 'source' in value && value.source !== 'unknown'
      ? { ...value, source: 'calibrated', source_ref: 'browser-software-fixture', is_assumption: false, reviewed: true }
      : value,
  ]))
  const seeded = await request.post(`${virtual}/configs`, { data: {
    config_id: id,
    config: { ...config, label: '仅供浏览器测试的合成配置', mode: 'calibrated', band_min_nm: 335, band_max_nm: 378 },
  } })
  expect(seeded.ok(), await seeded.text()).toBe(true)
  await openN2(page)
  await page.getByRole('button', { name: '虚拟实验', exact: true }).click()
  await page.getByText(/保存与加载自定义仪器配置/).click()
  await page.getByRole('listitem').filter({ hasText: id }).getByRole('button', { name: '加载' }).click()
  await expect(page.getByText(/已加载已保存仪器配置/)).toContainText(id)
  const fwhm = page.getByLabel(/仪器线型 FWHM/)
  await expect(page.getByText('标定', { exact: true })).toBeVisible()
  await fwhm.fill('0.23')
  await expect(page.getByText('用户输入 · 原标定已失效')).toBeVisible()
  await page.getByRole('checkbox', { name: '归档本次观测运行' }).check()

  const observe = page.getByRole('button', { name: '执行虚拟仪器观测' })
  await fwhm.fill('-1')
  const rejected = responseFor(page, observationEndpoint)
  await observe.click()
  expect((await rejected).status()).toBe(422)
  await expect(page.getByRole('alert')).toBeVisible()
  await fwhm.fill('0.23')
  const accepted = responseFor(page, observationEndpoint)
  await observe.click()
  const observed = await checkedJson(await accepted)
  expect(observed.run_id).toMatch(/^[0-9a-f]{12}$/)
  expect(observed.instrument_enabled).toBe(true)
  expect(observed.experimental_validation).toBe(false)
  await expect(page.getByRole('heading', { name: '虚拟观测结果' })).toBeVisible()
  const archived = await (await request.get(`${virtual}/runs/${observed.run_id}/configuration`)).json()
  expect(archived.instrument.mode).toBe('parametric')
  expect(archived.instrument.ilsf_fwhm_nm).toMatchObject({
    value: 0.23, source: 'user_defined', reviewed: false, is_assumption: true,
    previous_evidence: { source: 'calibrated', reviewed: true },
  })

  const customId = 'browser-edited-configuration'
  await page.getByLabel('配置标识 (config_id)').fill(customId)
  await page.getByRole('button', { name: '保存当前仪器配置' }).click()
  const saved = page.getByRole('listitem').filter({ hasText: customId })
  await expect(saved).toBeVisible()
  await fwhm.fill('0.31')
  await saved.getByRole('button', { name: '加载' }).click()
  await expect(fwhm).toHaveValue('0.23')
  await expect(page.getByText(/已加载已保存仪器配置/)).toContainText(customId)

  await page.getByRole('button', { name: '双轴参数扫描' }).click()
  await expect(page.getByLabel('扫描物理参数')).toHaveValue('n2_rotational_temperature_K')
  const values = page.getByLabel(/参数取值列表/)
  await values.fill('630, 错误, 750')
  const runSweep = page.getByRole('button', { name: '运行双轴参数扫描' })
  await expect(runSweep).toBeDisabled()
  await values.fill('630, 750')
  await page.getByRole('checkbox', { name: /归档扫描数据集/ }).check()
  const swept = responseFor(page, `${virtual}/sweep`)
  await runSweep.click()
  const sweep = await checkedJson(await swept)
  expect(sweep.physical_synthesis_count).toBe(2)
  expect(sweep.leakage_audit.passed).toBe(true)
  const manifest = await (await request.get(`/api/run/manifests/sweep/${sweep.run_id}`)).json()
  expect(manifest.code_identity.source_tree_sha256).toMatch(/^sha256:[0-9a-f]{64}$/)
  expect(manifest.data_provenance.n2_sps_catalog).toMatch(/^sha256:[0-9a-f]{64}$/)
  await expect(page.getByText('通过 (PASS)')).toBeVisible()
  await values.fill('650, 770')
  await expect(page.getByText(/扫描结果已过期/)).toBeVisible()
  await page.getByRole('button', { name: '实验与系统', exact: true }).click()
  await expect(page.getByRole('heading', { name: '实验与系统', exact: true })).toBeVisible()
  await page.getByRole('button', { name: '虚拟实验', exact: true }).click()
  await page.getByRole('button', { name: '双轴参数扫描' }).click()
  await expect(values).toHaveValue('650, 770')
  await expect(page.getByText(/扫描结果已过期/)).toBeVisible()
})
