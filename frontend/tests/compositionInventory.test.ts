import assert from 'node:assert/strict'
import { describe, it } from 'node:test'
import {
  abundanceParameterizationLabel,
  chargeBalanceModeLabel,
  compositionInventoryBadges,
  compositionInventoryRows,
  type ArgonChargeInventorySummary,
} from '../src/utils/compositionInventory.ts'

const CONSISTENT_LEDGER: ArgonChargeInventorySummary = {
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
  assumption_note: '独立布居假设下的代数总氩/电荷账本；不是电离动力学。',
}

const INDEPENDENT_LEDGER: ArgonChargeInventorySummary = {
  population_model: 'independent_species_boltzmann',
  ar_ii_abundance_parameterization: 'single_ionization_fraction',
  ar_ii_excitation_temperature_eV: null,
  charge_balance_mode: 'independent',
  quasineutral_enforced: false,
  argon_density_m3: 1e20,
  ion_density_m3: 0,
  total_argon_density_m3: 1e20,
  declared_total_argon_density_m3: null,
  required_electron_density_m3: 0,
  input_electron_density_m3: null,
  argon_nuclei_residual_m3: 5e15,
  charge_number_residual_m3: null,
  nuclei_consistent: false,
  quasineutral_consistent: null,
  consistent: false,
}

describe('composition_inventory read-only presentation helpers', () => {
  it('maps parameterization and closure mode values to explicit labels', () => {
    assert.equal(abundanceParameterizationLabel('density_ratio'), '密度比 r = n_Ar+ / n_Ar')
    assert.equal(
      abundanceParameterizationLabel('single_ionization_fraction'),
      '单电离分数 x = n_Ar+ / (n_Ar + n_Ar+)',
    )
    assert.equal(abundanceParameterizationLabel('none'), '无 Ar II 丰度参数')
    assert.equal(chargeBalanceModeLabel('independent'), '独立模式（准中性仅报告）')
    assert.equal(
      chargeBalanceModeLabel('require_quasineutral_argon_only'),
      '强制准中性账本',
    )
  })

  it('reports enabled constraints separately from quasineutrality', () => {
    assert.deepEqual(compositionInventoryBadges(CONSISTENT_LEDGER), [
      { tone: 'ok', text: '已启用的组成约束通过' },
      { tone: 'ok', text: '满足准中性' },
    ])
    assert.deepEqual(compositionInventoryBadges(INDEPENDENT_LEDGER), [
      { tone: 'warn', text: '已启用的组成约束未通过' },
      { tone: 'neutral', text: '准中性未校验' },
    ])
    assert.deepEqual(compositionInventoryBadges({
      ...CONSISTENT_LEDGER,
      charge_balance_mode: 'independent',
      quasineutral_enforced: false,
      input_electron_density_m3: 2e18,
      charge_number_residual_m3: -1e18,
      quasineutral_consistent: false,
    }), [
      { tone: 'ok', text: '已启用的组成约束通过' },
      { tone: 'warn', text: '不满足准中性' },
    ])
  })

  it('formats backend values without deriving new physical quantities', () => {
    const rows = Object.fromEntries(
      compositionInventoryRows(CONSISTENT_LEDGER).map((row) => [row.key, row.value]),
    )
    assert.equal(rows.population_model, 'independent_species_boltzmann')
    assert.equal(rows.ar_ii_abundance_parameterization, '密度比 r = n_Ar+ / n_Ar')
    assert.equal(rows.ar_ii_excitation_temperature_eV, '1.8 eV')
    assert.equal(rows.charge_balance_mode, '强制准中性账本')
    assert.equal(rows.argon_density_m3, '1.000e+20 m⁻³')
    assert.equal(rows.ion_density_m3, '1.000e+18 m⁻³')
    assert.equal(rows.total_argon_density_m3, '1.010e+20 m⁻³')
    assert.equal(rows.declared_total_argon_density_m3, '1.010e+20 m⁻³')
    assert.equal(rows.required_electron_density_m3, '1.000e+18 m⁻³')
    assert.equal(rows.input_electron_density_m3, '1.000e+18 m⁻³')
    assert.equal(rows.argon_nuclei_residual_m3, '0 m⁻³')
    assert.equal(rows.charge_number_residual_m3, '0 m⁻³')
    assert.equal(rows.nuclei_consistent, '一致')
    assert.equal(rows.quasineutral_consistent, '一致')
  })

  it('renders missing optional values as em dash placeholders', () => {
    const rows = Object.fromEntries(
      compositionInventoryRows(INDEPENDENT_LEDGER).map((row) => [row.key, row.value]),
    )
    assert.equal(rows.ar_ii_abundance_parameterization, '单电离分数 x = n_Ar+ / (n_Ar + n_Ar+)')
    assert.equal(rows.ar_ii_excitation_temperature_eV, '—')
    assert.equal(rows.declared_total_argon_density_m3, '—')
    assert.equal(rows.input_electron_density_m3, '—')
    assert.equal(rows.charge_number_residual_m3, '—')
    assert.equal(rows.nuclei_consistent, '不一致')
    assert.equal(rows.quasineutral_consistent, '未校验')
    assert.equal(rows.argon_nuclei_residual_m3, '5.000e+15 m⁻³')
  })

  it('distinguishes a continuum density proxy from the argon charge ledger', () => {
    const rows = Object.fromEntries(compositionInventoryRows({
      ...CONSISTENT_LEDGER,
      ion_density_m3: 0,
      continuum_ion_density_m3: 2e18,
      continuum_ion_density_basis: 'electron_density_proxy',
    }).map((row) => [row.key, row.value]))
    assert.equal(rows.ion_density_m3, '0 m⁻³')
    assert.equal(rows.continuum_ion_density_m3, '2.000e+18 m⁻³ · 以输入电子密度代用')
  })
})
