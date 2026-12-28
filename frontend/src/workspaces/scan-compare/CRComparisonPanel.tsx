import { useMemo, useState } from 'react'
import { useWorkbench } from '../../hooks/useWorkbench.ts'
import { ErrorAlert, InfoBadge } from '../../components/shared/StatusBanner.tsx'
import { SpectrumChart } from '../../components/spectrum/SpectrumChart.tsx'
import { CRResultStatusStrip } from '../../components/cr/CRStatus.tsx'
import type { CRModelInfo, CRResearchResult } from '../../types/crResearch.ts'
import {
  CR_AVAILABILITY_LABELS,
  CR_ROLE_LABELS,
  CR_STATUS_LABELS,
  groupCRModels,
  modelById,
  solverAcceptancePassed,
  validateCRDraft,
} from '../../utils/crResearch.ts'
import {
  buildComparisonPlan,
  buildComparisonRecord,
  describeSharedConditions,
} from '../../utils/crWorkflow.ts'
import { saveFile } from '../../utils/crExport.ts'

type ChartMode = 'source' | 'instrument'
const SERIES_COLORS = ['#184b54', '#c2410c', '#2563eb', '#7c3aed', '#0f766e', '#be123c', '#4d7c0f', '#a16207', '#475569']

function defaultSelection(models: CRModelInfo[], selectedModelId: string): string[] {
  const available = models.filter((model) => model.availability === 'available')
  const selected = available.find((model) => model.model_id === selectedModelId)
  const scope = selected?.model_scope ?? 'full_coupled_cr'
  const sameScope = available.filter((model) => model.model_scope === scope)
  const result: string[] = []
  if (sameScope.some((model) => model.model_id === selectedModelId)) result.push(selectedModelId)
  for (const candidate of sameScope) {
    if (result.length >= 2) break
    if (!result.includes(candidate.model_id)) result.push(candidate.model_id)
  }
  return result
}

function axesMatch(base: number[], other: number[]): boolean {
  if (base.length !== other.length) return false
  return base.every((value, index) => Math.abs(value - other[index]) <= 1e-9 * Math.max(1, Math.abs(value)))
}

function keyLineCell(result: CRResearchResult) {
  const lines = result.key_lines ?? []
  if (lines.length === 0) return '—'
  return lines.map((line) => `${line.name}: ${line.radiance_W_m2_sr === null ? '未定义' : line.radiance_W_m2_sr.toExponential(3)}`).join('；')
}

function differenceSummary(result: CRResearchResult): string {
  const truncationCount = result.observed_truncation_differences ? Object.keys(result.observed_truncation_differences).length : 0
  const fluxCount = result.observed_net_flux_abs_differences_m3_s ? Object.keys(result.observed_net_flux_abs_differences_m3_s).length : 0
  if (truncationCount === 0 && fluxCount === 0) return '无记录'
  return `截断差异 ${truncationCount} 项 / 净通量差异 ${fluxCount} 项`
}

export function CRComparisonPanel({
  onOpenCRSimulation,
  onOpenAnalysis,
}: {
  onOpenCRSimulation: () => void
  onOpenAnalysis: () => void
}) {
  const { state, controller } = useWorkbench()
  const cr = state.crResearch
  const catalog = cr.catalog
  const models = useMemo(() => catalog?.models ?? [], [catalog])
  const groups = useMemo(() => groupCRModels(models), [models])
  const [touchedSelection, setTouchedSelection] = useState(false)
  const [selectedIds, setSelectedIds] = useState<string[]>([])
  const [chartMode, setChartMode] = useState<ChartMode>('source')
  const defaultIds = useMemo(() => defaultSelection(models, cr.selected_model_id), [models, cr.selected_model_id])
  const effectiveSelection = touchedSelection ? selectedIds : defaultIds

  const baseValidation = useMemo(() => {
    const map = new Map<string, { valid: boolean; issues: string[] }>()
    for (const item of models) {
      const validation = validateCRDraft({ ...cr.draft, model_id: item.model_id }, item)
      map.set(item.model_id, { valid: validation.valid, issues: validation.issues.map((issue) => issue.message) })
    }
    return map
  }, [models, cr.draft])
  const evaluation = useMemo(
    () => buildComparisonPlan(catalog, cr.draft, effectiveSelection),
    [catalog, cr.draft, effectiveSelection],
  )
  const selectedScopes = useMemo(() => {
    const scopes = new Set<string>()
    for (const id of effectiveSelection) {
      const item = models.find((model) => model.model_id === id)
      if (item) scopes.add(item.model_scope)
    }
    return scopes
  }, [effectiveSelection, models])

  const toggleModel = (modelId: string) => {
    setTouchedSelection(true)
    setSelectedIds((previous) => {
      const base = touchedSelection ? previous : defaultIds
      return base.includes(modelId) ? base.filter((id) => id !== modelId) : [...base, modelId]
    })
  }

  const comparison = cr.comparison
  const plan = comparison.plan
  const results = comparison.results
  const failures = comparison.failures
  const pending = comparison.status === 'pending'
  const firstResult = results[0] ?? null
  const compareAxis = chartMode === 'source' ? 'theory' : 'instrument'
  const axisCompatible = firstResult !== null && results.every((result) => axesMatch(
    compareAxis === 'theory' ? firstResult.theory_wavelength_nm : firstResult.instrument_pixel_nm,
    compareAxis === 'theory' ? result.theory_wavelength_nm : result.instrument_pixel_nm,
  ))
  const overlayX = firstResult ? (compareAxis === 'theory' ? firstResult.theory_wavelength_nm : firstResult.instrument_pixel_nm) : []
  const overlaySeries = results.map((result, index) => ({
    name: `${result.model_id} · ${result.model_version}`,
    data: compareAxis === 'theory' ? result.theory_radiance_W_m2_sr_nm : result.instrument_expected_counts,
    color: SERIES_COLORS[index % SERIES_COLORS.length],
  }))
  const draftMismatch = useMemo(() => {
    if (!plan) return false
    const validation = validateCRDraft(cr.draft, modelById(catalog, cr.selected_model_id))
    if (!validation.request) return true
    const request = validation.request
    const shared = plan.shared_conditions
    return shared.mode !== request.mode
      || shared.ne_m3 !== request.ne_m3
      || shared.total_ar_m3 !== request.total_ar_m3
      || shared.min_nm !== request.min_nm
      || shared.max_nm !== request.max_nm
      || shared.instrument_fwhm_nm !== request.instrument_fwhm_nm
      || shared.gaussian_sigma_nm !== request.gaussian_sigma_nm
      || shared.los_m !== request.los_m
      || shared.pixel_count !== request.pixel_count
  }, [catalog, cr.draft, cr.selected_model_id, plan])

  const exportRecord = () => {
    if (!plan) return
    const record = buildComparisonRecord(plan, results, failures)
    saveFile(
      `cr-model-comparison-${plan.models.map((item) => item.model_id).join('-')}.json`,
      JSON.stringify(record, null, 2),
      'application/json',
    )
  }

  if (!catalog) {
    return (
      <div className="workbench-card space-y-3">
        <ErrorAlert message={cr.catalog_error ?? (cr.catalog_status === 'loading' ? '正在读取 CR 模型注册表…' : 'CR 模型注册表尚未加载。')} />
        {cr.catalog_status === 'failed' && (
          <button type="button" className="workbench-secondary text-xs" onClick={() => void controller.loadCRCatalog(true)}>重试读取模型注册表</button>
        )}
      </div>
    )
  }

  return (
    <div className="grid gap-3 lg:grid-cols-[320px_minmax(0,1fr)]">
      <div className="workbench-card space-y-3 p-3">
        <div>
          <h2 className="text-sm font-semibold text-slate-900">选择对照模型</h2>
          <p className="mt-1 text-[11px] leading-5 text-slate-600">
            使用当前草稿的共享观测配置与等离子体条件；每个模型保留自己的 model_scope、密度含义、条件身份和观测身份。
            不同 model_scope 禁止混用：全耦合 CR 与固定 Ar II 密度内部对照不属于同一物理工况。
          </p>
        </div>
        <div className="max-h-[460px] space-y-2.5 overflow-y-auto pr-1">
          {groups.map((group) => (
            <fieldset key={group.id} className="space-y-1.5">
              <legend className="text-[11px] font-semibold text-slate-700">{group.label}</legend>
              {group.models.map((item) => {
                const base = baseValidation.get(item.model_id)
                const checked = effectiveSelection.includes(item.model_id)
                const unavailable = item.availability !== 'available'
                const scopeConflict = !checked && !unavailable && selectedScopes.size > 0 && !selectedScopes.has(item.model_scope)
                const disabled = unavailable || scopeConflict
                const reason = unavailable
                  ? `资产不可用：${CR_AVAILABILITY_LABELS[item.availability] ?? item.availability}`
                  : scopeConflict
                    ? `不可与已选模型混用：model_scope=${item.model_scope} 与已选 ${Array.from(selectedScopes).join('、')} 不同`
                    : !base?.valid
                      ? `当前工况/模型约束不兼容：${base?.issues.join(' ')}`
                      : null
                return (
                  <label key={item.model_id} className={`block rounded border p-2 text-[11px] ${disabled ? 'border-slate-200 bg-slate-50 text-slate-400' : 'border-slate-200 bg-white text-slate-700'}`}>
                    <span className="flex items-start gap-2">
                      <input type="checkbox" checked={checked} disabled={disabled} onChange={() => toggleModel(item.model_id)} className="mt-0.5" />
                      <span className="min-w-0 flex-1">
                        <span className="block font-medium">{item.version_label}</span>
                        <span className="block text-[10px] text-slate-500">
                          {CR_ROLE_LABELS[item.role] ?? item.role} · {CR_AVAILABILITY_LABELS[item.availability] ?? item.availability} · {item.level_count ?? '—'} 态
                        </span>
                        <span className="block text-[10px] text-slate-500">scope={item.model_scope} · 密度={item.model_scope === 'internal_ar2_fixed_density_comparison' ? '固定 Ar II 密度' : '总氩密度'}</span>
                        {reason && <span className="mt-1 block text-[10px] leading-4 text-amber-800">{reason}</span>}
                      </span>
                    </span>
                  </label>
                )
              })}
            </fieldset>
          ))}
        </div>
        <div className="space-y-2 border-t border-slate-200 pt-3">
          {evaluation.issues.length > 0 ? (
            <ul className="list-disc space-y-0.5 rounded border border-amber-200 bg-amber-50 p-2 pl-5 text-[11px] text-amber-900" aria-label="对照预检问题">
              {evaluation.issues.map((issue) => <li key={issue}>{issue}</li>)}
            </ul>
          ) : evaluation.plan ? (
            <div className="rounded border border-slate-200 bg-slate-50 p-2 text-[11px] leading-5 text-slate-600">
              <div>计划对照 {evaluation.plan.models.length} 个模型 · scope={evaluation.plan.model_scope}</div>
              <div>密度含义：{evaluation.plan.density_meaning === 'fixed_ar2_density' ? '固定 Ar II 密度内部对照' : '总氩密度（全耦合 CR）'}</div>
              <div>{describeSharedConditions(evaluation.plan.shared_conditions)}</div>
            </div>
          ) : null}
          <button
            type="button"
            className="workbench-primary w-full"
            disabled={pending || !evaluation.valid}
            onClick={() => void controller.runCRComparison(effectiveSelection)}
          >
            {pending ? '顺序计算对照中…' : `运行模型对照（${effectiveSelection.length} 个）`}
          </button>
          {pending && (
            <button type="button" className="workbench-secondary w-full text-xs" onClick={() => controller.cancelCRComparison()}>
              停止浏览器等待
            </button>
          )}
        </div>
        <ErrorAlert message={comparison.error} />
      </div>

      <div className="min-w-0 space-y-3">
        {pending && comparison.pending_model_id && (
          <p className="rounded border border-[#b9d6d8] bg-[#eef7f7] p-2 text-xs text-[#184b54]" role="status">
            正在顺序调用受控研究接口：{comparison.pending_model_id}（已返回 {results.length} / {plan?.models.length ?? 0} 个模型，失败 {failures.length} 个）。
          </p>
        )}
        {comparison.status === 'cancelled' && (
          <p className="rounded border border-amber-200 bg-amber-50 p-2 text-xs text-amber-900" role="status">
            已停止浏览器等待模型对照；已完成模型结果保留，当前模型服务器端求解可能继续，其余模型未提交。
          </p>
        )}

        {plan ? (
          <>
            <section className="workbench-card space-y-2 p-3">
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div>
                  <h2 className="text-sm font-semibold text-slate-900">比较条件记录（各模型独立身份）</h2>
                  <p className="text-[11px] leading-5 text-slate-600">
                    model_scope {plan.model_scope} · 密度含义 {plan.density_meaning === 'fixed_ar2_density' ? '固定 Ar II 密度' : '总氩密度'} · {describeSharedConditions(plan.shared_conditions)}
                  </p>
                  <p className="text-[11px] leading-5 text-slate-500">
                    不将任何单一模型的条件哈希作为共同条件身份；下方逐模型保留各自 condition_identity / observation_identity。
                  </p>
                </div>
                <div className="flex flex-wrap gap-1.5">
                  <button type="button" className="workbench-secondary px-2 py-1 text-[11px]" onClick={exportRecord}>导出模型对照记录 JSON</button>
                </div>
              </div>
              {draftMismatch && (
                <p className="rounded border border-amber-200 bg-amber-50 p-2 text-[11px] text-amber-900">
                  当前草稿条件已与下列对照计划的共享条件不同；下列结果仍对应计划运行时的条件，重新运行即可更新。
                </p>
              )}
              {failures.length > 0 && (
                <ul className="list-disc space-y-0.5 rounded border border-red-200 bg-red-50 p-2 pl-5 text-[11px] text-red-800" aria-label="对照失败模型">
                  {failures.map((failure) => <li key={failure.model_id}>{failure.model_id}：{failure.error}</li>)}
                </ul>
              )}
            </section>

            {results.length > 0 && (
              <section className="workbench-card space-y-2 p-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h2 className="text-sm font-semibold text-slate-900">多模型光谱叠加（同波长网格才叠加）</h2>
                  <div className="flex flex-wrap gap-1">
                    {([['source', '理论源谱叠加'], ['instrument', '虚拟仪器谱叠加']] as Array<[ChartMode, string]>).map(([mode, label]) => (
                      <button key={mode} type="button" className="workbench-task text-xs" aria-pressed={chartMode === mode} onClick={() => setChartMode(mode)}>{label}</button>
                    ))}
                  </div>
                </div>
                {axisCompatible ? (
                  <SpectrumChart
                    x={overlayX}
                    series={overlaySeries}
                    xLabel={chartMode === 'source' ? '真空波长 / nm' : '真空像素中心 / nm'}
                    yLabel={chartMode === 'source' ? '光谱辐射亮度 / W·m⁻²·sr⁻¹·nm⁻¹' : '期望计数（未标定）'}
                    physicalXAxis
                    height={360}
                    ariaLabel="同工况多模型光谱叠加"
                  />
                ) : (
                  <div className="space-y-2">
                    <p className="rounded border border-amber-200 bg-amber-50 p-2 text-[11px] text-amber-900">
                      所选模型返回的波长/像素网格不一致，无法在不重采样的情况下叠加；下面分别展示各模型自身的定量光谱，未使用任何重采样。
                    </p>
                    {results.map((result, index) => (
                      <div key={result.model_id} className="rounded border border-slate-200 p-2">
                        <h3 className="mb-1 text-xs font-semibold text-slate-800">{result.model_version} · {result.model_id}</h3>
                        <SpectrumChart
                          x={chartMode === 'source' ? result.theory_wavelength_nm : result.instrument_pixel_nm}
                          series={[{
                            name: result.model_id,
                            data: chartMode === 'source' ? result.theory_radiance_W_m2_sr_nm : result.instrument_expected_counts,
                            color: SERIES_COLORS[index % SERIES_COLORS.length],
                          }]}
                          xLabel={chartMode === 'source' ? '真空波长 / nm' : '真空像素中心 / nm'}
                          yLabel={chartMode === 'source' ? '光谱辐射亮度 / W·m⁻²·sr⁻¹·nm⁻¹' : '期望计数（未标定）'}
                          physicalXAxis
                          height={240}
                          ariaLabel={`${result.model_id} 光谱`}
                        />
                      </div>
                    ))}
                  </div>
                )}
              </section>
            )}

            <section className="workbench-card space-y-2 p-3">
              <h2 className="text-sm font-semibold text-slate-900">模型对照指标表（{results.length} 完成 / {failures.length} 失败）</h2>
              {results.length > 0 ? (
                <div className="overflow-x-auto">
                  <table className="w-full border-collapse text-left text-[11px]" data-testid="cr-comparison-table">
                    <thead className="bg-slate-50 text-slate-500">
                      <tr>
                        <th className="px-2 py-1.5">模型 / 范围</th>
                        <th className="px-2 py-1.5">独立条件身份 / 观测身份</th>
                        <th className="px-2 py-1.5">数值验收</th>
                        <th className="px-2 py-1.5">物理适用域</th>
                        <th className="px-2 py-1.5">截断 / 来源差异</th>
                        <th className="px-2 py-1.5">粒子分数与关键线</th>
                        <th className="px-2 py-1.5">操作</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100 align-top">
                      {results.map((result) => {
                        const planEntry = plan.models.find((item) => item.model_id === result.model_id)
                        return (
                          <tr key={result.model_id}>
                            <td className="px-2 py-2">
                              <div className="font-medium">{result.model_id}</div>
                              <div className="text-[10px] text-slate-500">{result.model_version}</div>
                              <div className="text-[10px] text-slate-500">scope={planEntry?.model_scope ?? result.model_scope} · role={CR_ROLE_LABELS[planEntry?.role ?? ''] ?? planEntry?.role ?? '—'}</div>
                              <div className="mt-1 font-mono text-[10px] text-slate-500">sha {result.dataset_sha256.slice(0, 12)}… · {result.asset_resolution_mode}</div>
                            </td>
                            <td className="px-2 py-2 font-mono text-[10px] leading-4">
                              <div>cond {result.condition_identity.slice(0, 16)}…</div>
                              <div>obs {result.observation_identity.slice(0, 16)}…</div>
                              <div>Te {result.input.te_eV ?? '—'} eV · ne {result.ne_m3.toExponential(3)} m⁻³</div>
                            </td>
                            <td className="px-2 py-2">
                              <InfoBadge tone={solverAcceptancePassed(result) ? 'ok' : 'blocked'}>
                                {solverAcceptancePassed(result) ? '通过' : '未通过'}
                              </InfoBadge>
                            </td>
                            <td className="max-w-[160px] px-2 py-2 text-[10px] leading-4">
                              <div>{CR_STATUS_LABELS[result.applicability_status] ?? result.applicability_status}</div>
                              {result.failed_criteria.length > 0 && <div className="text-amber-800">未通过判据 {result.failed_criteria.length} 项</div>}
                            </td>
                            <td className="max-w-[170px] px-2 py-2 text-[10px] leading-4">
                              {differenceSummary(result)}
                              <div className="text-slate-500">来源版本 {Object.keys(result.source_versions ?? {}).length} 项 · 谱线 {result.line_count}</div>
                            </td>
                            <td className="max-w-[240px] px-2 py-2 font-mono text-[10px] leading-4">
                              <div>{Object.entries(result.fractions).map(([sp, frac]) => `${sp}: ${frac.toExponential(3)}`).join(' · ')}</div>
                              <div className="mt-1">{keyLineCell(result)}</div>
                            </td>
                            <td className="px-2 py-2">
                              <div className="flex flex-col gap-1">
                                <button type="button" className="workbench-secondary px-1.5 py-0.5 text-[10px]" onClick={() => { controller.loadCRResult(result); onOpenCRSimulation() }}>
                                  加载到 CR 工作区
                                </button>
                                <button type="button" className="workbench-secondary px-1.5 py-0.5 text-[10px]" onClick={() => { controller.loadCRResult(result); onOpenAnalysis() }}>
                                  光谱分析
                                </button>
                              </div>
                            </td>
                          </tr>
                        )
                      })}
                    </tbody>
                  </table>
                </div>
              ) : (
                <p className="rounded border border-dashed border-slate-300 bg-slate-50 p-3 text-xs text-slate-500">尚无完成的对照模型结果；失败或等待中的模型见上方状态。</p>
              )}
              <div className="space-y-2">
                {results.map((result) => (
                  <details key={result.model_id} className="rounded border border-slate-200 bg-slate-50 p-2 text-[11px]">
                    <summary className="cursor-pointer font-medium text-slate-800">{result.model_id} 质量与来源详情</summary>
                    <div className="mt-2">
                      <CRResultStatusStrip result={result} model={modelById(catalog, result.model_id)} />
                      <ul className="mt-1 list-disc space-y-0.5 pl-4 text-amber-900">
                        {result.warnings.map((warning) => <li key={warning}>{warning}</li>)}
                      </ul>
                    </div>
                  </details>
                ))}
              </div>
            </section>
          </>
        ) : (
          <section className="workbench-card p-6 text-xs text-slate-600">
            <h2 className="text-sm font-semibold text-slate-900">尚未运行模型对照</h2>
            <p className="mt-1 leading-5">
              在左侧勾选至少两个兼容且 model_scope 相同的模型后运行。系统顺序调用真实 CR 研究接口，并分别保留各模型的条件身份、观测身份、数值验收、适用域与截断/来源差异。
            </p>
          </section>
        )}
      </div>
    </div>
  )
}
