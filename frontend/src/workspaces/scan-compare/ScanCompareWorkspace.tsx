import { useMemo, useState } from 'react'
import { useWorkbench } from '../../hooks/useWorkbench.ts'
import { ErrorAlert, InfoBadge } from '../../components/shared/StatusBanner.tsx'
import { SpectrumChart } from '../../components/spectrum/SpectrumChart.tsx'
import { CRResultStatusStrip } from '../../components/cr/CRStatus.tsx'
import type { CRModelInfo, CRResearchResult } from '../../types/crResearch.ts'
import {
  CR_AVAILABILITY_LABELS,
  CR_MODE_LABELS,
  CR_ROLE_LABELS,
  CR_STATUS_LABELS,
  groupCRModels,
  modelById,
  numberToInput,
  solverAcceptancePassed,
  validateCRDraft,
} from '../../utils/crResearch.ts'
import { saveFile } from '../../utils/crExport.ts'

type CompareTab = 'compare' | 'scan'
type ChartMode = 'source' | 'instrument'

const SERIES_COLORS = ['#184b54', '#c2410c', '#2563eb', '#7c3aed', '#0f766e', '#be123c', '#4d7c0f', '#a16207', '#475569']

function defaultCompareSelection(models: CRModelInfo[], selectedModelId: string): string[] {
  const available = models.filter((model) => model.availability === 'available')
  const result: string[] = []
  if (available.some((model) => model.model_id === selectedModelId)) result.push(selectedModelId)
  const explicit = available.find((model) => model.role === 'explicit_research_candidate' && !result.includes(model.model_id))
  if (explicit) result.push(explicit.model_id)
  for (const candidate of available) {
    if (result.length >= 2) break
    if (!result.includes(candidate.model_id)) result.push(candidate.model_id)
  }
  return result
}

function scanDefaultValues(axis: 'te_eV' | 'ne_m3', model: CRModelInfo | null): string {
  if (axis === 'ne_m3') return '1e16, 1e17, 1e18'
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
  return Array.from({ length: 5 }, (_, index) => numberToInput(Number((lo + ((hi - lo) * index) / 4).toFixed(4)))).join(', ')
}

function axesMatch(base: number[], other: number[]): boolean {
  if (base.length !== other.length) return false
  return base.every((value, index) => Math.abs(value - other[index]) <= 1e-9 * Math.max(1, Math.abs(value)))
}

function parseScanValues(text: string): number[] {
  return text.split(/[\s,，;；]+/).map((token) => token.trim()).filter(Boolean).map(Number)
}

function comparisonSummary(results: CRResearchResult[]) {
  return {
    generated_at: new Date().toISOString(),
    research_only: true,
    production_admission: false,
    condition_identity: results[0]?.condition_identity ?? null,
    model_count: results.length,
    results: results.map((result) => ({
      model_id: result.model_id,
      model_version: result.model_version,
      dataset_sha256: result.dataset_sha256,
      condition_identity: result.condition_identity,
      observation_identity: result.observation_identity,
      input: result.input,
      fractions: result.fractions,
      line_count: result.line_count,
      key_lines: result.key_lines,
      applicability_status: result.applicability_status,
      applicability_basis: result.applicability_basis,
      solver_acceptance: result.solver_acceptance,
      warnings: result.warnings,
      full_line_radiance_W_m2_sr: result.full_line_radiance_W_m2_sr,
      visible_line_radiance_W_m2_sr: result.visible_line_radiance_W_m2_sr,
    })),
  }
}

function keyLineCell(result: CRResearchResult) {
  const lines = result.key_lines ?? []
  if (lines.length === 0) return '—'
  return lines.map((line) => `${line.name}: ${line.radiance_W_m2_sr === null ? '未定义' : line.radiance_W_m2_sr.toExponential(3)}`).join('；')
}

export function ScanCompareWorkspace({
  onOpenCRSimulation,
  onOpenAnalysis,
}: {
  onOpenCRSimulation: () => void
  onOpenAnalysis: () => void
}) {
  const { state, controller } = useWorkbench()
  const cr = state.crResearch
  const catalog = cr.catalog
  const [tab, setTab] = useState<CompareTab>('compare')
  const [touchedSelection, setTouchedSelection] = useState(false)
  const [selectedIds, setSelectedIds] = useState<string[]>([])
  const [chartMode, setChartMode] = useState<ChartMode>('source')
  const [scanAxis, setScanAxisState] = useState<'te_eV' | 'ne_m3'>('te_eV')
  const [selectedScanValue, setSelectedScanValue] = useState<number | null>(null)
  const [scanChartMode, setScanChartMode] = useState<ChartMode>('source')

  const models = useMemo(() => catalog?.models ?? [], [catalog])
  const model = modelById(catalog, cr.selected_model_id)
  const groups = useMemo(() => groupCRModels(models), [models])
  const defaultSelection = useMemo(
    () => defaultCompareSelection(models, cr.selected_model_id),
    [models, cr.selected_model_id],
  )
  const effectiveSelection = touchedSelection ? selectedIds : defaultSelection

  const compatibility = useMemo(() => {
    const map = new Map<string, { valid: boolean; issues: string[] }>()
    for (const item of models) {
      const validation = validateCRDraft({ ...cr.draft, model_id: item.model_id }, item)
      map.set(item.model_id, { valid: validation.valid, issues: validation.issues.map((issue) => issue.message) })
    }
    return map
  }, [models, cr.draft])

  const toggleModel = (modelId: string) => {
    setTouchedSelection(true)
    setSelectedIds((previous) => {
      const base = touchedSelection ? previous : defaultSelection
      return base.includes(modelId) ? base.filter((id) => id !== modelId) : [...base, modelId]
    })
  }

  const effectiveScanAxis = cr.draft.mode === 'quasineutral' && scanAxis === 'ne_m3' ? 'te_eV' : scanAxis
  const scanDefaultsKey = `${cr.selected_model_id}|${effectiveScanAxis}|${cr.draft.mode}`
  const [scanInput, setScanInput] = useState<{ key: string; text: string }>({ key: '', text: '' })
  const setScanAxis = (axis: 'te_eV' | 'ne_m3') => setScanAxisState(axis)
  const scanValuesText = scanInput.key === scanDefaultsKey
    ? scanInput.text
    : scanDefaultValues(effectiveScanAxis, model)
  const setScanValuesText = (text: string) => setScanInput({ key: scanDefaultsKey, text })
  const scanValues = useMemo(() => parseScanValues(scanValuesText), [scanValuesText])
  const scanIssues = useMemo(() => {
    const issues: string[] = []
    if (scanValues.length < 2) issues.push('扫描至少需要 2 个数值（用逗号或空格分隔）。')
    if (scanValues.some((value) => !Number.isFinite(value))) issues.push('扫描值必须是有限数值。')
    if (new Set(scanValues).size !== scanValues.length) issues.push('扫描值不能重复。')
    if (!model) issues.push('请先选择科研模型。')
    if (cr.draft.mode === 'quasineutral' && effectiveScanAxis === 'ne_m3') issues.push('准中性模式不允许扫描固定电子密度。')
    if (model && issues.length === 0) {
      for (const value of scanValues) {
        const validation = validateCRDraft({ ...cr.draft, [effectiveScanAxis]: numberToInput(value) }, model)
        if (!validation.valid) issues.push(`${effectiveScanAxis === 'te_eV' ? 'Te' : 'ne'}=${value}：${validation.issues.map((issue) => issue.message).join(' ')}`)
      }
    }
    return issues
  }, [scanValues, model, effectiveScanAxis, cr.draft])

  const results = cr.comparison.results
  const firstResult = results[0] ?? null
  const comparePending = cr.comparison.status === 'pending'
  const compareAxis = chartMode === 'source' ? 'theory' : 'instrument'
  const axisCompatible = firstResult !== null && results.every((result) => axesMatch(
    compareAxis === 'theory' ? firstResult.theory_wavelength_nm : firstResult.instrument_pixel_nm,
    compareAxis === 'theory' ? result.theory_wavelength_nm : result.instrument_pixel_nm,
  ))
  const overlayX = firstResult ? (compareAxis === 'theory' ? firstResult.theory_wavelength_nm : firstResult.instrument_pixel_nm) : []
  const overlaySeries = results.map((result, index) => ({
    name: `${result.model_id}${result.input.te_eV !== undefined ? ` · Te=${result.input.te_eV} eV` : ''}`,
    data: compareAxis === 'theory' ? result.theory_radiance_W_m2_sr_nm : result.instrument_expected_counts,
    color: SERIES_COLORS[index % SERIES_COLORS.length],
  }))

  const compareDraftMismatch = useMemo(() => {
    if (!firstResult || results.length === 0) return false
    const input = firstResult.input
    const draft = cr.draft
    return Number(draft.te_eV) !== (input.te_eV ?? Number.NaN)
      || Number(draft.ne_m3) !== (input.ne_m3 ?? Number.NaN)
      || Number(draft.total_ar_m3) !== (input.total_ar_m3 ?? Number.NaN)
      || Number(draft.min_nm) !== (input.min_nm ?? Number.NaN)
      || Number(draft.max_nm) !== (input.max_nm ?? Number.NaN)
      || draft.mode !== (input.mode ?? 'fixed_ne')
  }, [cr.draft, firstResult, results.length])

  const scanPending = cr.scan.status === 'pending'
  const scanPoints = cr.scan.points
  const selectedPoint = scanPoints.find((point) => point.value === selectedScanValue) ?? scanPoints.at(-1) ?? null

  const exportComparison = () => {
    if (!firstResult) return
    saveFile(
      `cr-model-comparison-${firstResult.observation_identity.slice(0, 12)}.json`,
      JSON.stringify(comparisonSummary(results), null, 2),
      'application/json',
    )
  }

  const exportScan = () => {
    if (scanPoints.length === 0) return
    const first = scanPoints[0].result
    const payload = {
      generated_at: new Date().toISOString(),
      research_only: true,
      production_admission: false,
      axis: cr.scan.axis,
      model_id: first.model_id,
      dataset_sha256: first.dataset_sha256,
      points: scanPoints.map((point) => ({
        value: point.value,
        te_eV: point.te_eV,
        ne_m3: point.ne_m3,
        condition_identity: point.result.condition_identity,
        observation_identity: point.result.observation_identity,
        fractions: point.result.fractions,
        line_count: point.result.line_count,
        key_lines: point.result.key_lines,
        applicability_status: point.result.applicability_status,
        solver_acceptance: point.result.solver_acceptance,
        warnings: point.result.warnings,
      })),
    }
    saveFile(
      `cr-${cr.scan.axis ?? 'scan'}-${first.observation_identity.slice(0, 12)}.json`,
      JSON.stringify(payload, null, 2),
      'application/json',
    )
  }

  if (!catalog) {
    return (
      <div className="workbench-card space-y-3">
        <ErrorAlert message={cr.catalog_error ?? (cr.catalog_status === 'loading' ? '正在读取 CR 模型注册表…' : 'CR 模型注册表尚未加载。')} />
        {cr.catalog_status === 'failed' && (
          <button type="button" className="workbench-secondary text-xs" onClick={() => void controller.loadCRCatalog(true)}>
            重试读取模型注册表
          </button>
        )}
      </div>
    )
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <nav aria-label="对照与扫描任务" className="flex flex-wrap gap-1.5">
          <button type="button" aria-pressed={tab === 'compare'} onClick={() => setTab('compare')} className="workbench-task">
            同工况模型对照
          </button>
          <button type="button" aria-pressed={tab === 'scan'} onClick={() => setTab('scan')} className="workbench-task">
            Te / ne 参数扫描
          </button>
        </nav>
        <div className="flex flex-wrap gap-2">
          <button type="button" className="workbench-secondary text-xs" onClick={onOpenCRSimulation}>
            返回氩 CR 模拟
          </button>
        </div>
      </div>

      <div className="workbench-card space-y-2 p-3 text-xs">
        <div className="flex flex-wrap items-center gap-2">
          <InfoBadge tone="neutral">共享工况来自当前 CR 草稿</InfoBadge>
          <span>模型：{model?.version_label ?? '未选择'}（{model ? CR_ROLE_LABELS[model.role] ?? model.role : '—'}）</span>
        </div>
        <p className="text-slate-600">
          Te {cr.draft.te_eV || '—'} eV · {CR_MODE_LABELS[cr.draft.mode]} · ne {cr.draft.mode === 'fixed_ne' ? `${cr.draft.ne_m3 || '—'} m⁻³` : '由准中性推导'}
          {' '}· 总氩/固定 Ar II 密度 {cr.draft.total_ar_m3 || '—'} m⁻³ · 波段 {cr.draft.min_nm || '—'}–{cr.draft.max_nm || '—'} nm
        </p>
        <p className="text-[11px] text-slate-500">如需修改条件，请返回“氩 CR 模拟”左侧参数面板；本页只读取当前共享草稿，不会静默改动条件。</p>
      </div>

      {tab === 'compare' && (
        <div className="grid gap-4 lg:grid-cols-[320px_minmax(0,1fr)]">
          <div className="workbench-card space-y-3 p-3.5">
            <div>
              <h2 className="text-sm font-semibold text-slate-900">选择对照模型（同工况）</h2>
              <p className="mt-1 text-[11px] leading-5 text-slate-600">
                所有选中模型使用完全相同的 Te、密度、波段与观测参数；不兼容当前工况或资产缺失的模型会被明确拒绝，不会自动换条件或回退模型。
              </p>
            </div>
            <div className="max-h-[520px] space-y-3 overflow-y-auto pr-1">
              {groups.map((group) => (
                <fieldset key={group.id} className="space-y-1.5">
                  <legend className="text-[11px] font-semibold text-slate-700">{group.label}</legend>
                  {group.models.map((item) => {
                    const compat = compatibility.get(item.model_id)
                    const disabled = item.availability !== 'available'
                    const checked = effectiveSelection.includes(item.model_id)
                    return (
                      <label key={item.model_id} className={`block rounded border p-2 text-[11px] ${disabled ? 'border-slate-200 bg-slate-50 text-slate-400' : 'border-slate-200 bg-white text-slate-700'}`}>
                        <span className="flex items-start gap-2">
                          <input
                            type="checkbox"
                            checked={checked}
                            disabled={disabled}
                            onChange={() => toggleModel(item.model_id)}
                            className="mt-0.5"
                          />
                          <span className="min-w-0 flex-1">
                            <span className="block font-medium">{item.version_label}</span>
                            <span className="block text-[10px] text-slate-500">
                              {CR_AVAILABILITY_LABELS[item.availability] ?? item.availability} · {item.level_count ?? '—'} 态
                            </span>
                            {!compat?.valid && (
                              <span className="mt-1 block text-[10px] leading-4 text-amber-800">
                                与当前工况不兼容：{compat?.issues.join(' ')}
                              </span>
                            )}
                          </span>
                        </span>
                      </label>
                    )
                  })}
                </fieldset>
              ))}
            </div>
            <div className="space-y-2 border-t border-slate-200 pt-3">
              <button
                type="button"
                className="workbench-primary w-full"
                disabled={comparePending || effectiveSelection.length < 2 || effectiveSelection.some((id) => !compatibility.get(id)?.valid)}
                onClick={() => void controller.runCRComparison(effectiveSelection)}
              >
                {comparePending ? '顺序计算对照中…' : `运行同工况模型对照（${effectiveSelection.length} 个）`}
              </button>
              {comparePending && (
                <button type="button" className="workbench-secondary w-full text-xs" onClick={() => controller.cancelCRComparison()}>
                  停止对照
                </button>
              )}
              {effectiveSelection.length < 2 && (
                <p className="text-[11px] text-amber-800">请至少选择两个资产可用且与当前工况兼容的模型。</p>
              )}
            </div>
            <ErrorAlert message={cr.comparison.error} />
          </div>

          <div className="min-w-0 space-y-4">
            {comparePending && cr.comparison.pending_model_id && (
              <p className="rounded border border-slate-200 bg-slate-50 p-2 text-xs text-slate-600" role="status">
                正在顺序调用受控研究接口：{cr.comparison.pending_model_id}（已返回 {results.length} / {cr.comparison.model_ids.length} 个模型）。
              </p>
            )}

            {firstResult ? (
              <>
                <section className="workbench-card space-y-3 p-3.5">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <h2 className="text-sm font-semibold text-slate-900">同工况多模型光谱叠加</h2>
                      <p className="text-[11px] text-slate-500">
                        条件身份 {firstResult.condition_identity.slice(0, 20)}… · {results.length} 个模型 · 共享同一输入条件
                      </p>
                    </div>
                    <div className="flex flex-wrap gap-1">
                      {([
                        ['source', '理论源谱叠加'],
                        ['instrument', '虚拟仪器谱叠加'],
                      ] as Array<[ChartMode, string]>).map(([mode, label]) => (
                        <button key={mode} type="button" className="workbench-task text-xs" aria-pressed={chartMode === mode} onClick={() => setChartMode(mode)}>
                          {label}
                        </button>
                      ))}
                    </div>
                  </div>
                  {compareDraftMismatch && (
                    <p className="rounded border border-amber-200 bg-amber-50 p-2 text-[11px] text-amber-900">
                      当前草图参数已与下列对照结果不同；以下结果仍对应对照运行时的条件，重新运行即可更新。
                    </p>
                  )}
                  {axisCompatible ? (
                    <SpectrumChart
                      x={overlayX}
                      series={overlaySeries}
                      xLabel={chartMode === 'source' ? '真空波长 / nm' : '真空像素中心 / nm'}
                      yLabel={chartMode === 'source' ? '光谱辐射亮度 / W·m⁻²·sr⁻¹·nm⁻¹' : '期望计数（未标定）'}
                      physicalXAxis
                      height={390}
                      ariaLabel="同工况多模型光谱叠加"
                    />
                  ) : (
                    <div className="space-y-3">
                      <p className="rounded border border-amber-200 bg-amber-50 p-2 text-[11px] text-amber-900">
                        所选模型返回的波长/像素网格不一致，无法在不重采样的情况下叠加；下面分别展示各模型自身的定量光谱。
                      </p>
                      {results.map((result, index) => (
                        <div key={result.model_id} className="rounded border border-slate-200 p-2">
                          <h3 className="mb-1 text-xs font-semibold text-slate-800">{result.model_version}</h3>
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
                            height={260}
                            ariaLabel={`${result.model_id} 光谱`}
                          />
                        </div>
                      ))}
                    </div>
                  )}
                </section>

                <section className="workbench-card space-y-3 p-3.5">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <h2 className="text-sm font-semibold text-slate-900">模型对照指标表</h2>
                    <button type="button" className="workbench-secondary text-xs" onClick={exportComparison}>
                      导出模型对照摘要 JSON
                    </button>
                  </div>
                  <div className="overflow-x-auto">
                    <table className="w-full border-collapse text-left text-[11px]" data-testid="cr-comparison-table">
                      <thead className="bg-slate-50 text-slate-500">
                        <tr>
                          <th className="px-2 py-1.5">模型</th>
                          <th className="px-2 py-1.5">粒子分数</th>
                          <th className="px-2 py-1.5">谱线数</th>
                          <th className="px-2 py-1.5">关键谱线辐射亮度</th>
                          <th className="px-2 py-1.5">数值验收</th>
                          <th className="px-2 py-1.5">物理适用性</th>
                          <th className="px-2 py-1.5">身份与操作</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100 align-top">
                        {results.map((result) => (
                          <tr key={result.model_id}>
                            <td className="px-2 py-2">
                              <div className="font-medium">{result.model_id}</div>
                              <div className="text-[10px] text-slate-500">{result.model_version}</div>
                            </td>
                            <td className="px-2 py-2 font-mono">
                              {Object.entries(result.fractions).map(([species, fraction]) => (
                                <div key={species}>{species}: {fraction.toExponential(3)}</div>
                              ))}
                            </td>
                            <td className="px-2 py-2 font-mono">{result.line_count}</td>
                            <td className="max-w-[230px] px-2 py-2 font-mono text-[10px] leading-4">{keyLineCell(result)}</td>
                            <td className="px-2 py-2">
                              <InfoBadge tone={solverAcceptancePassed(result) ? 'ok' : 'blocked'}>
                                {solverAcceptancePassed(result) ? '通过' : '未通过'}
                              </InfoBadge>
                            </td>
                            <td className="max-w-[180px] px-2 py-2 text-[10px] leading-4">
                              {CR_STATUS_LABELS[result.applicability_status] ?? result.applicability_status}
                            </td>
                            <td className="px-2 py-2">
                              <div className="space-y-1 font-mono text-[10px]">
                                <div>obs {result.observation_identity.slice(0, 12)}</div>
                                <div>sha {result.dataset_sha256.slice(0, 12)}…</div>
                              </div>
                              <div className="mt-1 flex flex-wrap gap-1">
                                <button
                                  type="button"
                                  className="workbench-secondary px-1.5 py-0.5 text-[10px]"
                                  onClick={() => {
                                    controller.loadCRResult(result)
                                    onOpenCRSimulation()
                                  }}
                                >
                                  加载到 CR 工作区
                                </button>
                                <button
                                  type="button"
                                  className="workbench-secondary px-1.5 py-0.5 text-[10px]"
                                  onClick={() => {
                                    controller.loadCRResult(result)
                                    onOpenAnalysis()
                                  }}
                                >
                                  光谱分析
                                </button>
                              </div>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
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
                  在左侧勾选至少两个兼容模型后运行。系统会依次调用真实的 CR 研究接口（避免并发锁冲突），并保留各模型的结果身份、质量状态与警告。
                </p>
              </section>
            )}
          </div>
        </div>
      )}

      {tab === 'scan' && (
        <div className="grid gap-4 lg:grid-cols-[340px_minmax(0,1fr)]">
          <div className="workbench-card space-y-3 p-3.5">
            <div>
              <h2 className="text-sm font-semibold text-slate-900">Te / ne 参数扫描（真实计算服务）</h2>
              <p className="mt-1 text-[11px] leading-5 text-slate-600">
                每个扫描点都通过 /api/scene-lab/virtual/coupled-cr/research 逐个实际求解；不插值、不伪造结果。McElroy 冻结节点模型仅允许节点值；准中性模式不能扫描固定 ne。
              </p>
            </div>
            <label className="block text-xs font-medium text-slate-700">
              扫描轴
              <select
                name="scan-axis"
                value={effectiveScanAxis}
                onChange={(event) => setScanAxis(event.target.value as 'te_eV' | 'ne_m3')}
                className="workbench-input mt-1 block w-full"
              >
                <option value="te_eV">电子温度 Te（eV）</option>
                <option value="ne_m3" disabled={cr.draft.mode === 'quasineutral'}>电子密度 ne（m⁻³，仅固定密度模式）</option>
              </select>
            </label>
            {effectiveScanAxis === 'te_eV' && model?.temperature_nodes_eV && (
              <p className="rounded border border-amber-200 bg-amber-50 p-2 text-[11px] leading-5 text-amber-900">
                该模型冻结节点：{model.temperature_nodes_eV.map((value) => value.toFixed(2)).join('、')} eV。请仅填写这些值。
              </p>
            )}
            <label className="block text-xs font-medium text-slate-700">
              扫描值（逗号或空格分隔，至少 2 个）
              <textarea
                name="scan-values"
                rows={3}
                value={scanValuesText}
                onChange={(event) => setScanValuesText(event.target.value)}
                className="workbench-input mt-1 block w-full font-mono text-xs"
              />
            </label>
            <button
              type="button"
              className="workbench-secondary w-full text-xs"
              onClick={() => setScanValuesText(scanDefaultValues(effectiveScanAxis, model))}
            >
              恢复当前模型默认扫描值
            </button>
            {scanIssues.length > 0 ? (
              <ul className="list-disc space-y-0.5 rounded border border-red-200 bg-red-50 p-2 pl-5 text-[11px] text-red-800" aria-label="扫描预检错误">
                {scanIssues.map((issue) => <li key={issue}>{issue}</li>)}
              </ul>
            ) : (
              <p className="text-[11px] text-emerald-800">扫描预检通过：{scanValues.length} 个扫描点，全部通过模型约束校验。</p>
            )}
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                className="workbench-primary flex-1"
                disabled={scanPending || scanIssues.length > 0}
                onClick={() => { setSelectedScanValue(null); void controller.runCRScan(effectiveScanAxis, scanValues) }}
              >
                {scanPending ? '顺序扫描中…' : `运行 ${scanValues.length} 点扫描`}
              </button>
              {scanPending && (
                <button type="button" className="workbench-secondary text-xs" onClick={() => controller.cancelCRScan()}>
                  停止扫描
                </button>
              )}
            </div>
            {scanPending && (
              <p className="text-[11px] text-slate-600" role="status">
                已完成 {scanPoints.length} / {cr.scan.values.length} 点
                {cr.scan.pending_value !== null ? `，正在计算 ${cr.scan.pending_value}` : ''}
              </p>
            )}
            <ErrorAlert message={cr.scan.error} />
          </div>

          <div className="min-w-0 space-y-4">
            {scanPoints.length > 0 ? (
              <>
                <section className="workbench-card space-y-3 p-3.5">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <h2 className="text-sm font-semibold text-slate-900">扫描结果点（{scanPoints.length} / {cr.scan.values.length}）</h2>
                      <p className="text-[11px] text-slate-500">
                        模型 {scanPoints[0].result.model_id} · 轴 {cr.scan.axis === 'te_eV' ? 'Te (eV)' : 'ne (m⁻³)'} · 点击行查看对应光谱
                      </p>
                    </div>
                    <div className="flex flex-wrap gap-2">
                      <button type="button" className="workbench-secondary text-xs" onClick={exportScan}>导出扫描摘要 JSON</button>
                    </div>
                  </div>
                  <div className="overflow-x-auto">
                    <table className="w-full border-collapse text-left text-[11px]" data-testid="cr-scan-table">
                      <thead className="bg-slate-50 text-slate-500">
                        <tr>
                          <th className="px-2 py-1.5">扫描值</th>
                          <th className="px-2 py-1.5">Te (eV)</th>
                          <th className="px-2 py-1.5">ne (m⁻³)</th>
                          <th className="px-2 py-1.5">粒子分数</th>
                          <th className="px-2 py-1.5">谱线数</th>
                          <th className="px-2 py-1.5">数值验收</th>
                          <th className="px-2 py-1.5">适用域</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100">
                        {scanPoints.map((point) => (
                          <tr
                            key={point.value}
                            className={`cursor-pointer hover:bg-slate-50 ${selectedPoint?.value === point.value ? 'bg-[#e8f2f2]' : ''}`}
                            onClick={() => setSelectedScanValue(point.value)}
                          >
                            <td className="px-2 py-1.5 font-mono">{point.value}</td>
                            <td className="px-2 py-1.5 font-mono">{point.result.input.te_eV ?? point.te_eV}</td>
                            <td className="px-2 py-1.5 font-mono">{point.result.ne_m3.toExponential(3)}</td>
                            <td className="px-2 py-1.5 font-mono">
                              {Object.entries(point.result.fractions).map(([species, fraction]) => (
                                <div key={species}>{species}: {fraction.toExponential(3)}</div>
                              ))}
                            </td>
                            <td className="px-2 py-1.5 font-mono">{point.result.line_count}</td>
                            <td className="px-2 py-1.5">
                              <InfoBadge tone={solverAcceptancePassed(point.result) ? 'ok' : 'blocked'}>
                                {solverAcceptancePassed(point.result) ? '通过' : '未通过'}
                              </InfoBadge>
                            </td>
                            <td className="px-2 py-1.5 text-[10px]">
                              {CR_STATUS_LABELS[point.result.applicability_status] ?? point.result.applicability_status}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </section>

                {selectedPoint && (
                  <section className="workbench-card space-y-3 p-3.5">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <h2 className="text-sm font-semibold text-slate-900">所选扫描点光谱</h2>
                        <p className="text-[11px] text-slate-500">
                          扫描值 {selectedPoint.value} · Te {selectedPoint.te_eV} eV · ne {selectedPoint.ne_m3.toExponential(3)} m⁻³
                        </p>
                      </div>
                      <div className="flex flex-wrap gap-1">
                        {([
                          ['source', '理论源谱'],
                          ['instrument', '虚拟仪器谱'],
                        ] as Array<[ChartMode, string]>).map(([mode, label]) => (
                          <button key={mode} type="button" className="workbench-task text-xs" aria-pressed={scanChartMode === mode} onClick={() => setScanChartMode(mode)}>
                            {label}
                          </button>
                        ))}
                        <button
                          type="button"
                          className="workbench-secondary text-xs"
                          onClick={() => { controller.loadCRResult(selectedPoint.result); onOpenCRSimulation() }}
                        >
                          加载到 CR 工作区
                        </button>
                      </div>
                    </div>
                    <CRResultStatusStrip result={selectedPoint.result} model={modelById(catalog, selectedPoint.result.model_id)} />
                    <SpectrumChart
                      x={scanChartMode === 'source' ? selectedPoint.result.theory_wavelength_nm : selectedPoint.result.instrument_pixel_nm}
                      series={[{
                        name: scanChartMode === 'source' ? '理论源谱（真空）' : '虚拟仪器期望计数（未标定）',
                        data: scanChartMode === 'source' ? selectedPoint.result.theory_radiance_W_m2_sr_nm : selectedPoint.result.instrument_expected_counts,
                        color: scanChartMode === 'source' ? '#184b54' : '#c2410c',
                      }]}
                      xLabel={scanChartMode === 'source' ? '真空波长 / nm' : '真空像素中心 / nm'}
                      yLabel={scanChartMode === 'source' ? '光谱辐射亮度 / W·m⁻²·sr⁻¹·nm⁻¹' : '期望计数（未标定）'}
                      physicalXAxis
                      height={340}
                      ariaLabel="扫描点光谱"
                    />
                  </section>
                )}
              </>
            ) : (
              <section className="workbench-card p-6 text-xs text-slate-600">
                <h2 className="text-sm font-semibold text-slate-900">尚未运行参数扫描</h2>
                <p className="mt-1 leading-5">
                  在左侧确认扫描轴和值后运行。每个点都会调用真实受控研究计算；部分完成或失败时会保留已完成点并显示明确错误原因。
                </p>
              </section>
            )}
          </div>
        </div>
      )}
    </div>
  )
}
