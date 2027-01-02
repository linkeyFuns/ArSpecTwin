import { expect, test } from '@playwright/test'

const jointModel = 'synthetic_dcms_joint_e2e'

test('solves a clean-CI dcms-global/2 joint request and renders the self-consistent row', async ({ page }) => {
  test.skip(
    process.env.ARSPECTWIN_E2E_CR_MODEL === 'crv13_mcelroy45_r494_integrated_research_candidate',
    'clean-CI synthetic fixture test; real R4.9.4 model uses dedicated runs',
  )
  test.setTimeout(120_000)
  await page.goto('/')
  await page.getByText('DCMS 零维粒子与能量账本', { exact: true }).click()
  const response = page.waitForResponse((reply) => reply.request().method() === 'POST'
    && new URL(reply.url()).pathname === '/api/scene-lab/virtual/coupled-cr/dcms-global')
  await page.getByLabel('DCMS 请求 JSON（dcms-global/1 或 /2）').setInputFiles({
    name: 'dcms-v2-request.json', mimeType: 'application/json', buffer: Buffer.from(JSON.stringify({
      schema_version: 'dcms-global/2',
      model_id: jointModel,
      pressure_Pa: 1.380649e-23 * 400 * 1e18,
      gas_temperature_K: 400,
      pressure_eos: 'heavy_ideal_gas',
      transport_reference: 'synthetic clean-CI joint E2E',
      los_m: 0.05,
      boundary: { ion_loss_mode: 'explicit_frequency', ion_wall_loss_s: 1600 },
      physics_power: {
        volume_m3: 1e-3,
        absorbed_power_W: 1.0,
        power_tolerance_W: 1e-4,
        elastic_model: 'explicit',
        explicit_elastic_loss_coefficient_W_m3: 0.0,
        reference: 'synthetic clean-CI joint E2E',
      },
      joint_solve: {
        te_bracket_eV: [1.5, 4.0],
        density_bracket_m3: [1e15, 1e18],
        te_scan_points: 9,
        density_scan_points: 17,
      },
    })),
  })
  await page.getByRole('button', { name: '求解 DCMS 账本' }).click()
  const reply = await response
  expect(reply.ok(), await reply.text()).toBe(true)
  const result = await reply.json()
  expect(result.joint_solve.status).toBe('closed')
  await expect(page.getByText(/自洽闭合（单解）/)).toBeVisible()
  await expect(page.getByRole('row', { name: /上升分支|下降分支/ })).toBeVisible()
})
