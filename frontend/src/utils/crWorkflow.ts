import type {
  CRComparisonFailure,
  CRComparisonModelPlan,
  CRComparisonPlan,
  CRDensityMeaning,
  CRDraft,
  CRModelCatalog,
  CRModelInfo,
  CRNormalizedRequest,
  CRResearchRequest,
  CRResearchResult,
  CRScanAxis,
  CRScanPlan,
  CRScanState,
  CRSharedConditions,
} from '../types/crResearch.ts'
import {
  CR_MODE_LABELS,
  numberToInput,
  validateCRDraft,
} from './crResearch.ts'

export interface CRPlanResult<T> {
  valid: boolean
  issues: string[]
  plan: T | null
}

export function densityMeaningForScope(scope: string): CRDensityMeaning {
  return scope === 'internal_ar2_fixed_density_comparison' ? 'fixed_ar2_density' : 'total_ar'
}

export function sharedConditionsFromRequest(request: CRNormalizedRequest): CRSharedConditions {
  return {
    forward: request.forward,
    mode: request.mode,
    ne_m3: request.ne_m3,
    total_ar_m3: request.total_ar_m3,
    los_m: request.los_m,
    min_nm: request.min_nm,
    max_nm: request.max_nm,
    gaussian_sigma_nm: request.gaussian_sigma_nm,
    instrument_fwhm_nm: request.instrument_fwhm_nm,
    exposure_s: request.exposure_s,
    conversion_counts_m2_sr_per_joule: request.conversion_counts_m2_sr_per_joule,
    pixel_count: request.pixel_count,
    include_lines: request.include_lines,
  }
}

export function sharedConditionsMatch(left: CRSharedConditions, right: CRSharedConditions): boolean {
  return left.mode === right.mode
    && (left.forward?.observe ?? null) === (right.forward?.observe ?? null)
    && left.ne_m3 === right.ne_m3
    && left.total_ar_m3 === right.total_ar_m3
    && left.los_m === right.los_m
    && left.min_nm === right.min_nm
    && left.max_nm === right.max_nm
    && left.gaussian_sigma_nm === right.gaussian_sigma_nm
    && left.instrument_fwhm_nm === right.instrument_fwhm_nm
    && left.exposure_s === right.exposure_s
    && left.conversion_counts_m2_sr_per_joule === right.conversion_counts_m2_sr_per_joule
    && left.pixel_count === right.pixel_count
    && left.include_lines === right.include_lines
}

export function buildScanPlan(
  draft: CRDraft,
  model: CRModelInfo | null,
  axis: CRScanAxis,
  values: number[],
): CRPlanResult<CRScanPlan> {
  const issues: string[] = []
  if (!model) issues.push('请先选择科研模型。')
  if (values.length < 2) issues.push('扫描至少需要 2 个数值（用逗号或空格分隔）。')
  if (values.some((value) => !Number.isFinite(value))) issues.push('扫描值必须是有限数值。')
  if (new Set(values).size !== values.length) issues.push('扫描值不能重复。')
  if (draft.mode === 'quasineutral' && axis === 'ne_m3') {
    issues.push('准中性模式不能扫描固定电子密度；可选择固定电子密度模式扫描 ne，或在准中性模式扫描 Te（ne 由后端结果给出）。')
  }
  if (!model || issues.length > 0) return { valid: false, issues, plan: null }
  const requests: CRNormalizedRequest[] = []
  for (const value of values) {
    const variant = { ...draft, [axis]: numberToInput(value) }
    const validation = validateCRDraft(variant, model)
    if (!validation.valid || !validation.request) {
      const prefix = `${axis === 'te_eV' ? 'Te' : 'ne'}=${numberToInput(value)}`
      issues.push(`${prefix}：${validation.issues.map((issue) => issue.message).join(' ')}`)
      continue
    }
    const request = validation.request
    if (axis === 'te_eV' && request.te_eV !== value) {
      issues.push(`Te=${numberToInput(value)}：扫描值与请求值不一致，拒绝隐式格式化。`)
      continue
    }
    if (axis === 'ne_m3' && request.ne_m3 !== value) {
      issues.push(`ne=${numberToInput(value)}：扫描值与请求值不一致，拒绝隐式格式化。`)
      continue
    }
    requests.push(request)
  }
  if (issues.length > 0 || requests.length !== values.length) {
    return { valid: false, issues, plan: null }
  }
  const baseValidation = validateCRDraft(draft, model)
  const baseRequest = baseValidation.valid && baseValidation.request ? baseValidation.request : requests[0]
  const plan: CRScanPlan = {
    schema_version: 'cr-scan-plan/1.0.0',
    axis,
    model_id: model.model_id,
    model_scope: model.model_scope,
    density_meaning: densityMeaningForScope(model.model_scope),
    base_request: baseRequest,
    values: [...values],
    requests,
  }
  return { valid: true, issues: [], plan }
}

export function buildComparisonPlan(
  catalog: CRModelCatalog | null,
  draft: CRDraft,
  modelIds: string[],
): CRPlanResult<CRComparisonPlan> {
  const issues: string[] = []
  const uniqueIds = Array.from(new Set(modelIds))
  if (!catalog) return { valid: false, issues: ['模型注册表尚未加载。'], plan: null }
  if (uniqueIds.length < 2) issues.push('请至少选择两个已登记模型进行模型对照。')
  const modelPlans: CRComparisonModelPlan[] = []
  for (const modelId of uniqueIds) {
    const model = catalog.models.find((item) => item.model_id === modelId)
    if (!model) {
      issues.push(`${modelId}：模型未登记`)
      continue
    }
    const validation = validateCRDraft({ ...draft, model_id: modelId }, model)
    if (!validation.valid || !validation.request) {
      issues.push(`${modelId}：${validation.issues.map((issue) => issue.message).join(' ')}`)
      continue
    }
    modelPlans.push({
      model_id: model.model_id,
      model_version_label: model.version_label,
      dataset_sha256: model.dataset_sha256,
      role: model.role,
      model_scope: model.model_scope,
      request: validation.request,
    })
  }
  const scopes = new Set(modelPlans.map((item) => item.model_scope))
  if (scopes.size > 1) {
    const hasInternal = scopes.has('internal_ar2_fixed_density_comparison')
    const hasFull = [...scopes].some((scope) => scope !== 'internal_ar2_fixed_density_comparison')
    if (hasInternal && hasFull) {
      issues.push('全耦合 CR 模型与固定 Ar II 密度内部对照的密度含义不同，禁止标记为同物理工况直接比较；请分别运行或在 CR 模拟中独立研究内部模型。')
    } else {
      issues.push(`所选模型属于不同 model_scope（${[...scopes].join('、')}），不能作为同物理工况比较。`)
    }
  }
  const scope = modelPlans[0]?.model_scope ?? ''
  const densityMeaning = densityMeaningForScope(scope)
  const shared = modelPlans[0] ? sharedConditionsFromRequest(modelPlans[0].request) : null
  if (shared && modelPlans.some((item) => !sharedConditionsMatch(shared, sharedConditionsFromRequest(item.request)))) {
    issues.push('所选模型的密度、观测配置或等离子体条件不一致，无法建立共享条件记录。')
  }
  if (issues.length > 0 || !shared || modelPlans.length !== uniqueIds.length) {
    return { valid: false, issues, plan: null }
  }
  const plan: CRComparisonPlan = {
    schema_version: 'cr-model-comparison-plan/1.0.0',
    model_scope: scope,
    density_meaning: densityMeaning,
    shared_conditions: shared,
    models: modelPlans,
  }
  return { valid: true, issues: [], plan }
}

export function resultPlanIssues(
  request: CRResearchRequest,
  result: CRResearchResult,
  model?: CRModelInfo | null,
): string[] {
  const issues: string[] = []
  if (result.model_id !== request.model_id) {
    issues.push(`结果模型 ${result.model_id} 与请求模型 ${request.model_id} 不一致`)
  }
  if (!requestMatchesExactly(request, result.input)) {
    issues.push('结果返回的输入参数与请求参数不一致')
  }
  if (model && result.dataset_sha256 !== model.dataset_sha256) {
    issues.push('结果数据集 SHA-256 与当前模型注册表不一致')
  }
  return issues
}

function requestMatchesExactly(left: CRResearchRequest, right: CRResearchRequest): boolean {
  const keys: Array<keyof CRNormalizedRequest> = [
    'model_id', 'mode', 'te_eV', 'ne_m3', 'total_ar_m3', 'los_m', 'min_nm', 'max_nm',
    'gaussian_sigma_nm', 'instrument_fwhm_nm', 'exposure_s',
    'conversion_counts_m2_sr_per_joule', 'pixel_count', 'include_lines',
  ]
  const normalizedLeft = normalizeForExactCompare(left)
  const normalizedRight = normalizeForExactCompare(right)
  return (left.forward?.observe ?? null) === (right.forward?.observe ?? null)
    && keys.every((key) => Object.is(normalizedLeft[key], normalizedRight[key]))
}

function normalizeForExactCompare(request: CRResearchRequest): CRNormalizedRequest {
  const mode = request.mode ?? 'fixed_ne'
  return {
    model_id: request.model_id,
    mode,
    te_eV: request.te_eV ?? 2,
    ne_m3: mode === 'fixed_ne' ? (request.ne_m3 ?? null) : null,
    total_ar_m3: request.total_ar_m3 ?? 1e18,
    los_m: request.los_m ?? 0.05,
    min_nm: request.min_nm ?? 300,
    max_nm: request.max_nm ?? 900,
    gaussian_sigma_nm: request.gaussian_sigma_nm ?? 0.05,
    instrument_fwhm_nm: request.instrument_fwhm_nm ?? 0.2,
    exposure_s: request.exposure_s ?? 0.01,
    conversion_counts_m2_sr_per_joule: request.conversion_counts_m2_sr_per_joule ?? 1000,
    pixel_count: request.pixel_count ?? 2048,
    include_lines: request.include_lines ?? true,
  }
}

export function buildComparisonRecord(
  plan: CRComparisonPlan,
  results: CRResearchResult[],
  failures: CRComparisonFailure[],
) {
  const byModel = new Map(results.map((result) => [result.model_id, result]))
  const failuresByModel = new Map(failures.map((failure) => [failure.model_id, failure]))
  return {
    schema_version: 'cr-model-comparison-record/1.0.0',
    generated_at: new Date().toISOString(),
    research_only: true,
    production_admission: false,
    experimental_validation: false,
    condition_identity_policy: 'per_model_independent',
    model_scope: plan.model_scope,
    density_meaning: plan.density_meaning,
    shared_conditions: plan.shared_conditions,
    models: plan.models.map((entry) => {
      const result = byModel.get(entry.model_id)
      const failure = failuresByModel.get(entry.model_id)
      if (!result) {
        return {
          model_id: entry.model_id,
          model_version_label: entry.model_version_label,
          dataset_sha256: entry.dataset_sha256,
          role: entry.role,
          model_scope: entry.model_scope,
          status: 'failed' as const,
          request: entry.request,
          error: failure?.error ?? '未完成',
          condition_identity: null,
          observation_identity: null,
        }
      }
      return {
        model_id: entry.model_id,
        model_version_label: entry.model_version_label,
        dataset_sha256: entry.dataset_sha256,
        role: entry.role,
        model_scope: entry.model_scope,
        status: 'completed' as const,
        request: entry.request,
        model_version: result.model_version,
        condition_identity: result.condition_identity,
        observation_identity: result.observation_identity,
        asset_resolution_mode: result.asset_resolution_mode,
        source_versions: result.source_versions,
        applicability_status: result.applicability_status,
        applicability_basis: result.applicability_basis,
        solver_acceptance: result.solver_acceptance,
        truncation_passed: result.truncation_passed,
        adjacent_update_passed: result.adjacent_update_passed,
        observed_truncation_differences: result.observed_truncation_differences,
        observed_net_flux_abs_differences_m3_s: result.observed_net_flux_abs_differences_m3_s,
        failed_criteria: result.failed_criteria,
        warnings: result.warnings,
        fractions: result.fractions,
        line_count: result.line_count,
        key_lines: result.key_lines,
        main_lines: result.main_lines,
        full_line_radiance_W_m2_sr: result.full_line_radiance_W_m2_sr,
        visible_line_radiance_W_m2_sr: result.visible_line_radiance_W_m2_sr,
        ne_m3: result.ne_m3,
      }
    }),
    failures,
  }
}

export function buildScanRecord(state: CRScanState) {
  if (!state.plan) return null
  const completedByValue = new Map(state.points.map((point) => [point.value, point]))
  const failuresByValue = new Map(state.failures.map((failure) => [failure.value, failure]))
  return {
    schema_version: 'cr-scan-record/1.0.0',
    generated_at: new Date().toISOString(),
    research_only: true,
    production_admission: false,
    experimental_validation: false,
    status: state.status,
    started_at: state.started_at,
    finished_at: state.finished_at,
    error: state.error,
    axis: state.plan.axis,
    model_id: state.plan.model_id,
    model_scope: state.plan.model_scope,
    density_meaning: state.plan.density_meaning,
    base_request: state.plan.base_request,
    planned_values: state.plan.values,
    requests: state.plan.requests,
    points: state.plan.values.map((value) => {
      const point = completedByValue.get(value)
      const failure = failuresByValue.get(value)
      const request = state.plan!.requests[state.plan!.values.indexOf(value)]
      if (point) {
        return {
          requested_value: value,
          status: 'completed',
          request: point.request,
          te_eV: point.te_eV,
          ne_m3: point.ne_m3,
          condition_identity: point.result.condition_identity,
          observation_identity: point.result.observation_identity,
          dataset_sha256: point.result.dataset_sha256,
          model_id: point.result.model_id,
          model_version: point.result.model_version,
          asset_resolution_mode: point.result.asset_resolution_mode,
          fractions: point.result.fractions,
          line_count: point.result.line_count,
          key_lines: point.result.key_lines,
          applicability_status: point.result.applicability_status,
          applicability_basis: point.result.applicability_basis,
          solver_acceptance: point.result.solver_acceptance,
          truncation_passed: point.result.truncation_passed,
          adjacent_update_passed: point.result.adjacent_update_passed,
          observed_truncation_differences: point.result.observed_truncation_differences,
          observed_net_flux_abs_differences_m3_s: point.result.observed_net_flux_abs_differences_m3_s,
          failed_criteria: point.result.failed_criteria,
          warnings: point.result.warnings,
          full_line_radiance_W_m2_sr: point.result.full_line_radiance_W_m2_sr,
          visible_line_radiance_W_m2_sr: point.result.visible_line_radiance_W_m2_sr,
        }
      }
      let status: 'failed' | 'pending' | 'cancelled' | 'not_run' = 'not_run'
      if (failure) status = 'failed'
      else if (state.status === 'pending') status = 'pending'
      else if (state.status === 'cancelled') status = 'cancelled'
      return {
        requested_value: value,
        status,
        request,
        error: failure?.error ?? null,
        condition_identity: null,
        observation_identity: null,
      }
    }),
  }
}

export function scanDefaultValues(axis: CRScanAxis, model: CRModelInfo | null, mode: CRDraft['mode']): string {
  if (axis === 'ne_m3') {
    if (mode === 'quasineutral') return ''
    return '1e16, 1e17, 1e18'
  }
  if (!model) return '1.5, 2, 2.5'
  if (model.temperature_nodes_eV && model.temperature_nodes_eV.length > 0) {
    const nodes = model.temperature_nodes_eV
    const domain = model.temperature_domain_eV
    const filtered = domain ? nodes.filter((node) => node >= domain[0] - 1e-9 && node <= domain[1] + 1e-9) : nodes
    const pool = filtered.length >= 2 ? filtered : nodes
    const count = Math.min(5, pool.length)
    const indices = Array.from({ length: count }, (_, index) => Math.round((index * (pool.length - 1)) / Math.max(1, count - 1)))
    return Array.from(new Set(indices)).map((index) => String(pool[index])).join(', ')
  }
  const range = model.temperature_domain_eV ?? model.temperature_bounds_eV ?? [1, 4.5]
  const lo = range[0]
  const hi = range[1]
  return Array.from({ length: 5 }, (_, index) => numberToInput(Number((lo + ((hi - lo) * index) / 4).toPrecision(12)))).join(', ')
}

export function describeSharedConditions(conditions: CRSharedConditions): string {
  const density = conditions.mode === 'fixed_ne'
    ? `ne=${numberToInput(conditions.ne_m3 ?? Number.NaN)} m⁻³`
    : 'ne 由准中性推导'
  return `${CR_MODE_LABELS[conditions.mode]} · ${density} · 总氩/固定 Ar II 密度 ${numberToInput(conditions.total_ar_m3)} m⁻³ · 波段 ${conditions.min_nm}–${conditions.max_nm} nm · 像素 ${conditions.pixel_count}`
}
