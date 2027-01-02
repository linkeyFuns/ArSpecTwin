import { expect, test } from '@playwright/test'

const model = 'crv13_mcelroy45_r494_integrated_research_candidate'

test('loads the DCMS global request and displays the real backend ledger', async ({ page }) => {
  test.skip(process.env.ARSPECTWIN_E2E_CR_MODEL !== model, 'requires the local R4.9.4 asset')
  test.setTimeout(180_000)
  await page.goto('/')
  await page.getByText('DCMS 零维粒子与能量账本', { exact: true }).click()
  const response = page.waitForResponse((reply) => reply.request().method() === 'POST'
    && new URL(reply.url()).pathname === '/api/scene-lab/virtual/coupled-cr/dcms-global')
  await page.getByLabel('DCMS 请求 JSON（dcms-global/1 或 /2）').setInputFiles({
    name: 'request.json', mimeType: 'application/json', buffer: Buffer.from(JSON.stringify({
      schema_version: 'dcms-global/1', model_id: model, pressure_Pa: 0.55, gas_temperature_K: 400,
      pressure_eos: 'heavy_ideal_gas', transport_reference: 'R4.10 illustrative Bohm wall reference',
      los_m: 0.05, boundary: { ion_loss_mode: 'bohm_unmagnetized_ref_v1', effective_loss_length_m: 0.02 },
      nodes: [{ te_eV: 2, ne_m3: 5e16 }],
    })),
  })
  await page.getByRole('button', { name: '求解 DCMS 账本' }).click()
  const reply = await response
  expect(reply.ok(), await reply.text()).toBe(true)
  const result = await reply.json()
  expect(result.points[0]).toMatchObject({ status: 'fixed_density', ne_m3: 5e16, required_absorbed_power_W: null })
  await expect(page.getByRole('row', { name: /固定电子密度/ })).toContainText('5.0000e+16')
  const download = page.waitForEvent('download')
  await page.getByRole('button', { name: '导出账本与所选理论谱' }).click()
  expect((await download).suggestedFilename()).toBe(`dcms-global-${result.condition_identity.slice(0, 12)}.json`)
})
