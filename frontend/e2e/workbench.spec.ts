import { expect, test, type Page, type Response } from '@playwright/test'

const virtual = '/api/scene-lab/virtual'
const sourceEndpoint = `${virtual}/spec/synthesize`
const observationEndpoint = `${virtual}/spec/observe`
const workspaces = ['氩 CR 模拟', '参数扫描与模型对照', '光谱分析', '数据与结果', '系统与高级功能']
const SOURCE_TAB = '高级源谱合成（ScientificModelSpec）'
const VIRTUAL_TAB = '虚拟实验（高级）'
const FIXTURE_TAB = '合成 CR 测试夹具'
const SYSTEM_TAB = '系统状态与实验门禁'

async function openAdvanced(page: Page, tab: string) {
  await page.getByRole('button', { name: '系统与高级功能', exact: true }).click()
  await page.getByRole('button', { name: tab, exact: true }).click()
}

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
  await openAdvanced(page, SOURCE_TAB)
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
    await page.getByRole('button', { name: '运行归档与确定性重放', exact: true }).click()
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
  await openAdvanced(page, VIRTUAL_TAB)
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
  await values.fill('149, 750')
  await expect(page.getByText('扫描取值超出当前参数的可执行范围。')).toBeVisible()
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
  await openAdvanced(page, SYSTEM_TAB)
  await expect(page.getByRole('heading', { name: '系统与高级功能', exact: true })).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Ar I / Ar II 耦合 CR 数据就绪状态' })).toBeVisible()
  await expect(page.getByText('未开放计算', { exact: true })).toBeVisible()
  await expect(page.getByText('等待授权', { exact: true }).first()).toBeVisible()
  await openAdvanced(page, VIRTUAL_TAB)
  await page.getByRole('button', { name: '双轴参数扫描' }).click()
  await expect(values).toHaveValue('650, 770')
  await expect(page.getByText(/扫描结果已过期/)).toBeVisible()
})

test('preserves a saved response axis across source medium changes', async ({ page, request }) => {
  const cfgs = await (await request.get(`${virtual}/presets`)).json()
  const base = cfgs.builtin_presets.find((item: { config_id: string }) => item.config_id === 'array-standard-v08')
  const id = 'browser-vacuum-response-fixture'
  const curve = {
    wavelength_nm: [330, 357, 390], values: [0.05, 0.95, 0.05],
    source: 'calibrated', source_ref: 'software-fixture', is_assumption: false, reviewed: true,
  }
  const config = { ...base, config_id: id, band_min_nm: 335, band_max_nm: 378, relative_response: curve }
  expect((await request.post(`${virtual}/configs`, { data: { config_id: id, config } })).status()).toBe(200)
  await openN2(page)
  const savedSpec = await (await request.get(`${virtual}/preset-spec/n2_sps`)).json()
  const vacuum = { ...savedSpec, spectral_representation: { ...savedSpec.spectral_representation, wavelength_medium: 'vacuum' } }
  const air = { ...vacuum, spectral_representation: { ...vacuum.spectral_representation, wavelength_medium: 'air' } }
  const matched = await request.post(observationEndpoint, { data: { scientific_spec: vacuum, instrument: config } })
  expect(matched.ok(), await matched.text()).toBe(true)
  const mismatched = await request.post(observationEndpoint, { data: { scientific_spec: air, instrument: config } })
  expect(mismatched.status()).toBe(422)
  expect((await mismatched.json()).detail).toContain('波长介质')
  const wrongWindow = await request.post(`${virtual}/adapt-instrument-window`, { data: {
    source_min_nm: 330, source_max_nm: 390, source_wavelength_medium: 'air', instrument: config,
  } })
  expect(wrongWindow.status()).toBe(422)

  await page.getByLabel(/波长介质/).selectOption('air')
  await openAdvanced(page, VIRTUAL_TAB)
  await page.getByText(/保存与加载自定义仪器配置/).click()
  await page.getByRole('listitem').filter({ hasText: id }).getByRole('button', { name: '加载' }).click()
  await expect(page.getByText(/仪器保留原波长介质/)).toBeVisible()
  await expect(page.getByRole('button', { name: '执行虚拟仪器观测' })).toBeDisabled()
  await expect(page.getByRole('button', { name: '适配源谱窗口', exact: true })).toBeDisabled()
  const copyId = 'browser-vacuum-response-copy'
  await page.getByLabel('配置标识 (config_id)').fill(copyId)
  const savedCopy = responseFor(page, `${virtual}/configs`)
  await page.getByRole('button', { name: '保存当前仪器配置' }).click()
  const copy = await checkedJson(await savedCopy)
  expect(copy.config.wavelength_medium).toBe('vacuum')
  expect(copy.config.relative_response).toMatchObject(curve)

  await openAdvanced(page, SOURCE_TAB)
  await page.getByLabel(/波长介质/).selectOption('vacuum')
  await openAdvanced(page, VIRTUAL_TAB)
  const outcome = responseFor(page, observationEndpoint)
  await page.getByRole('button', { name: '执行虚拟仪器观测' }).click()
  const actual = await checkedJson(await outcome)
  expect(actual.expected_observation).toEqual((await matched.json()).expected_observation)
})

test('retires mismatched or unreferenced optical bandwidths on load', async ({ page, request }) => {
  await openN2(page)
  await openAdvanced(page, VIRTUAL_TAB)
  await page.getByText(/光栅光学参数推导/).click()
  const derived = responseFor(page, `${virtual}/derive-optics-for-source`)
  await page.getByRole('button', { name: '推导并写入 FWHM' }).click()
  const original = await checkedJson(await derived)
  const fwhm = page.getByLabel(/仪器线型 FWHM/)
  await expect(fwhm).toHaveValue(String(original.slit_bandpass_nm.value))
  await page.getByText(/保存与加载自定义仪器配置/).click()
  const configId = 'browser-derived-bandpass'
  await page.getByLabel('配置标识 (config_id)').fill(configId)
  await page.getByRole('button', { name: '保存当前仪器配置' }).click()
  await expect(page.getByRole('listitem').filter({ hasText: configId })).toBeVisible()

  await openAdvanced(page, SOURCE_TAB)
  await page.getByLabel(/终止波长 \(nm\)/).fill('385')
  await openAdvanced(page, VIRTUAL_TAB)
  await page.getByText(/保存与加载自定义仪器配置/).click()
  await page.getByRole('listitem').filter({ hasText: configId }).getByRole('button', { name: '加载' }).click()
  await expect(page.getByText(/光学推导与当前源谱不匹配/)).toBeVisible()
  await expect(fwhm).toHaveValue('')

  const presets = await (await request.get(`${virtual}/presets`)).json()
  const base = presets.builtin_presets.find((preset: { config_id: string }) => preset.config_id === 'array-standard-v08')
  const legacyId = 'browser-v092-unreferenced-bandpass'
  const seeded = await request.post(`${virtual}/configs`, { data: {
    config_id: legacyId,
    config: {
      ...base, band_min_nm: 335, band_max_nm: 378, optics_geometry: null,
      ilsf_fwhm_nm: { value: 0.082, unit: 'nm', source: 'physics_estimated', source_ref: '' },
    },
  } })
  expect(seeded.ok(), await seeded.text()).toBe(true)
  await page.reload()
  await expect(page.getByText('后端已连接')).toBeVisible()
  await openAdvanced(page, VIRTUAL_TAB)
  await page.getByText(/保存与加载自定义仪器配置/).click()
  await page.getByRole('listitem').filter({ hasText: legacyId }).getByRole('button', { name: '加载' }).click()
  await expect(page.getByText(/旧仪器配置的推导带宽缺少来源和参考波长/)).toBeVisible()
  await expect(fwhm).toHaveValue('')
})

// Synthetic form fixture values for the charge-ledger preflight and sweep-axis UI checks.
test('checks charge constraints in the model editor and removes dependent sweep axes', async ({ page }) => {
  await page.goto('/')
  await expect(page.getByText('后端已连接')).toBeVisible()
  await openAdvanced(page, SOURCE_TAB)
  const preset = page.getByLabel('科研预设模板（快速初始化）')
  await expect(preset).toBeEnabled()
  await preset.selectOption('ar_discharge_dcms')
  await page.getByLabel('中性氩密度 n_Ar (m⁻³)').fill('1e20')
  await page.getByLabel('Ar II / Ar I 密度比', { exact: true }).fill('0.01')
  await page.getByLabel(/声明总氩密度/).fill('1.01e20')
  await page.getByLabel(/电荷约束模式/).selectOption('require_quasineutral_argon_only')
  const electron = page.getByLabel(/电子密度 n_e/)
  await electron.fill('2e18')
  const preflight = page.getByRole('button', { name: '兼容性预检', exact: true })
  await preflight.click()
  await expect(page.getByText(/准中性账本不一致/)).toBeVisible()
  await electron.fill('1e18')
  await preflight.click()
  await expect(page.getByText('兼容性预检通过', { exact: true })).toBeVisible()
  await openAdvanced(page, VIRTUAL_TAB)
  await page.getByRole('button', { name: '双轴参数扫描' }).click()
  const axis = page.getByLabel('扫描物理参数')
  await expect(axis.locator('option[value="excitation_temperature_eV"]')).toHaveCount(1)
  await expect(axis.locator('option[value="ar_ii_to_ar_i_density_ratio"]')).toHaveCount(0)
  await expect(axis.locator('option[value="electron_density_m3"]')).toHaveCount(0)
  await expect(page.getByText('准中性模式下，Ar II 丰度和电子密度不能独立扫描。')).toBeVisible()
})

test('keeps abundance conversion and diagnostic results paired with the active draft', async ({ page }) => {
  await page.goto('/')
  await expect(page.getByText('后端已连接')).toBeVisible()
  await openAdvanced(page, SOURCE_TAB)
  const preset = page.getByLabel('科研预设模板（快速初始化）')
  await expect(preset).toBeEnabled()
  await preset.selectOption('ar_discharge_dcms')
  const ratio = page.getByLabel('Ar II / Ar I 密度比', { exact: true })
  const delayed = Promise.withResolvers<void>()
  const release = Promise.withResolvers<void>()
  const delivered = Promise.withResolvers<void>()
  await page.route(`**${virtual}/convert-ar-ii-abundance`, async (route) => {
    const response = await route.fetch()
    if (route.request().postDataJSON().value === 0.1) {
      delayed.resolve()
      await release.promise
      await route.fulfill({ response })
      delivered.resolve()
    } else {
      await route.fulfill({ response })
    }
  })
  await ratio.fill('0.1')
  try {
    await delayed.promise
    await ratio.fill('0.5')
    const note = page.getByText(/f_ion = 0\.3333/)
    await expect(note).toBeVisible()
    release.resolve()
    await delivered.promise
    await expect(note).toBeVisible()
    await page.getByLabel('Ar II 丰度输入口径').selectOption('ionization_fraction')
    await expect(page.getByLabel('单电离分数 f_ion', { exact: true })).toHaveValue(/^0\.333333/)
  } finally {
    release.resolve()
  }

  await page.getByRole('button', { name: '光谱分析', exact: true }).click()
  const fitTab = page.getByRole('button', { name: '合成单线轮廓拟合', exact: true })
  await fitTab.click()
  const center = page.getByLabel('真值中心波长 (nm)')
  await center.fill('755')
  const fit = responseFor(page, '/api/diagnostics/fit-line')
  await page.getByRole('button', { name: '执行单线拟合', exact: true }).click()
  expect((await checkedJson(await fit)).true_center_nm).toBe(755)
  await expect(page.getByText('真值 755.00000')).toBeVisible()
  await center.fill('758')
  await expect(page.getByText('单线拟合结果已过期，请重新计算。')).toBeVisible()
  await expect(page.getByText('真值 755.00000')).toHaveCount(0)
  await openAdvanced(page, SOURCE_TAB)
  await page.getByRole('button', { name: '光谱分析', exact: true }).click()
  await fitTab.click()
  await expect(center).toHaveValue('758')
  await expect(page.getByText('真值 755.00000')).toHaveCount(0)

  await openAdvanced(page, SOURCE_TAB)
  await preset.selectOption('transient_ar_i')
  const timing = page.getByLabel(/时间轴节点 time_s/)
  const originalTiming = await timing.inputValue()
  await timing.fill('0, 错误, 0.000001')
  await timing.press('Tab')
  await expect(page.getByRole('alert').filter({ hasText: '请至少输入两个有效数值。' })).toBeVisible()
  const synth = page.getByRole('button', { name: '合成物理源谱', exact: true })
  await expect(synth).toBeDisabled()
  await timing.fill(originalTiming)
  await timing.press('Tab')
  await expect(synth).toBeEnabled()
})

// Synthetic UI fixture: values are injected into intercepted responses only to verify
// read-only rendering of the backend composition_inventory contract. No physics is computed here.
const SYNTHETIC_COMPOSITION_INVENTORY = {
  population_model: 'independent_species_boltzmann',
  ar_ii_abundance_parameterization: 'density_ratio',
  ar_ii_excitation_temperature_eV: 1.8,
  charge_balance_mode: 'require_quasineutral_argon_only',
  quasineutral_enforced: true,
  argon_density_m3: 1e20,
  ion_density_m3: 1e18,
  total_argon_density_m3: 1.01e20,
  declared_total_argon_density_m3: 1.01e20,
  required_electron_density_m3: 1e18,
  input_electron_density_m3: 1e18,
  argon_nuclei_residual_m3: 0,
  charge_number_residual_m3: 0,
  nuclei_consistent: true,
  quasineutral_consistent: true,
  consistent: true,
  assumption_note: '合成 UI 夹具：独立布居假设下的代数总氩/电荷账本；不是电离动力学，不闭合能量收支。',
}

test('renders injected synthetic composition inventory fixture read-only in source and observation panels', async ({ page }) => {
  await openN2(page)
  const synthesis = page.getByRole('button', { name: '合成物理源谱', exact: true })

  const realResponse = responseFor(page, sourceEndpoint)
  await synthesis.click()
  const realPayload = await checkedJson(await realResponse)
  expect(realPayload.composition_inventory ?? null).toBeNull()
  await expect(page.getByRole('heading', { name: /物理源谱结果/ })).toBeVisible()
  await expect(page.getByRole('heading', { name: /组成与电荷账本摘要/ })).toHaveCount(0)

  const sourcePattern = `**${sourceEndpoint}`
  await page.route(sourcePattern, async (route) => {
    const response = await route.fetch()
    const payload = await response.json()
    await route.fulfill({
      status: response.status(),
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify({ ...payload, composition_inventory: SYNTHETIC_COMPOSITION_INVENTORY }),
    })
  })
  const injectedResponse = responseFor(page, sourceEndpoint)
  await synthesis.click()
  await checkedJson(await injectedResponse)
  await page.unroute(sourcePattern)

  await expect(page.getByRole('heading', { name: /组成与电荷账本摘要/ })).toBeVisible()
  await expect(page.getByText('已启用的组成约束通过', { exact: true })).toBeVisible()
  await expect(page.getByText('满足准中性', { exact: true })).toBeVisible()
  await expect(page.getByText('强制准中性账本').first()).toBeVisible()
  await expect(page.getByText('1.010e+20 m⁻³').first()).toBeVisible()
  await expect(page.getByText(SYNTHETIC_COMPOSITION_INVENTORY.assumption_note)).toBeVisible()

  await openAdvanced(page, VIRTUAL_TAB)
  const observePattern = `**${observationEndpoint}`
  const independentInventory = {
    ...SYNTHETIC_COMPOSITION_INVENTORY,
    charge_balance_mode: 'independent',
    quasineutral_enforced: false,
    input_electron_density_m3: 2e18,
    charge_number_residual_m3: -1e18,
    quasineutral_consistent: false,
  }
  await page.route(observePattern, async (route) => {
    const response = await route.fetch()
    const payload = await response.json()
    await route.fulfill({
      status: response.status(),
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify({ ...payload, composition_inventory: independentInventory }),
    })
  })
  const observedResponse = responseFor(page, observationEndpoint)
  await page.getByRole('button', { name: '执行虚拟仪器观测' }).click()
  const observed = await checkedJson(await observedResponse)
  await page.unroute(observePattern)

  expect(observed.composition_inventory?.consistent).toBe(true)
  await expect(page.getByRole('heading', { name: '虚拟观测结果' })).toBeVisible()
  await expect(page.getByRole('heading', { name: /组成与电荷账本摘要/ })).toHaveCount(1)
  await expect(page.getByText('已启用的组成约束通过', { exact: true })).toBeVisible()
  await expect(page.getByText('不满足准中性', { exact: true })).toBeVisible()
  await expect(page.getByText(SYNTHETIC_COMPOSITION_INVENTORY.assumption_note)).toBeVisible()
})

test('selects the registered M10 research model and reports a missing local asset', async ({ page }) => {
  // Exercise an asset disappearing after catalog discovery, including on clean CI hosts.
  await page.route('**/api/scene-lab/virtual/coupled-cr/models', async (route) => {
    const response = await route.fetch()
    const catalog = await response.json()
    catalog.models = catalog.models.map((model: { model_id: string; availability: string }) =>
      model.model_id === 'crv13_m10_explicit_560' ? { ...model, availability: 'available' } : model,
    )
    await route.fulfill({ response, json: catalog })
  })
  await page.route('**/api/scene-lab/virtual/coupled-cr/research', async (route) => {
    expect(route.request().postDataJSON()).toMatchObject({
      model_id: 'crv13_m10_explicit_560', mode: 'quasineutral', ne_m3: null,
    })
    await route.fulfill({ status: 409, json: { detail: 'M10 local asset is missing' } })
  })
  await page.goto('/')
  await expect(page.getByText('后端已连接')).toBeVisible()
  await page.locator('select[name="model"] option[value="crv13_m10_explicit_560"]').waitFor({ state: 'attached' })
  await page.locator('select[name="model"]').selectOption('crv13_m10_explicit_560')
  await page.locator('select[name="mode"]').selectOption('quasineutral')
  await page.getByRole('button', { name: '计算理论光谱', exact: true }).click()
  await expect(page.getByText(/M10 local asset is missing/)).toBeVisible()
  await expect(page.getByRole('button', { name: '下载结果 JSON' })).toHaveCount(0)
})

test('runs synthetic coupled-CR workbench with stale, cancel, failure and archive replay', async ({ page }) => {
  await page.goto('/')
  await expect(page.getByText('后端已连接')).toBeVisible()
  await openAdvanced(page, FIXTURE_TAB)
  await expect(page.getByText('仅合成 E3', { exact: true })).toBeVisible()
  await expect(page.getByText('层 D BLOCKED', { exact: true })).toBeVisible()

  const temperature = page.getByLabel('合成 CR 电子温度 T_e (eV)')
  const simulateEndpoint = '/api/scene-lab/virtual/coupled-cr/simulate'
  const simulated = responseFor(page, simulateEndpoint)
  await page.getByRole('button', { name: '运行合成模拟', exact: true }).click()
  const simPayload = await checkedJson(await simulated)
  expect(simPayload.expected_counts.length).toBe(32)
  await expect(page.getByRole('heading', { name: '合成观测结果' })).toBeVisible()
  await temperature.fill('2.3')
  await expect(page.getByText(/耦合 CR 结果已过期/)).toBeVisible()
  await expect(page.getByRole('heading', { name: '合成观测结果' })).toHaveCount(0)

  // Cancel an in-flight request: the late response must not overwrite the cancelled state.
  const arrived = Promise.withResolvers<void>()
  const release = Promise.withResolvers<void>()
  await page.route(`**${simulateEndpoint}`, async (route) => {
    const response = await route.fetch()
    arrived.resolve()
    await release.promise
    await route.fulfill({ response })
  })
  await page.getByRole('button', { name: '运行合成模拟', exact: true }).click()
  try {
    await arrived.promise
    await expect(page.getByText('正在计算…')).toBeVisible()
    await page.getByRole('button', { name: '取消请求', exact: true }).click()
    await expect(page.getByText(/请求已取消/)).toBeVisible()
    release.resolve()
    await page.waitForTimeout(100)
    await expect(page.getByText(/请求已取消/)).toBeVisible()
    await expect(page.getByRole('heading', { name: '合成观测结果' })).toHaveCount(0)
  } finally {
    release.resolve()
    await page.unroute(`**${simulateEndpoint}`)
  }

  // Editing while pending invalidates the request: a late response must not display stale results.
  const editArrived = Promise.withResolvers<void>()
  const editRelease = Promise.withResolvers<void>()
  await page.route(`**${simulateEndpoint}`, async (route) => {
    const response = await route.fetch()
    editArrived.resolve()
    await editRelease.promise
    await route.fulfill({ response })
  })
  await page.getByRole('button', { name: '运行合成模拟', exact: true }).click()
  try {
    await editArrived.promise
    await temperature.fill('2.4')
    await expect(page.getByText(/耦合 CR 结果已过期/)).toBeVisible()
    editRelease.resolve()
    await page.waitForTimeout(100)
    await expect(page.getByText(/耦合 CR 结果已过期/)).toBeVisible()
    await expect(page.getByRole('heading', { name: '合成观测结果' })).toHaveCount(0)
  } finally {
    editRelease.resolve()
    await page.unroute(`**${simulateEndpoint}`)
  }

  // Invalid input surfaces the backend error and never fabricates a result.
  await temperature.fill('0')
  const rejected = responseFor(page, simulateEndpoint)
  await page.getByRole('button', { name: '运行合成模拟', exact: true }).click()
  expect((await rejected).status()).toBe(422)
  await expect(page.getByRole('alert')).toBeVisible()
  await temperature.fill('2.2')

  // Switching back from transient edits to steady mode must not send hidden transient fields.
  await page.getByLabel('时间工况', { exact: true }).selectOption('transient')
  await page.getByLabel('脉冲时长 (s)', { exact: true }).fill('0.35')
  await page.getByLabel('曝光窗口终点 (s)', { exact: true }).fill('0.18')
  await page.getByLabel('时间工况', { exact: true }).selectOption('steady')
  const steadyAfterTransient = responseFor(page, simulateEndpoint)
  await page.getByRole('button', { name: '运行合成模拟', exact: true }).click()
  expect((await steadyAfterTransient).status()).toBe(200)
  await expect(page.getByRole('heading', { name: '合成观测结果' })).toBeVisible()

  // Scan and sensitivity panels render authoritative backend summaries.
  const scanned = responseFor(page, '/api/scene-lab/virtual/coupled-cr/scan')
  await page.getByRole('button', { name: '运行参数扫描', exact: true }).click()
  expect((await checkedJson(await scanned)).success_mask.length).toBe(3)
  await expect(page.getByRole('heading', { name: '参数扫描结果' })).toBeVisible()
  const sensitivity = responseFor(page, '/api/scene-lab/virtual/coupled-cr/sensitivity')
  await page.getByRole('button', { name: '运行灵敏度分析', exact: true }).click()
  expect((await checkedJson(await sensitivity)).is_data_locally_full_rank).toBe(true)
  await expect(page.getByRole('heading', { name: '灵敏度与不确定度' })).toBeVisible()

  // Archive + deterministic replay from the synthetic coupled-CR workbench.
  await page.getByRole('checkbox', { name: '归档本次耦合 CR 运行' }).check()
  const archived = responseFor(page, simulateEndpoint)
  await page.getByRole('button', { name: '运行合成模拟', exact: true }).click()
  const archivedPayload = await checkedJson(await archived)
  expect(archivedPayload.run_id).toMatch(/^[0-9a-f]{12}$/)
  await page.getByRole('button', { name: '刷新归档', exact: true }).click()
  const runRow = page.getByRole('listitem').filter({ hasText: archivedPayload.run_id })
  await expect(runRow).toBeVisible()
  const replayed = responseFor(page, `/api/scene-lab/virtual/coupled-cr/runs/${archivedPayload.run_id}/replay`)
  await runRow.getByRole('button', { name: '重放校验' }).click()
  expect((await checkedJson(await replayed)).replay_matched).toBe(true)
  await expect(page.getByText('确定性重放一致', { exact: true })).toBeVisible()
})
