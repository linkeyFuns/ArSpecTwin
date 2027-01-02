import type {
  CRArchiveSummary,
  CRDraft,
  CRModelCatalog,
  CRModelGroupId,
  CRModelInfo,
  CRNormalizedRequest,
  CRResearchMode,
  CRResearchRequest,
  CRResearchResult,
  CRSavedRunSummary,
} from '../types/crResearch.ts'
import type { SpectrumPeakMarker } from '../components/spectrum/SpectrumChart.tsx'

export function slabTransfer(result: CRResearchResult) {
  const transfer = result.input.forward?.transfer
  return transfer === 'uniform_slab_grid_v1' || transfer === 'uniform_slab_isolated_v1' ? transfer : null
}

export const CR_DEFAULT_DRAFT: CRDraft = {
  forward_mode: 'source',
  model_id: '',
  mode: 'fixed_ne',
  te_eV: '1.5',
  ne_m3: '1e18',
  total_ar_m3: '1e18',
  species_ar1_m3: '9.95e19',
  species_ar2_m3: '5e16',
  species_ar3_m3: '0',
  density_input_mode: 'density',
  gas_temperature_K: '600',
  pressure_Pa: '10',
  pressure_eos: 'heavy_ideal_gas',
  temperature_policy: 'frozen_default',
  line_policy: 'thin_gaussian_v1',
  include_natural: true,
  include_van_der_waals: true,
  include_stark: false,
  continuum_diagnostic: false,
  line_depth_diagnostic: false,
  min_nm: '300',
  max_nm: '900',
  los_m: '0.05',
  pixel_count: '2048',
  instrument_fwhm_nm: '0.2',
  gaussian_sigma_nm: '0.05',
  exposure_s: '0.01',
  conversion_counts_m2_sr_per_joule: '1000',
  include_lines: true,
  open_boundary_enabled: false,
  ion_loss_mode: 'bohm_unmagnetized_ref_v1',
  effective_loss_length_m: '0.02',
  sheath_edge_factor: '0.5',
  ion_wall_loss_s: '10000',
  metastable_wall_loss_s: '1000',
  escape_factor_mode: 'none',
  escape_length_m: '',
  hot_electron_fraction: '0',
  hot_electron_temperature_eV: '4.5',
  transfer_mode: 'optically_thin',
}

export const CR_REQUEST_DEFAULTS = {
  mode: 'fixed_ne' as CRResearchMode,
  te_eV: 2,
  total_ar_m3: 1e18,
  los_m: 0.05,
  min_nm: 300,
  max_nm: 900,
  gaussian_sigma_nm: 0.05,
  instrument_fwhm_nm: 0.2,
  exposure_s: 0.01,
  conversion_counts_m2_sr_per_joule: 1000,
  pixel_count: 2048,
  include_lines: true,
}

export const CR_ROLE_LABELS: Record<string, string> = {
  current_research_candidate: '当前研究基准',
  explicit_research_candidate: '显式研究候选',
  internal_comparison_only: '专项内部对照',
  sensitivity_variant: '灵敏度变体',
  historical_reference: '历史基准',
  historical_control: '历史对照',
}

export const CR_STATUS_LABELS: Record<string, string> = {
  PRIMARY_APPLICABILITY_DOMAIN_CONVERGED: '有限适用域内',
  SCANNED_RESTRICTED_WITH_EXPLICIT_ERROR_BOUNDS: '受限/探索性（带经验截断差异）',
  OUT_OF_SCANNED_DOMAIN_NOT_CONVERGED: '域外探索',
  CONTINUOUS_TE_RESEARCH_CANDIDATE_ONNODE: '连续温度研究候选（节点）',
  CONTINUOUS_TE_RESEARCH_CANDIDATE_OFFGRID: '连续温度研究候选（离网格）',
  OPEN_BOUNDARY_DCMS_RESEARCH_CANDIDATE: 'DCMS 开放边界研究候选（含假设）',
  SPECIFIED_STATE_INTERNAL_CR_FORWARD: '指定状态内部分布正演',
  VARIANT_OR_MODEL_HAS_NO_DOMAIN_EVIDENCE: '无模型专属适用域证据',
  HISTORICAL_MODEL_UPDATE_ONLY: '历史模型（仅更新记录）',
}

export const CR_AVAILABILITY_LABELS: Record<CRModelInfo['availability'], string> = {
  available: '资产可用',
  missing: '资产缺失',
  hash_mismatch: '哈希不匹配',
  manifest_mismatch: '清单不一致',
}

export const CR_MODE_LABELS: Record<CRResearchMode, string> = {
  fixed_ne: '固定电子密度',
  quasineutral: '准中性',
  specified_state: '指定粒子状态',
}

export const CR_CHECK_LABELS: Record<string, string> = {
  full_matrix_residual_ok: '稳态矩阵残差',
  nonnegative_ok: '有限且非负布居',
  particle_number_conservation_ok: '粒子数守恒',
  charge_neutrality_ok: '电荷中性',
}

export interface CRModelGroup {
  id: CRModelGroupId
  label: string
  description: string
  models: CRModelInfo[]
}

const GROUP_DEFINITIONS: ReadonlyArray<Omit<CRModelGroup, 'models'>> = [
  { id: 'primary', label: '当前研究基准', description: '注册表当前候选（历史默认参考仍保持不变）' },
  { id: 'research', label: '研究模型 / 显式候选', description: 'M9/M10/McElroy 等显式研究候选，按科学证据与资产状态单独核验' },
  { id: 'internal', label: '专项研究 / 内部对照', description: '固定 Ar II 密度或专项内部对照，不构成统一跨价态模型' },
  { id: 'sensitivity', label: '模型对照 / 灵敏度变体', description: '截断与灵敏度对照，不继承主模型适用域' },
  { id: 'historical', label: '历史模型 / 对照', description: '历史基准与对照模型，保留可复算但非当前科研主入口' },
]

function groupIdForRole(role: string): CRModelGroupId {
  if (role === 'current_research_candidate') return 'primary'
  if (role === 'explicit_research_candidate') return 'research'
  if (role === 'internal_comparison_only') return 'internal'
  if (role === 'sensitivity_variant') return 'sensitivity'
  return 'historical'
}

export function groupCRModels(models: CRModelInfo[]): CRModelGroup[] {
  const buckets = new Map<CRModelGroupId, CRModelInfo[]>(GROUP_DEFINITIONS.map((group) => [group.id, []]))
  models.forEach((model) => buckets.get(groupIdForRole(model.role))?.push(model))
  return GROUP_DEFINITIONS
    .map((group) => ({ ...group, models: buckets.get(group.id) ?? [] }))
    .filter((group) => group.models.length > 0)
}

/** Default model strictly follows the backend registry. Explicit research candidates are only recommended. */
export function initialCRModelId(catalog: CRModelCatalog | null): string {
  if (!catalog) return ''
  if (catalog.default_model_id && modelById(catalog, catalog.default_model_id)) {
    return catalog.default_model_id
  }
  return catalog.models[0]?.model_id ?? ''
}

export function recommendedCRModelId(catalog: CRModelCatalog | null): string {
  if (!catalog) return ''
  const research = catalog.models.filter(
    (model) => model.role === 'explicit_research_candidate'
      && model.model_scope === 'full_coupled_cr'
      && model.availability === 'available',
  )
  return research.length > 0 ? research[research.length - 1].model_id : ''
}

export function modelById(catalog: CRModelCatalog | null, modelId: string): CRModelInfo | null {
  return catalog?.models.find((model) => model.model_id === modelId) ?? null
}

/** Exact round-trip number-to-input string; never rounds or reformat-significant digits. */
export function numberToInput(value: number): string {
  if (!Number.isFinite(value)) return ''
  if (Object.is(value, -0)) return '0'
  return String(value)
}

export function adjustDraftForModel(draft: CRDraft, model: CRModelInfo | null): CRDraft {
  if (!model) return { ...draft, model_id: '' }
  const supported = model.supported_modes.length > 0 ? model.supported_modes : ['fixed_ne', 'quasineutral']
  const supportsSpecified = Boolean(model.supports_specified_state)
  const mode: CRResearchMode = draft.mode === 'specified_state' && supportsSpecified
    ? 'specified_state'
    : (supported.includes(draft.mode) ? draft.mode : (supported.includes('fixed_ne') ? 'fixed_ne' : 'quasineutral'))
  let te = draft.te_eV
  if (model.temperature_nodes_eV && model.temperature_nodes_eV.length > 0) {
    const numeric = Number(te)
    const node = model.temperature_nodes_eV.find((value) => Math.abs(value - numeric) <= 1e-9)
    if (node === undefined) te = numberToInput(model.temperature_nodes_eV.includes(1.5) ? 1.5 : model.temperature_nodes_eV[0])
  } else if (model.temperature_bounds_eV) {
    const numeric = Number(te)
    if (!Number.isFinite(numeric) || numeric < model.temperature_bounds_eV[0] || numeric > model.temperature_bounds_eV[1]) {
      te = numberToInput(model.temperature_bounds_eV[0] === 1 ? 1.5 : model.temperature_bounds_eV[0])
    }
  }
  return { ...draft, model_id: model.model_id, mode, te_eV: te }
}

export function draftFromRequest(input: CRResearchRequest): CRDraft {
  return {
    forward_mode: input.forward ? (input.forward.observe ? 'observe' : 'source') : 'legacy',
    model_id: input.model_id,
    mode: input.mode ?? CR_REQUEST_DEFAULTS.mode,
    te_eV: numberToInput(input.te_eV ?? CR_REQUEST_DEFAULTS.te_eV),
    ne_m3: numberToInput(input.ne_m3 ?? 1e18),
    total_ar_m3: numberToInput(input.total_ar_m3 ?? CR_REQUEST_DEFAULTS.total_ar_m3),
    species_ar1_m3: input.mode === 'specified_state' || input.species_densities_m3 != null
      ? numberToInput(input.species_densities_m3?.ArI ?? 0) : '9.95e19',
    species_ar2_m3: input.mode === 'specified_state' || input.species_densities_m3 != null
      ? numberToInput(input.species_densities_m3?.ArII ?? 0) : '5e16',
    species_ar3_m3: input.mode === 'specified_state' || input.species_densities_m3 != null
      ? numberToInput(input.species_densities_m3?.ArIII ?? 0) : '0',
    density_input_mode: input.pressure_Pa != null ? 'pressure' : 'density',
    gas_temperature_K: numberToInput(input.gas_temperature_K ?? 600),
    pressure_Pa: numberToInput(input.pressure_Pa ?? 10),
    pressure_eos: input.pressure_eos ?? 'heavy_ideal_gas',
    temperature_policy: input.temperature_policy ?? 'frozen_default',
    line_policy: input.forward?.policy ?? 'thin_gaussian_v1',
    include_natural: input.forward?.include_natural ?? true,
    include_van_der_waals: input.forward?.include_van_der_waals ?? true,
    include_stark: input.forward?.include_stark ?? false,
    continuum_diagnostic: input.optical_diagnostics?.continuum ?? false,
    line_depth_diagnostic: input.optical_diagnostics?.signed_line_depth ?? false,
    min_nm: numberToInput(input.min_nm ?? CR_REQUEST_DEFAULTS.min_nm),
    max_nm: numberToInput(input.max_nm ?? CR_REQUEST_DEFAULTS.max_nm),
    los_m: numberToInput(input.los_m ?? CR_REQUEST_DEFAULTS.los_m),
    pixel_count: numberToInput(input.pixel_count ?? CR_REQUEST_DEFAULTS.pixel_count),
    instrument_fwhm_nm: numberToInput(input.instrument_fwhm_nm ?? CR_REQUEST_DEFAULTS.instrument_fwhm_nm),
    gaussian_sigma_nm: numberToInput(input.gaussian_sigma_nm ?? CR_REQUEST_DEFAULTS.gaussian_sigma_nm),
    exposure_s: numberToInput(input.exposure_s ?? CR_REQUEST_DEFAULTS.exposure_s),
    conversion_counts_m2_sr_per_joule: numberToInput(
      input.conversion_counts_m2_sr_per_joule ?? CR_REQUEST_DEFAULTS.conversion_counts_m2_sr_per_joule,
    ),
    include_lines: input.include_lines ?? CR_REQUEST_DEFAULTS.include_lines,
    open_boundary_enabled: input.boundary != null,
    ion_loss_mode: (() => {
      const mode = input.boundary?.ion_loss_mode ?? 'bohm_unmagnetized_ref_v1'
      if (mode === 'cylinder_bohm_magnetized_v1') {
        throw new Error('cylinder_bohm_magnetized_v1 仅支持在 DCMS 全局账本 JSON 面板中加载')
      }
      return mode
    })(),
    effective_loss_length_m: input.boundary?.effective_loss_length_m != null
      ? numberToInput(input.boundary.effective_loss_length_m) : '0.02',
    sheath_edge_factor: numberToInput(input.boundary?.sheath_edge_factor ?? 0.5),
    ion_wall_loss_s: input.boundary?.ion_wall_loss_s != null
      ? numberToInput(input.boundary.ion_wall_loss_s) : '10000',
    metastable_wall_loss_s: input.boundary != null
      ? numberToInput(input.boundary.metastable_wall_loss_s ?? 0) : '1000',
    escape_factor_mode: input.boundary?.escape_factor_mode ?? 'none',
    escape_length_m: input.boundary?.escape_length_m != null
      ? numberToInput(input.boundary.escape_length_m) : '',
    hot_electron_fraction: numberToInput(input.boundary?.hot_electron_fraction ?? 0),
    hot_electron_temperature_eV: input.boundary?.hot_electron_temperature_eV != null
      ? numberToInput(input.boundary.hot_electron_temperature_eV) : '4.5',
    transfer_mode: input.forward?.transfer ?? 'optically_thin',
  }
}

export interface CRValidationIssue {
  field: keyof CRDraft | 'model' | 'grid'
  message: string
}

export interface CRDraftValidation {
  valid: boolean
  issues: CRValidationIssue[]
  warnings: string[]
  request: CRNormalizedRequest | null
  grid_intervals: number | null
  grid_points: number | null
}

function parseNumber(
  draft: CRDraft,
  field: keyof CRDraft,
  label: string,
  issues: CRValidationIssue[],
  bounds?: { min?: number; max?: number; integer?: boolean; exclusiveMin?: boolean },
): number | null {
  const raw = String(draft[field] ?? '').trim()
  const value = Number(raw)
  if (!raw || !Number.isFinite(value)) {
    issues.push({ field, message: `${label} 必须是有限数值。` })
    return null
  }
  if (bounds) {
    if (bounds.exclusiveMin) {
      if (value <= (bounds.min ?? 0)) {
        issues.push({ field, message: `${label} 必须大于 ${bounds.min ?? 0}。` })
        return null
      }
    } else if (bounds.min !== undefined && value < bounds.min) {
      issues.push({ field, message: `${label} 必须不小于 ${bounds.min}。` })
      return null
    }
    if (bounds.max !== undefined && value > bounds.max) {
      issues.push({ field, message: `${label} 不得超过 ${bounds.max}。` })
      return null
    }
    if (bounds.integer && !Number.isInteger(value)) {
      issues.push({ field, message: `${label} 必须是整数。` })
      return null
    }
  }
  return value
}

export function gridIntervalsFor(sigmaNm: number, fwhmNm: number, minNm: number, maxNm: number): number {
  const step = Math.min(sigmaNm / 4, fwhmNm / 8)
  if (!(step > 0) || !(maxNm > minNm)) return 0
  return Math.max(2, Math.ceil((maxNm - minNm) / step))
}

export function validateCRDraft(draft: CRDraft, model: CRModelInfo | null): CRDraftValidation {
  const issues: CRValidationIssue[] = []
  const warnings: string[] = []
  if (!model) {
    issues.push({ field: 'model', message: '请选择已登记的科研模型。' })
    return { valid: false, issues, warnings, request: null, grid_intervals: null, grid_points: null }
  }
  if (model.availability !== 'available') {
    issues.push({
      field: 'model',
      message: `当前模型资产不可用（${model.availability_detail}）。请先在数据包/资产根恢复对应模型，系统不会静默回退旧模型。`,
    })
  }
  const isSpecifiedState = draft.mode === 'specified_state'
  if (isSpecifiedState) {
    if (!model.supports_specified_state) {
      issues.push({ field: 'mode', message: `模型 ${model.model_id} 不支持指定粒子状态正演（需支持 fixed_ne 的全耦合氩模型）。` })
    }
  } else if (!model.supported_modes.includes(draft.mode)) {
    issues.push({ field: 'mode', message: `模型 ${model.model_id} 不支持 ${CR_MODE_LABELS[draft.mode]}。` })
  }
  const te = parseNumber(draft, 'te_eV', '电子温度 Te', issues, { exclusiveMin: true, min: 0 })
  const isContinuousTe = draft.temperature_policy !== 'frozen_default'
  if (te !== null) {
    if (!isContinuousTe && model.temperature_nodes_eV && model.temperature_nodes_eV.length > 0) {
      const node = model.temperature_nodes_eV.find((value) => Math.abs(value - te) <= 1e-9)
      if (node === undefined) {
        issues.push({
          field: 'te_eV',
          message: `该模型仅接受冻结温度节点（eV）：${model.temperature_nodes_eV.map((value) => value.toFixed(2)).join('、')}。`,
        })
      }
    } else if (model.temperature_bounds_eV) {
      const [lo, hi] = model.temperature_bounds_eV
      if (te < lo || te > hi) {
        issues.push({ field: 'te_eV', message: `电子温度必须在模型硬温度界 ${lo}–${hi} eV 内。` })
      }
    }
    if (isContinuousTe) {
      warnings.push(`当前使用连续温度研究候选（${draft.temperature_policy}）；保持详细平衡，离网格截断收敛性未验证。`)
    }
    if (model.temperature_domain_eV && (te < model.temperature_domain_eV[0] || te > model.temperature_domain_eV[1])) {
      warnings.push(`电子温度 ${te} eV 超出已扫描证据域 ${model.temperature_domain_eV[0]}–${model.temperature_domain_eV[1]} eV，运行将标记为受限/探索性。`)
    }
  }
  const ne = draft.mode === 'fixed_ne' || isSpecifiedState
    ? parseNumber(draft, 'ne_m3', '电子密度 ne', issues, { exclusiveMin: true, min: 0 })
    : null
  const spAr1 = isSpecifiedState
    ? parseNumber(draft, 'species_ar1_m3', 'Ar I 密度', issues, { min: 0 })
    : null
  const spAr2 = isSpecifiedState
    ? parseNumber(draft, 'species_ar2_m3', 'Ar II 密度', issues, { min: 0 })
    : null
  const spAr3 = isSpecifiedState
    ? (draft.species_ar3_m3.trim() === ''
      ? 0
      : parseNumber(draft, 'species_ar3_m3', 'Ar III 密度', issues, { min: 0 }))
    : null
  if (isSpecifiedState) {
    if (spAr1 !== null && spAr2 !== null && spAr3 !== null && spAr1 + spAr2 + spAr3 <= 0) {
      issues.push({ field: 'species_ar1_m3', message: '指定粒子状态模式下 Ar I/II/III 密度之和必须大于 0。' })
    }
    if (draft.density_input_mode === 'pressure') {
      issues.push({ field: 'density_input_mode', message: '指定粒子状态模式不支持气压换算，请直接填写各价态数密度。' })
    }
  }
  const total = isSpecifiedState
    ? (spAr1 !== null && spAr2 !== null && spAr3 !== null && spAr1 + spAr2 + spAr3 > 0
      ? spAr1 + spAr2 + spAr3
      : null)
    : parseNumber(
        draft,
        'total_ar_m3',
        model.model_scope === 'internal_ar2_fixed_density_comparison' ? '固定 Ar II 密度' : '总氩密度',
        issues,
        { exclusiveMin: true, min: 0 },
      )
  const minNm = parseNumber(draft, 'min_nm', '真空波段下限', issues, { min: 200, max: 1100 })
  const maxNm = parseNumber(draft, 'max_nm', '真空波段上限', issues, { min: 200, max: 1100 })
  if (minNm !== null && maxNm !== null && maxNm <= minNm) {
    issues.push({ field: 'max_nm', message: '波段上限必须大于下限。' })
  }
  const los = parseNumber(draft, 'los_m', '光程', issues, { exclusiveMin: true, min: 0 })
  const sourceOnly = draft.forward_mode === 'source'
  const pixels = sourceOnly ? CR_REQUEST_DEFAULTS.pixel_count
    : parseNumber(draft, 'pixel_count', '仪器像素数', issues, { min: 2, max: 4096, integer: true })
  const fwhm = sourceOnly ? CR_REQUEST_DEFAULTS.instrument_fwhm_nm
    : parseNumber(draft, 'instrument_fwhm_nm', '仪器线宽 FWHM', issues, { min: 0.01, max: 10 })
  const sigma = parseNumber(draft, 'gaussian_sigma_nm', '理论高斯宽度', issues, { min: 0.01, max: 2 })
  const exposure = sourceOnly ? CR_REQUEST_DEFAULTS.exposure_s
    : parseNumber(draft, 'exposure_s', '曝光时间', issues, { exclusiveMin: true, min: 0 })
  const conversion = sourceOnly ? CR_REQUEST_DEFAULTS.conversion_counts_m2_sr_per_joule
    : parseNumber(draft, 'conversion_counts_m2_sr_per_joule', '计数转换系数', issues, { exclusiveMin: true, min: 0 })

  const isVoigt = draft.forward_mode !== 'legacy' && draft.line_policy === 'physical_voigt_v1'
  const isSelfConsistentTrapping = draft.open_boundary_enabled && (
    draft.escape_factor_mode === 'voigt_slab_self_consistent_v1'
    || draft.escape_factor_mode === 'mewe_self_consistent_v1'
  )
  const isSlabTransfer = draft.forward_mode !== 'legacy' && (
    draft.transfer_mode === 'uniform_slab_isolated_v1'
    || draft.transfer_mode === 'uniform_slab_grid_v1'
  )
  const needsGasTemp = (!isSpecifiedState && draft.density_input_mode === 'pressure') || isVoigt || isSelfConsistentTrapping || isSlabTransfer
  const gasTemp = needsGasTemp
    ? parseNumber(draft, 'gas_temperature_K', '气体温度 Tg', issues, { exclusiveMin: true, min: 0 })
    : null
  const pressurePa = !isSpecifiedState && draft.density_input_mode === 'pressure'
    ? parseNumber(draft, 'pressure_Pa', '气压 p', issues, { exclusiveMin: true, min: 0 })
    : null
  if (draft.transfer_mode !== 'optically_thin') {
    if (draft.forward_mode === 'legacy') {
      issues.push({ field: 'transfer_mode', message: '均匀平板自吸收传输需要显式源谱模式（非旧版）。' })
    }
    if (draft.transfer_mode === 'uniform_slab_grid_v1' && draft.line_policy !== 'physical_voigt_v1') {
      issues.push({ field: 'transfer_mode', message: '逐点网格自吸收（uniform_slab_grid_v1）需要物理展宽 Voigt 线型。' })
    }
  }
  let effLossLen: number | null = null
  let sheathFactor: number | null = null
  let ionWallFreq: number | null = null
  let metaWallFreq: number | null = null
  let escapeLen: number | null = null
  let hotFrac: number | null = null
  let hotTe: number | null = null
  if (draft.open_boundary_enabled) {
    if (isSpecifiedState && draft.ion_loss_mode !== 'none') {
      issues.push({ field: 'ion_loss_mode', message: '指定粒子状态模式禁止跨价态离子壁回流，请将离子壁损失设为“关闭”。' })
    } else if (!isSpecifiedState && draft.mode !== 'fixed_ne') {
      issues.push({ field: 'mode', message: 'DCMS 开放边界模式当前仅支持固定电子密度（fixed_ne）。' })
    }
    if (model.model_scope !== 'full_coupled_cr') {
      issues.push({ field: 'open_boundary_enabled', message: 'DCMS 开放边界模式需要全耦合氩 CR 模型。' })
    }
    if (draft.ion_loss_mode === 'bohm_unmagnetized_ref_v1') {
      effLossLen = parseNumber(draft, 'effective_loss_length_m', '有效离子损失长度 Leff', issues, { exclusiveMin: true, min: 0 })
      sheathFactor = parseNumber(draft, 'sheath_edge_factor', '鞘边系数 hL', issues, { exclusiveMin: true, min: 0, max: 1 })
    } else if (draft.ion_loss_mode === 'explicit_frequency') {
      ionWallFreq = parseNumber(draft, 'ion_wall_loss_s', '离子壁损失频率', issues, { min: 0 })
    }
    metaWallFreq = parseNumber(draft, 'metastable_wall_loss_s', '4s 亚稳态壁淬灭频率', issues, { min: 0 })
    if (isSelfConsistentTrapping && draft.escape_length_m.trim() !== '') {
      escapeLen = parseNumber(draft, 'escape_length_m', '陷获逃逸长度 Lesc', issues, { exclusiveMin: true, min: 0 })
    }
    if (draft.escape_factor_mode === 'explicit') {
      issues.push({ field: 'escape_factor_mode', message: '显式逃逸因子 beta_1s4/beta_1s2 请通过 CLI --request-file 或 API 指定。' })
    }
    hotFrac = parseNumber(draft, 'hot_electron_fraction', '热电子份额 f_hot', issues, { min: 0, max: 0.999999999999 })
    if (hotFrac !== null && hotFrac >= 1) {
      issues.push({ field: 'hot_electron_fraction', message: '热电子份额 f_hot 必须小于 1。' })
    }
    if (hotFrac !== null && hotFrac > 0) {
      hotTe = parseNumber(draft, 'hot_electron_temperature_eV', '热电子温度 Te,hot', issues, { exclusiveMin: true, min: 0 })
      if (hotTe !== null) {
        if (te !== null && hotTe <= te) {
          issues.push({ field: 'hot_electron_temperature_eV', message: '热电子温度 Te,hot 必须高于主体电子温度 Te。' })
        }
        if (!isContinuousTe && model.temperature_nodes_eV && model.temperature_nodes_eV.length > 0) {
          const hotNode = model.temperature_nodes_eV.find((value) => Math.abs(value - hotTe!) <= 1e-9)
          if (hotNode === undefined) {
            issues.push({
              field: 'hot_electron_temperature_eV',
              message: `热电子温度必须位于模型冻结节点（eV）：${model.temperature_nodes_eV.map((value) => value.toFixed(2)).join('、')}。`,
            })
          }
        } else if (model.temperature_bounds_eV) {
          const [lo, hi] = model.temperature_bounds_eV
          if (hotTe < lo || hotTe > hi) {
            issues.push({ field: 'hot_electron_temperature_eV', message: `热电子温度必须在模型硬温度界 ${lo}–${hi} eV 内。` })
          }
        }
      }
    }
    warnings.push('DCMS 开放边界与辐射陷获属于研究假设（simulation_assumption_only），不继承闭合 0D 截断适用域。')
    if (hotFrac !== null && hotFrac > 0) {
      warnings.push('双麦克斯韦 EEDF 采用速率线性叠加（三体复合为近似线性混合，Bohm 速度使用调和平均有效温度）。')
    }
  }
  let gridIntervals: number | null = null
  if (minNm !== null && maxNm !== null && maxNm > minNm && sigma !== null && fwhm !== null && !isVoigt) {
    const observationIntervals = gridIntervalsFor(sigma, fwhm, minNm, maxNm)
    gridIntervals = draft.forward_mode === 'legacy'
      ? observationIntervals : Math.max(2, Math.ceil((maxNm - minNm) / (sigma / 4)))
    if (gridIntervals > 300_000) {
      issues.push({
        field: 'grid',
        message: `理论网格区间数 ${gridIntervals.toLocaleString()} 超过 300,000，请缩小波段或调整高斯宽度。`,
      })
    } else if (draft.forward_mode === 'observe' && observationIntervals > 300_000) {
      issues.push({ field: 'grid', message: '仪器卷积网格超过 300,000 区间，请缩小波段或调整仪器线宽。' })
    }
  }
  if (isVoigt) {
    warnings.push('物理展宽（physical_voigt_v1）需窄波长窗口；若网格超过 300,000 区间，后端会明确拒绝。')
  }
  if (draft.continuum_diagnostic || draft.line_depth_diagnostic) {
    if (draft.forward_mode === 'legacy' || model?.model_scope !== 'full_coupled_cr') {
      issues.push({ field: 'continuum_diagnostic', message: '光学诊断需要全耦合氩 CR 模型和显式源谱。' })
    }
    if (draft.line_depth_diagnostic && !isVoigt) {
      issues.push({ field: 'line_depth_diagnostic', message: '线中心光学厚度需要物理 Voigt 展宽。' })
    }
  }
  if (issues.length > 0 || te === null || total === null || minNm === null || maxNm === null || los === null
    || pixels === null || fwhm === null || sigma === null || exposure === null || conversion === null
    || ((draft.mode === 'fixed_ne' || isSpecifiedState) && ne === null)
    || (isSpecifiedState && (spAr1 === null || spAr2 === null || spAr3 === null))
    || (needsGasTemp && gasTemp === null)
    || (!isSpecifiedState && draft.density_input_mode === 'pressure' && pressurePa === null)) {
    return {
      valid: false, issues, warnings, request: null,
      grid_intervals: gridIntervals, grid_points: gridIntervals === null ? null : gridIntervals + 1,
    }
  }
  if (isSpecifiedState) {
    warnings.push('指定粒子状态模式：各价态总数由外部固定，跨价态电离/复合过程已解耦，仅求解价态内部能级分布。')
  }
  return {
    valid: true,
    issues,
    warnings,
    request: {
      model_id: model.model_id,
      mode: draft.mode,
      te_eV: te,
      ne_m3: draft.mode === 'fixed_ne' || isSpecifiedState ? ne : null,
      total_ar_m3: total,
      ...(isSpecifiedState && spAr1 !== null && spAr2 !== null && spAr3 !== null ? {
        species_densities_m3: { ArI: spAr1, ArII: spAr2, ArIII: spAr3 },
      } : {}),
      ...(needsGasTemp && gasTemp !== null ? { gas_temperature_K: gasTemp } : {}),
      ...(!isSpecifiedState && draft.density_input_mode === 'pressure' && pressurePa !== null ? {
        pressure_Pa: pressurePa,
        pressure_eos: draft.pressure_eos,
      } : {}),
      ...(isContinuousTe ? { temperature_policy: draft.temperature_policy } : {}),
      ...(draft.continuum_diagnostic || draft.line_depth_diagnostic ? {
        optical_diagnostics: { continuum: draft.continuum_diagnostic, signed_line_depth: draft.line_depth_diagnostic },
      } : {}),
      los_m: los,
      min_nm: minNm,
      max_nm: maxNm,
      gaussian_sigma_nm: sigma,
      instrument_fwhm_nm: fwhm,
      exposure_s: exposure,
      conversion_counts_m2_sr_per_joule: conversion,
      pixel_count: pixels,
      include_lines: draft.include_lines,
      ...(draft.open_boundary_enabled ? {
        boundary: {
          policy: 'dcms_open_boundary_v1',
          ion_loss_mode: draft.ion_loss_mode,
          ...(draft.ion_loss_mode === 'bohm_unmagnetized_ref_v1' && effLossLen !== null && sheathFactor !== null ? {
            effective_loss_length_m: effLossLen,
            sheath_edge_factor: sheathFactor,
          } : {}),
          ...(draft.ion_loss_mode === 'explicit_frequency' && ionWallFreq !== null ? {
            ion_wall_loss_s: ionWallFreq,
          } : {}),
          metastable_wall_loss_s: metaWallFreq ?? 0,
          escape_factor_mode: draft.escape_factor_mode,
          ...(isSelfConsistentTrapping && escapeLen !== null ? { escape_length_m: escapeLen } : {}),
          ...(hotFrac !== null && hotFrac > 0 && hotTe !== null ? {
            hot_electron_fraction: hotFrac,
            hot_electron_temperature_eV: hotTe,
          } : {}),
        },
      } : {}),
      ...(draft.forward_mode === 'legacy' ? {} : {
        forward: isVoigt
          ? {
              policy: 'physical_voigt_v1',
              observe: draft.forward_mode === 'observe',
              include_natural: draft.include_natural,
              include_van_der_waals: draft.include_van_der_waals,
              include_stark: draft.include_stark,
              ...(draft.transfer_mode !== 'optically_thin' ? { transfer: draft.transfer_mode } : {}),
            }
          : {
              policy: 'thin_gaussian_v1',
              observe: draft.forward_mode === 'observe',
              ...(draft.transfer_mode !== 'optically_thin' ? { transfer: draft.transfer_mode } : {}),
            },
      }),
    },
    grid_intervals: gridIntervals,
    grid_points: gridIntervals === null ? null : gridIntervals + 1,
  }
}

export function normalizeRequest(input: CRResearchRequest): CRNormalizedRequest {
  const mode = input.mode ?? CR_REQUEST_DEFAULTS.mode
  return {
    model_id: input.model_id,
    mode,
    te_eV: input.te_eV ?? CR_REQUEST_DEFAULTS.te_eV,
    ne_m3: mode === 'fixed_ne' || mode === 'specified_state' ? (input.ne_m3 ?? null) : null,
    total_ar_m3: input.total_ar_m3 ?? CR_REQUEST_DEFAULTS.total_ar_m3,
    los_m: input.los_m ?? CR_REQUEST_DEFAULTS.los_m,
    min_nm: input.min_nm ?? CR_REQUEST_DEFAULTS.min_nm,
    max_nm: input.max_nm ?? CR_REQUEST_DEFAULTS.max_nm,
    gaussian_sigma_nm: input.gaussian_sigma_nm ?? CR_REQUEST_DEFAULTS.gaussian_sigma_nm,
    instrument_fwhm_nm: input.instrument_fwhm_nm ?? CR_REQUEST_DEFAULTS.instrument_fwhm_nm,
    exposure_s: input.exposure_s ?? CR_REQUEST_DEFAULTS.exposure_s,
    conversion_counts_m2_sr_per_joule: input.conversion_counts_m2_sr_per_joule
      ?? CR_REQUEST_DEFAULTS.conversion_counts_m2_sr_per_joule,
    pixel_count: input.pixel_count ?? CR_REQUEST_DEFAULTS.pixel_count,
    include_lines: input.include_lines ?? CR_REQUEST_DEFAULTS.include_lines,
    ...(input.species_densities_m3 != null ? { species_densities_m3: input.species_densities_m3 } : {}),
    ...(input.gas_temperature_K != null ? { gas_temperature_K: input.gas_temperature_K } : {}),
    ...(input.pressure_Pa != null ? { pressure_Pa: input.pressure_Pa } : {}),
    ...(input.pressure_eos != null ? { pressure_eos: input.pressure_eos } : {}),
    ...(input.temperature_policy != null ? { temperature_policy: input.temperature_policy } : {}),
    ...(input.optical_diagnostics ? { optical_diagnostics: input.optical_diagnostics } : {}),
    ...(input.boundary ? { boundary: input.boundary } : {}),
    ...(input.forward ? { forward: input.forward } : {}),
  }
}

function sameNumber(left: number | null | undefined, right: number | null | undefined): boolean {
  if (left === null || left === undefined || right === null || right === undefined) {
    return (left ?? null) === (right ?? null)
  }
  return left === right
}

export function draftMatchesRequest(draft: CRDraft, input: CRResearchRequest): boolean {
  const request = normalizeRequest(input)
  if (draft.model_id !== request.model_id || draft.mode !== request.mode) return false
  if (!sameNumber(Number(draft.te_eV), request.te_eV)) return false
  if ((request.mode === 'fixed_ne' || request.mode === 'specified_state') && !sameNumber(Number(draft.ne_m3), request.ne_m3)) return false
  if (request.mode === 'specified_state') {
    const sp = request.species_densities_m3
    const ar1Draft = draft.species_ar1_m3.trim() === '' ? 0 : Number(draft.species_ar1_m3)
    const ar2Draft = draft.species_ar2_m3.trim() === '' ? 0 : Number(draft.species_ar2_m3)
    const ar3Draft = draft.species_ar3_m3.trim() === '' ? 0 : Number(draft.species_ar3_m3)
    if (!sameNumber(ar1Draft, sp?.ArI ?? 0)) return false
    if (!sameNumber(ar2Draft, sp?.ArII ?? 0)) return false
    if (!sameNumber(ar3Draft, sp?.ArIII ?? 0)) return false
  }
  if (draft.continuum_diagnostic !== (input.optical_diagnostics?.continuum ?? false)
    || draft.line_depth_diagnostic !== (input.optical_diagnostics?.signed_line_depth ?? false)) return false
  if (draft.temperature_policy !== (input.temperature_policy ?? 'frozen_default')) return false
  if (draft.density_input_mode !== (input.pressure_Pa != null ? 'pressure' : 'density')) return false
  if (input.pressure_Pa != null && (
    !sameNumber(Number(draft.pressure_Pa), input.pressure_Pa)
    || !sameNumber(Number(draft.gas_temperature_K), input.gas_temperature_K)
    || draft.pressure_eos !== (input.pressure_eos ?? 'heavy_ideal_gas')
  )) return false
  if (draft.line_policy !== (request.forward?.policy ?? 'thin_gaussian_v1')) return false
  if (draft.line_policy === 'physical_voigt_v1' && (
    !sameNumber(Number(draft.gas_temperature_K), input.gas_temperature_K)
    || draft.include_natural !== (request.forward?.include_natural ?? true)
    || draft.include_van_der_waals !== (request.forward?.include_van_der_waals ?? true)
    || draft.include_stark !== (request.forward?.include_stark ?? false)
  )) return false
  if (draft.transfer_mode !== (request.forward?.transfer ?? 'optically_thin')) return false
  if (draft.open_boundary_enabled !== (input.boundary != null)) return false
  if (input.boundary != null) {
    const bd = input.boundary
    if (draft.ion_loss_mode !== (bd.ion_loss_mode ?? 'bohm_unmagnetized_ref_v1')) return false
    if (draft.ion_loss_mode === 'bohm_unmagnetized_ref_v1' && (
      !sameNumber(Number(draft.effective_loss_length_m), bd.effective_loss_length_m)
      || !sameNumber(Number(draft.sheath_edge_factor), bd.sheath_edge_factor ?? 0.5)
    )) return false
    if (draft.ion_loss_mode === 'explicit_frequency' && (
      !sameNumber(Number(draft.ion_wall_loss_s), bd.ion_wall_loss_s)
    )) return false
    if (!sameNumber(Number(draft.metastable_wall_loss_s), bd.metastable_wall_loss_s ?? 0)) return false
    if (draft.escape_factor_mode !== (bd.escape_factor_mode ?? 'none')) return false
    if ((bd.escape_factor_mode === 'voigt_slab_self_consistent_v1'
      || bd.escape_factor_mode === 'mewe_self_consistent_v1') && (
      (draft.escape_length_m.trim() === '' ? null : Number(draft.escape_length_m)) !== (bd.escape_length_m ?? null)
    )) return false
    const hotF = bd.hot_electron_fraction ?? 0
    if (!sameNumber(Number(draft.hot_electron_fraction), hotF)) return false
    if (hotF > 0 && !sameNumber(Number(draft.hot_electron_temperature_eV), bd.hot_electron_temperature_eV)) return false
  }
  const needsTg = input.pressure_Pa != null
    || draft.line_policy === 'physical_voigt_v1'
    || (input.boundary != null && (
      input.boundary.escape_factor_mode === 'voigt_slab_self_consistent_v1'
      || input.boundary.escape_factor_mode === 'mewe_self_consistent_v1'
    ))
    || draft.transfer_mode === 'uniform_slab_isolated_v1'
    || draft.transfer_mode === 'uniform_slab_grid_v1'
  if (needsTg && !sameNumber(Number(draft.gas_temperature_K), input.gas_temperature_K)) return false
  return (request.mode === 'specified_state' || sameNumber(Number(draft.total_ar_m3), request.total_ar_m3))
    && draft.forward_mode === (request.forward ? (request.forward.observe ? 'observe' : 'source') : 'legacy')
    && sameNumber(Number(draft.min_nm), request.min_nm)
    && sameNumber(Number(draft.max_nm), request.max_nm)
    && sameNumber(Number(draft.los_m), request.los_m)
    && sameNumber(Number(draft.gaussian_sigma_nm), request.gaussian_sigma_nm)
    && (draft.forward_mode === 'source' || (
      sameNumber(Number(draft.pixel_count), request.pixel_count)
      && sameNumber(Number(draft.instrument_fwhm_nm), request.instrument_fwhm_nm)
      && sameNumber(Number(draft.exposure_s), request.exposure_s)
      && sameNumber(Number(draft.conversion_counts_m2_sr_per_joule), request.conversion_counts_m2_sr_per_joule)
    ))
    && draft.include_lines === request.include_lines
}

function boundaryEquals(
  left: CRResearchRequest['boundary'],
  right: CRResearchRequest['boundary'],
): boolean {
  if (left == null && right == null) return true
  if (left == null || right == null) return false
  return (left.policy ?? 'dcms_open_boundary_v1') === (right.policy ?? 'dcms_open_boundary_v1')
    && (left.ion_loss_mode ?? 'bohm_unmagnetized_ref_v1') === (right.ion_loss_mode ?? 'bohm_unmagnetized_ref_v1')
    && sameNumber(left.ion_wall_loss_s, right.ion_wall_loss_s)
    && sameNumber(left.effective_loss_length_m, right.effective_loss_length_m)
    && sameNumber(left.chamber_radius_m, right.chamber_radius_m)
    && sameNumber(left.chamber_length_m, right.chamber_length_m)
    && sameNumber(left.magnetic_field_T, right.magnetic_field_T)
    && (left.cross_field_transport_model ?? null) === (right.cross_field_transport_model ?? null)
    && sameNumber(left.ion_neutral_cross_section_m2, right.ion_neutral_cross_section_m2)
    && sameNumber(left.axial_confinement_factor, right.axial_confinement_factor)
    && sameNumber(left.sheath_edge_factor ?? 0.5, right.sheath_edge_factor ?? 0.5)
    && sameNumber(left.metastable_wall_loss_s ?? 0, right.metastable_wall_loss_s ?? 0)
    && (left.escape_factor_mode ?? 'none') === (right.escape_factor_mode ?? 'none')
    && sameNumber(left.beta_1s4, right.beta_1s4)
    && sameNumber(left.beta_1s2, right.beta_1s2)
    && sameNumber(left.escape_length_m, right.escape_length_m)
    && (left.trapping_scope ?? 'ar1_ground_and_4s') === (right.trapping_scope ?? 'ar1_ground_and_4s')
    && sameNumber(left.hot_electron_fraction ?? 0, right.hot_electron_fraction ?? 0)
    && sameNumber(left.hot_electron_temperature_eV, right.hot_electron_temperature_eV)
}

export function requestEquals(left: CRResearchRequest, right: CRResearchRequest): boolean {
  const a = normalizeRequest(left)
  const b = normalizeRequest(right)
  return a.model_id === b.model_id
    && (a.forward ? a.forward.observe ?? false : null) === (b.forward ? b.forward.observe ?? false : null)
    && (a.forward?.policy ?? 'thin_gaussian_v1') === (b.forward?.policy ?? 'thin_gaussian_v1')
    && (a.forward?.include_natural ?? null) === (b.forward?.include_natural ?? null)
    && (a.forward?.include_van_der_waals ?? null) === (b.forward?.include_van_der_waals ?? null)
    && (a.forward?.include_stark ?? null) === (b.forward?.include_stark ?? null)
    && sameNumber(a.forward?.extra_lorentz_hwhm_nm, b.forward?.extra_lorentz_hwhm_nm)
    && (a.forward?.transfer ?? 'optically_thin') === (b.forward?.transfer ?? 'optically_thin')
    && boundaryEquals(a.boundary, b.boundary)
    && sameNumber(a.gas_temperature_K, b.gas_temperature_K)
    && sameNumber(a.pressure_Pa, b.pressure_Pa)
    && a.pressure_eos === b.pressure_eos
    && a.temperature_policy === b.temperature_policy
    && (a.optical_diagnostics?.continuum ?? false) === (b.optical_diagnostics?.continuum ?? false)
    && (a.optical_diagnostics?.signed_line_depth ?? false) === (b.optical_diagnostics?.signed_line_depth ?? false)
    && a.mode === b.mode
    && sameNumber(a.te_eV, b.te_eV)
    && sameNumber(a.ne_m3, b.ne_m3)
    && (a.mode === 'specified_state'
      ? (sameNumber(a.species_densities_m3?.ArI ?? 0, b.species_densities_m3?.ArI ?? 0)
        && sameNumber(a.species_densities_m3?.ArII ?? 0, b.species_densities_m3?.ArII ?? 0)
        && sameNumber(a.species_densities_m3?.ArIII ?? 0, b.species_densities_m3?.ArIII ?? 0))
      : (sameNumber(a.species_densities_m3?.ArI ?? null, b.species_densities_m3?.ArI ?? null)
        && sameNumber(a.species_densities_m3?.ArII ?? null, b.species_densities_m3?.ArII ?? null)
        && sameNumber(a.species_densities_m3?.ArIII ?? null, b.species_densities_m3?.ArIII ?? null)))
    && (a.mode === 'specified_state' || sameNumber(a.total_ar_m3, b.total_ar_m3))
    && sameNumber(a.los_m, b.los_m)
    && sameNumber(a.min_nm, b.min_nm)
    && sameNumber(a.max_nm, b.max_nm)
    && sameNumber(a.gaussian_sigma_nm, b.gaussian_sigma_nm)
    && sameNumber(a.instrument_fwhm_nm, b.instrument_fwhm_nm)
    && sameNumber(a.exposure_s, b.exposure_s)
    && sameNumber(a.conversion_counts_m2_sr_per_joule, b.conversion_counts_m2_sr_per_joule)
    && sameNumber(a.pixel_count, b.pixel_count)
    && a.include_lines === b.include_lines
}

export function isResultStale(result: CRResearchResult | null, draft: CRDraft): boolean {
  if (!result) return false
  return !draftMatchesRequest(draft, result.input)
}

export function savedResultKey(result: CRResearchResult | null): string | null {
  if (!result) return null
  return `${result.dataset_sha256}:${result.observation_identity}:${JSON.stringify(normalizeRequest(result.input))}`
}

export function archiveSummaryToSavedRun(summary: CRArchiveSummary): CRSavedRunSummary {
  return {
    id: summary.run_id,
    savedAt: summary.archived_at,
    input: summary.input,
    model_id: summary.model_id,
    model_version: summary.model_version,
    dataset_sha256: summary.dataset_sha256,
    condition_identity: summary.condition_identity,
    observation_identity: summary.observation_identity,
    applicability_status: summary.applicability_status,
    applicability_basis: summary.applicability_basis,
    fractions: summary.fractions,
    line_count: summary.line_count,
    key_lines: (summary.key_lines ?? []) as NonNullable<CRResearchResult['key_lines']>,
    warnings: summary.warnings,
    solver_acceptance: summary.solver_acceptance,
    request_sha256: summary.request_sha256,
    result_content_sha256: summary.result_content_sha256,
    result_stored_sha256: summary.result_stored_sha256,
    run_relative_path: summary.run_relative_path,
  }
}

export function solverAcceptancePassed(result: { solver_acceptance: CRResearchResult['solver_acceptance'] }): boolean {
  const entries = Object.entries(result.solver_acceptance)
  const applicable = entries.filter(([, value]) => value !== null)
  return applicable.length > 0 && applicable.every(([, value]) => value === true)
}

export function applicabilityTone(status: string): 'ok' | 'warn' | 'blocked' | 'neutral' {
  if (status === 'PRIMARY_APPLICABILITY_DOMAIN_CONVERGED') return 'ok'
  if (status === 'SCANNED_RESTRICTED_WITH_EXPLICIT_ERROR_BOUNDS') return 'warn'
  if (status === 'OUT_OF_SCANNED_DOMAIN_NOT_CONVERGED') return 'warn'
  if (status === 'OPEN_BOUNDARY_DCMS_RESEARCH_CANDIDATE') return 'warn'
  return 'neutral'
}

export function criticalBadgeTone(model: CRModelInfo | null): 'ok' | 'warn' | 'blocked' | 'neutral' {
  if (!model) return 'neutral'
  if (model.availability !== 'available') return 'blocked'
  if (model.evidence_status.includes('no_') || model.evidence_status.includes('not') || model.applicability_basis === 'internal_comparison_only_no_unified_domain') return 'warn'
  return 'ok'
}

export function peaksFromResult(result: CRResearchResult | null): SpectrumPeakMarker[] {
  if (!result) return []
  const seen: number[] = []
  return [...(result.main_lines ?? [])]
    .sort((left, right) => right.radiance_W_m2_sr - left.radiance_W_m2_sr)
    .filter((line) => {
      if (seen.some((value) => Math.abs(value - line.wavelength_nm) < 0.02)) return false
      seen.push(line.wavelength_nm)
      return true
    })
    .slice(0, 8)
    .map((line) => ({ x: line.wavelength_nm, label: line.transition_id }))
}
