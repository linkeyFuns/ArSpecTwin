import type { ApiSchemas } from '../api/generated/api.generated.ts'
import { formatSci } from './format.ts'

export type ArgonChargeInventorySummary = ApiSchemas['ArgonChargeInventorySummary']

export interface CompositionInventoryRow {
  key: string
  label: string
  value: string
}

export interface CompositionInventoryBadge {
  tone: 'neutral' | 'ok' | 'warn'
  text: string
}

const ABUNDANCE_LABELS: Record<ArgonChargeInventorySummary['ar_ii_abundance_parameterization'], string> = {
  density_ratio: '密度比 r = n_Ar+ / n_Ar',
  single_ionization_fraction: '单电离分数 x = n_Ar+ / (n_Ar + n_Ar+)',
  none: '无 Ar II 丰度参数',
}

const MODE_LABELS: Record<ArgonChargeInventorySummary['charge_balance_mode'], string> = {
  independent: '独立模式（准中性仅报告）',
  require_quasineutral_argon_only: '强制准中性账本',
}

function densityText(value: number | null | undefined): string {
  if (value === null || value === undefined) return '—'
  return `${formatSci(value)} m⁻³`
}

function consistencyText(value: boolean | null | undefined): string {
  if (value === null || value === undefined) return '未校验'
  return value ? '一致' : '不一致'
}

export function abundanceParameterizationLabel(
  value: ArgonChargeInventorySummary['ar_ii_abundance_parameterization'],
): string {
  return ABUNDANCE_LABELS[value]
}

export function chargeBalanceModeLabel(
  value: ArgonChargeInventorySummary['charge_balance_mode'],
): string {
  return MODE_LABELS[value]
}

export function compositionInventoryBadges(
  inventory: ArgonChargeInventorySummary,
): CompositionInventoryBadge[] {
  const quasineutral = inventory.quasineutral_consistent
  return [
    {
      tone: inventory.consistent ? 'ok' : 'warn',
      text: inventory.consistent ? '已启用的组成约束通过' : '已启用的组成约束未通过',
    },
    {
      tone: quasineutral == null ? 'neutral' : quasineutral ? 'ok' : 'warn',
      text: quasineutral == null ? '准中性未校验' : quasineutral ? '满足准中性' : '不满足准中性',
    },
  ]
}

export function compositionInventoryRows(
  inventory: ArgonChargeInventorySummary,
): CompositionInventoryRow[] {
  const continuumBasis = {
    electron_density_proxy: '以输入电子密度代用',
    explicit_argon_ion: '使用显式 Ar⁺ 密度',
  }
  return [
    { key: 'population_model', label: '布居模型', value: inventory.population_model ?? '—' },
    {
      key: 'ar_ii_abundance_parameterization',
      label: 'Ar II 丰度参数化',
      value: abundanceParameterizationLabel(inventory.ar_ii_abundance_parameterization),
    },
    {
      key: 'ar_ii_excitation_temperature_eV',
      label: 'Ar II 激发温度 T_exc,II',
      value: inventory.ar_ii_excitation_temperature_eV == null
        ? '—'
        : `${formatSci(inventory.ar_ii_excitation_temperature_eV)} eV`,
    },
    { key: 'charge_balance_mode', label: '电荷闭包模式', value: chargeBalanceModeLabel(inventory.charge_balance_mode) },
    { key: 'argon_density_m3', label: '中性氩密度 n_Ar', value: densityText(inventory.argon_density_m3) },
    { key: 'ion_density_m3', label: '账本 Ar⁺ 密度 n_Ar+', value: densityText(inventory.ion_density_m3) },
    ...(inventory.continuum_ion_density_m3 == null ? [] : [{
      key: 'continuum_ion_density_m3',
      label: '连续谱有效离子密度',
      value: [densityText(inventory.continuum_ion_density_m3), inventory.continuum_ion_density_basis
        ? continuumBasis[inventory.continuum_ion_density_basis] : '来源未记录'].join(' · '),
    }]),
    { key: 'total_argon_density_m3', label: '总氩密度 n_Ar + n_Ar+', value: densityText(inventory.total_argon_density_m3) },
    {
      key: 'declared_total_argon_density_m3',
      label: '声明总氩密度',
      value: densityText(inventory.declared_total_argon_density_m3),
    },
    {
      key: 'required_electron_density_m3',
      label: '电荷账本要求电子密度 n_e,required',
      value: densityText(inventory.required_electron_density_m3),
    },
    {
      key: 'input_electron_density_m3',
      label: '输入电子密度 n_e,input',
      value: densityText(inventory.input_electron_density_m3),
    },
    {
      key: 'argon_nuclei_residual_m3',
      label: '氩核残差',
      value: densityText(inventory.argon_nuclei_residual_m3),
    },
    {
      key: 'charge_number_residual_m3',
      label: '电荷数残差',
      value: densityText(inventory.charge_number_residual_m3),
    },
    { key: 'nuclei_consistent', label: '氩核一致性', value: consistencyText(inventory.nuclei_consistent) },
    {
      key: 'quasineutral_consistent',
      label: '准中性一致性',
      value: consistencyText(inventory.quasineutral_consistent),
    },
  ]
}
