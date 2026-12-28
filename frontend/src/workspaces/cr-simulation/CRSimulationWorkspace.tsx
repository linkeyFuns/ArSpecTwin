import { useMemo, useState, type FormEvent } from 'react'
import { useWorkbench } from '../../hooks/useWorkbench.ts'
import { Field } from '../../components/forms/Field.tsx'
import { ErrorAlert, InfoBadge, MetricCard } from '../../components/shared/StatusBanner.tsx'
import { SpectrumChart, type SpectrumPeakMarker } from '../../components/spectrum/SpectrumChart.tsx'
import { CRLineTable } from '../../components/cr/CRLineTable.tsx'
import { CRPopulationTable } from '../../components/cr/CRPopulationTable.tsx'
import { CRModelStatusStrip, CRResultStatusStrip } from '../../components/cr/CRStatus.tsx'
import type { CRDraft, CRModelInfo, CRResearchResult } from '../../types/crResearch.ts'
import {
  CR_AVAILABILITY_LABELS,
  CR_CHECK_LABELS,
  CR_MODE_LABELS,
  CR_ROLE_LABELS,
  CR_STATUS_LABELS,
  groupCRModels,
  modelById,
  validateCRDraft,
} from '../../utils/crResearch.ts'
import {
  downloadCRInstrumentCsv,
  downloadCRJson,
  downloadCRLinesCsv,
  downloadCRPopulationsCsv,
  downloadCRSourceCsv,
} from '../../utils/crExport.ts'

type ResultTab = 'lines' | 'populations' | 'fractions' | 'quality' | 'diagnostics'
type ChartMode = 'source' | 'instrument'

const CHART_TAB_LABELS: Record<ChartMode, string> = {
  source: '理论源谱',
  instrument: '虚拟仪器谱',
}

function CRModelDetails({ model }: { model: CRModelInfo }) {
  const numberCounts = [model.level_count, model.process_count].filter((value) => value !== null && value !== undefined)
  return (
    <div className="space-y-1.5 rounded-md border border-slate-200 bg-slate-50 p-2.5 text-[11px] leading-5 text-slate-700">
      <div>
        <strong className="text-xs text-slate-900">{model.version_label}</strong>
      </div>
      <p>{CR_ROLE_LABELS[model.role] ?? model.role}</p>
      {numberCounts.length > 0 && (
        <p>{model.level_count ?? '—'} 态 · {model.process_count ?? '—'} 个动力学过程</p>
      )}
      <p className="break-all font-mono text-[10px] text-slate-500">
        SHA-256 {model.dataset_sha256.slice(0, 16)}…
      </p>
      <CRModelStatusStrip model={model} />
      <details className="rounded border border-slate-200 bg-white/70 p-2">
        <summary className="cursor-pointer font-medium text-slate-800">模型身份、来源与完整警告</summary>
        <div className="mt-2 space-y-1.5">
          <p><span className="font-medium">模型说明：</span>{model.scientific_meaning}</p>
          <p><span className="font-medium">注册表角色：</span>{model.role}（{CR_ROLE_LABELS[model.role] ?? model.role}）</p>
          <p><span className="font-medium">模型范围：</span>{model.model_scope}</p>
          <p><span className="font-medium">资产解析：</span>{model.resolution_mode ?? '未解析'} · {CR_AVAILABILITY_LABELS[model.availability] ?? model.availability}（{model.availability_detail}）</p>
          <p className="break-all"><span className="font-medium">完整数据集 SHA-256：</span><span className="font-mono">{model.dataset_sha256}</span></p>
          {model.source_summary && <p><span className="font-medium">数据来源记录：</span>{model.source_summary}</p>}
          {model.evidence_summary && <p><span className="font-medium">证据摘要：</span>{model.evidence_summary}</p>}
          <p><span className="font-medium">证据状态：</span>{model.evidence_status}</p>
          <p><span className="font-medium">许可与访问：</span>{model.license_access}</p>
          {model.temperature_bounds_eV && (
            <p><span className="font-medium">硬温度界：</span>{model.temperature_bounds_eV[0]}–{model.temperature_bounds_eV[1]} eV</p>
          )}
          {model.temperature_domain_eV && (
            <p><span className="font-medium">已扫描证据域：</span>{model.temperature_domain_eV[0]}–{model.temperature_domain_eV[1]} eV</p>
          )}
          {model.temperature_nodes_eV && (
            <p><span className="font-medium">冻结温度节点：</span>{model.temperature_nodes_eV.map((value) => value.toFixed(2)).join('、')} eV</p>
          )}
          {model.applicability_basis && <p><span className="font-medium">适用域依据：</span>{model.applicability_basis}</p>}
          {model.derived_from_model_id && <p><span className="font-medium">派生来源：</span>{model.derived_from_model_id}</p>}
          {model.scientific_warnings.length > 0 && (
            <ul className="list-disc space-y-0.5 pl-4 text-amber-900">
              {model.scientific_warnings.map((warning) => <li key={warning}>{warning}</li>)}
            </ul>
          )}
        </div>
      </details>
    </div>
  )
}

function peaksFromResult(result: CRResearchResult | null): SpectrumPeakMarker[] {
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

function CRResultSummary({ result }: { result: CRResearchResult }) {
  const fractionKeys = result.model_scope === 'internal_ar2_fixed_density_comparison' ? ['ArII'] : ['ArI', 'ArII', 'ArIII']
  return (
    <div className="space-y-3 text-xs">
      <div className="grid gap-2 sm:grid-cols-3">
        {fractionKeys.map((species) => (
          <div key={species} className="rounded-md border border-slate-200 bg-slate-50/70 p-2.5">
            <span className="font-medium text-slate-800">{species} 分数：</span>
            <span className="font-mono">{result.fractions[species]?.toExponential(4) ?? '未提供'}</span>
          </div>
        ))}
      </div>
      <div>
        <h4 className="font-semibold text-slate-800">关键谱线</h4>
        {(result.key_lines ?? []).length > 0 ? (
          <ul className="mt-1 divide-y divide-slate-100 rounded-md border border-slate-200">
            {(result.key_lines ?? []).map((line) => (
              <li key={line.name} className="flex flex-wrap items-center justify-between gap-2 px-2.5 py-1.5">
                <span>{line.name} · {line.wavelength_nm?.toFixed(4) ?? '—'} nm · {line.status}</span>
                <span className="font-mono">
                  {line.radiance_W_m2_sr === null ? '未定义' : `${line.radiance_W_m2_sr.toExponential(4)} W m⁻² sr⁻¹`}
                </span>
              </li>
            ))}
          </ul>
        ) : (
          <p className="mt-1 text-slate-500">当前模型未定义标准关键线（内部对照或缺失跃迁）。</p>
        )}
      </div>
      {(result.main_lines ?? []).length > 0 && (
        <div>
          <h4 className="font-semibold text-slate-800">主要可见线（结果摘要）</h4>
          <ul className="mt-1 list-disc pl-5 leading-5">
            {(result.main_lines ?? []).slice(0, 5).map((line) => (
              <li key={line.transition_id}>
                {line.transition_id} · {line.wavelength_nm.toFixed(4)} nm · {line.radiance_W_m2_sr.toExponential(4)} W m⁻² sr⁻¹
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  )
}

function CRResultQuality({ result }: { result: CRResearchResult }) {
  return (
    <div className="space-y-3 text-xs">
      <CRResultStatusStrip result={result} />
      <div className="grid gap-2 sm:grid-cols-2">
        <MetricCard label="模型标识 / 版本" value={result.model_id} sub={result.model_version} />
        <MetricCard label="数据集 SHA-256" value={`${result.dataset_sha256.slice(0, 20)}…`} sub={`完整值：${result.dataset_sha256}`} />
        <MetricCard label="条件身份" value={result.condition_identity.slice(0, 20)} sub={result.condition_identity} />
        <MetricCard label="观测身份" value={result.observation_identity.slice(0, 20)} sub={result.observation_identity} />
        <MetricCard label="适用域依据" value={CR_STATUS_LABELS[result.applicability_status] ?? result.applicability_status} sub={result.applicability_basis} />
        <MetricCard label="资产解析 / 快照" value={result.asset_resolution_mode} sub={`${result.snapshot_id} · ${result.dataset_schema_version}`} />
      </div>
      {result.license_access && (
        <p><span className="font-medium">许可与访问：</span>{result.license_access}</p>
      )}
      {result.failed_criteria.length > 0 && (
        <p className="rounded border border-amber-200 bg-amber-50 p-2 text-amber-900">
          未通过判据：{result.failed_criteria.join('、')}
        </p>
      )}
      {result.observed_truncation_differences && (
        <p>
          <span className="font-medium">模型计算的截断差异：</span>
          {Object.entries(result.observed_truncation_differences).map(([key, value]) => `${key}=${value.toExponential(3)}`).join('、')}
        </p>
      )}
      {result.observed_net_flux_abs_differences_m3_s && (
        <p>
          <span className="font-medium">净通量绝对差（m⁻³ s⁻¹）：</span>
          {Object.entries(result.observed_net_flux_abs_differences_m3_s).map(([key, value]) => `${key}=${value.toExponential(3)}`).join('、')}
        </p>
      )}
      {result.source_versions && Object.keys(result.source_versions).length > 0 && (
        <details className="rounded border border-slate-200 bg-slate-50 p-2">
          <summary className="cursor-pointer font-medium">源数据版本清单</summary>
          <ul className="mt-1 space-y-0.5 font-mono text-[11px]">
            {Object.entries(result.source_versions).map(([key, value]) => <li key={key}>{key}: {value}</li>)}
          </ul>
        </details>
      )}
      {result.warnings.length > 0 && (
        <div>
          <h4 className="font-semibold text-amber-900">运行警告与科学边界</h4>
          <ul className="mt-1 list-disc space-y-1 pl-5 leading-5 text-amber-900">
            {result.warnings.map((warning) => <li key={warning}>{warning}</li>)}
          </ul>
        </div>
      )}
    </div>
  )
}

function CRResultDiagnostics({ result }: { result: CRResearchResult }) {
  return (
    <div className="space-y-3 text-xs">
      <div className="grid gap-2 sm:grid-cols-3">
        <MetricCard label="稳态矩阵归一化残差" value={result.full_matrix_normalized_residual.toExponential(3)} />
        <MetricCard label="总密度相对误差" value={result.total_density_relative_error.toExponential(3)} />
        <MetricCard label="饱和像素数" value={String(result.instrument_saturated_pixels)} />
      </div>
      <div className="rounded border border-slate-200">
        <table className="w-full text-left text-xs">
          <thead className="bg-slate-50 text-slate-500">
            <tr><th className="px-2 py-1.5">求解验收项</th><th className="px-2 py-1.5">状态</th></tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {Object.entries(result.solver_acceptance).map(([key, value]) => (
              <tr key={key}>
                <td className="px-2 py-1.5">{CR_CHECK_LABELS[key] ?? key}</td>
                <td className="px-2 py-1.5">{value === null ? '不适用' : value ? '通过' : '失败'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p>
        温度求值策略：{result.temperature_evaluation === 'mcelroy-tabulated-nodes/1'
          ? 'McElroy 表节点（无离网格插值）'
          : '按现有速率表规则求值'}
      </p>
      <p>波长窗口：{result.input.min_nm ?? '—'}–{result.input.max_nm ?? '—'} nm · 像素数 {result.input.pixel_count ?? result.instrument_pixel_nm.length} · 光程 {result.input.los_m ?? '—'} m</p>
      {result.timings_s && Object.keys(result.timings_s).length > 0 && (
        <details className="rounded border border-slate-200 bg-slate-50 p-2">
          <summary className="cursor-pointer font-medium">计算耗时明细</summary>
          <ul className="mt-1 font-mono text-[11px]">
            {Object.entries(result.timings_s).map(([key, value]) => <li key={key}>{key}: {value.toFixed(4)} s</li>)}
          </ul>
        </details>
      )}
    </div>
  )
}

export function CRSimulationWorkspace({
  onOpenAnalysis,
  onOpenCompare,
  onOpenResults,
}: {
  onOpenAnalysis: () => void
  onOpenCompare: () => void
  onOpenResults: () => void
}) {
  const { state, controller } = useWorkbench()
  const cr = state.crResearch
  const [chartMode, setChartMode] = useState<ChartMode>('source')
  const [resultTab, setResultTab] = useState<ResultTab>('fractions')
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false)

  const selectedModel = modelById(cr.catalog, cr.selected_model_id)
  const groups = useMemo(() => groupCRModels(cr.catalog?.models ?? []), [cr.catalog])
  const validation = useMemo(() => validateCRDraft(cr.draft, selectedModel), [cr.draft, selectedModel])
  const pending = cr.status === 'pending'
  const stale = cr.status === 'stale' && cr.result !== null
  const peaks = useMemo(() => peaksFromResult(cr.result), [cr.result])

  const patch = (field: keyof CRDraft, value: string | boolean) => {
    controller.editCRDraft({ [field]: value } as Partial<CRDraft>)
  }

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    if (!validation.valid || pending) return
    await controller.runCRResearch()
  }

  const saveRun = () => {
    controller.saveCurrentCRRun()
  }

  if (cr.catalog_status === 'loading' && !cr.catalog) {
    return (
      <div className="workbench-card text-sm text-slate-600" role="status">
        正在读取受控 CR 模型注册表与资产可用性…
      </div>
    )
  }

  if (cr.catalog_status === 'failed' && !cr.catalog) {
    return (
      <div className="workbench-card space-y-3">
        <ErrorAlert message={cr.catalog_error ?? 'CR 模型注册表读取失败。'} />
        <button type="button" className="workbench-secondary text-xs" onClick={() => void controller.loadCRCatalog(true)}>
          重试读取模型注册表
        </button>
      </div>
    )
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2 text-xs text-slate-600">
          <InfoBadge tone="neutral">显式核验资产 · 理论科研候选</InfoBadge>
          <span>默认工作区：直接基于受控模型注册表进行 Ar I / Ar II 耦合 CR 理论计算与光谱导出。</span>
        </div>
        <div className="flex flex-wrap gap-2">
          <button type="button" className="workbench-secondary text-xs" onClick={onOpenCompare}>
            转到参数扫描与模型对照
          </button>
          <button type="button" className="workbench-secondary text-xs" onClick={onOpenResults}>
            查看已保存结果
          </button>
        </div>
      </div>

      <div className={`grid gap-4 ${sidebarCollapsed ? 'lg:grid-cols-[42px_minmax(0,1fr)]' : 'lg:grid-cols-[350px_minmax(0,1fr)] xl:grid-cols-[380px_minmax(0,1fr)]'}`}>
        <aside className="min-w-0">
          {sidebarCollapsed ? (
            <button
              type="button"
              className="workbench-secondary sticky top-4 flex h-10 w-full items-center justify-center text-xs lg:w-10"
              onClick={() => setSidebarCollapsed(false)}
              aria-label="展开参数面板"
              title="展开参数面板"
            >
              <span className="lg:rotate-90">参数面板</span>
            </button>
          ) : (
            <div className="workbench-card sticky top-4 max-h-[calc(100vh-2rem)] space-y-3 overflow-y-auto p-3.5">
              <div className="flex items-center justify-between gap-2">
                <h2 className="text-sm font-semibold text-slate-900">模型与工况参数</h2>
                <button
                  type="button"
                  className="workbench-secondary px-2 py-1 text-[11px]"
                  onClick={() => setSidebarCollapsed(true)}
                >
                  收起
                </button>
              </div>

              <form onSubmit={(event) => void handleSubmit(event)} className="space-y-3">
                <fieldset disabled={pending} className="space-y-3">
                  <Field label="科研模型（按科学角色分组）">
                    <select
                      name="model"
                      value={cr.selected_model_id}
                      onChange={(event) => controller.selectCRModel(event.target.value)}
                      className="workbench-input block w-full"
                    >
                      {groups.map((group) => (
                        <optgroup key={group.id} label={group.label}>
                          {group.models.map((model) => (
                            <option key={model.model_id} value={model.model_id}>
                              {model.version_label}{model.availability === 'available' ? '' : `（${CR_AVAILABILITY_LABELS[model.availability] ?? model.availability}）`}
                            </option>
                          ))}
                        </optgroup>
                      ))}
                    </select>
                  </Field>

                  {selectedModel && <CRModelDetails model={selectedModel} />}

                  <div className="grid grid-cols-2 gap-2.5">
                    <Field label="电子密度模式">
                      <select
                        name="mode"
                        value={cr.draft.mode}
                        onChange={(event) => patch('mode', event.target.value)}
                        className="workbench-input block w-full"
                      >
                        {(Object.keys(CR_MODE_LABELS) as Array<keyof typeof CR_MODE_LABELS>).map((mode) => (
                          <option
                            key={mode}
                            value={mode}
                            disabled={selectedModel ? !selectedModel.supported_modes.includes(mode) : false}
                          >
                            {CR_MODE_LABELS[mode]}
                          </option>
                        ))}
                      </select>
                    </Field>

                    <Field label="电子温度 Te（eV）">
                      {selectedModel?.temperature_nodes_eV && selectedModel.temperature_nodes_eV.length > 0 ? (
                        <select
                          name="te"
                          value={cr.draft.te_eV}
                          onChange={(event) => patch('te_eV', event.target.value)}
                          className="workbench-input block w-full"
                        >
                          {selectedModel.temperature_nodes_eV.map((node) => (
                            <option key={node} value={String(node)}>{node.toFixed(2)} eV（冻结节点）</option>
                          ))}
                        </select>
                      ) : (
                        <input
                          name="te"
                          type="number"
                          step="any"
                          min={selectedModel?.temperature_bounds_eV?.[0] ?? 0.01}
                          max={selectedModel?.temperature_bounds_eV?.[1]}
                          value={cr.draft.te_eV}
                          onChange={(event) => patch('te_eV', event.target.value)}
                          className="workbench-input block w-full"
                        />
                      )}
                    </Field>

                    {cr.draft.mode === 'fixed_ne' && (
                      <Field label="电子密度 ne（m⁻³）">
                        <input
                          name="ne"
                          type="number"
                          step="any"
                          min="1"
                          value={cr.draft.ne_m3}
                          onChange={(event) => patch('ne_m3', event.target.value)}
                          className="workbench-input block w-full"
                        />
                      </Field>
                    )}

                    <Field
                      label={selectedModel?.model_scope === 'internal_ar2_fixed_density_comparison'
                        ? '固定 Ar II 密度（m⁻³）'
                        : '总氩密度（m⁻³）'}
                    >
                      <input
                        name="total"
                        type="number"
                        step="any"
                        min="1"
                        value={cr.draft.total_ar_m3}
                        onChange={(event) => patch('total_ar_m3', event.target.value)}
                        className="workbench-input block w-full"
                      />
                    </Field>
                  </div>

                  {selectedModel?.temperature_nodes_eV && (
                    <p className="rounded border border-amber-200 bg-amber-50 px-2 py-1.5 text-[11px] leading-5 text-amber-900">
                      该模型仅允许冻结 McElroy 温度节点；界面不提供离网格插值。可选节点：{selectedModel.temperature_nodes_eV.map((value) => value.toFixed(2)).join('、')} eV。
                    </p>
                  )}
                  {selectedModel?.temperature_domain_eV && (
                    <p className="text-[11px] leading-5 text-slate-600">
                      已扫描证据域：{selectedModel.temperature_domain_eV[0]}–{selectedModel.temperature_domain_eV[1]} eV
                      {selectedModel.temperature_bounds_eV ? ` · 硬温度界：${selectedModel.temperature_bounds_eV[0]}–${selectedModel.temperature_bounds_eV[1]} eV` : ''}
                    </p>
                  )}

                  <div className="grid grid-cols-2 gap-2.5">
                    <Field label="真空波段下限（nm）">
                      <input name="min" type="number" step="any" min="200" max="1100" value={cr.draft.min_nm}
                        onChange={(event) => patch('min_nm', event.target.value)} className="workbench-input block w-full" />
                    </Field>
                    <Field label="真空波段上限（nm）">
                      <input name="max" type="number" step="any" min="200" max="1100" value={cr.draft.max_nm}
                        onChange={(event) => patch('max_nm', event.target.value)} className="workbench-input block w-full" />
                    </Field>
                    <Field label="仪器线宽 FWHM（nm）">
                      <input name="fwhm" type="number" step="any" min="0.01" max="10" value={cr.draft.instrument_fwhm_nm}
                        onChange={(event) => patch('instrument_fwhm_nm', event.target.value)} className="workbench-input block w-full" />
                    </Field>
                    <Field label="光程（m）">
                      <input name="los" type="number" step="any" min="0" value={cr.draft.los_m}
                        onChange={(event) => patch('los_m', event.target.value)} className="workbench-input block w-full" />
                    </Field>
                    <Field label="仪器像素数">
                      <input name="pixels" type="number" step="1" min="2" max="4096" value={cr.draft.pixel_count}
                        onChange={(event) => patch('pixel_count', event.target.value)} className="workbench-input block w-full" />
                    </Field>
                  </div>

                  <details className="rounded-md border border-slate-200 bg-slate-50/70 p-2">
                    <summary className="cursor-pointer text-xs font-medium text-slate-700">高级观测与转换参数</summary>
                    <div className="mt-2 grid grid-cols-2 gap-2.5">
                      <Field label="理论高斯宽度（nm）">
                        <input name="gaussian_sigma_nm" type="number" step="any" min="0.01" max="2" value={cr.draft.gaussian_sigma_nm}
                          onChange={(event) => patch('gaussian_sigma_nm', event.target.value)} className="workbench-input block w-full" />
                      </Field>
                      <Field label="曝光时间（s）">
                        <input name="exposure_s" type="number" step="any" min="0" value={cr.draft.exposure_s}
                          onChange={(event) => patch('exposure_s', event.target.value)} className="workbench-input block w-full" />
                      </Field>
                      <Field label="计数转换系数（counts m⁻² sr / J）">
                        <input name="conversion" type="number" step="any" min="0" value={cr.draft.conversion_counts_m2_sr_per_joule}
                          onChange={(event) => patch('conversion_counts_m2_sr_per_joule', event.target.value)} className="workbench-input block w-full" />
                      </Field>
                      <label className="flex items-end gap-2 pb-1 text-xs text-slate-700">
                        <input type="checkbox" checked={cr.draft.include_lines}
                          onChange={(event) => patch('include_lines', event.target.checked)} />
                        返回完整谱线表
                      </label>
                    </div>
                  </details>
                </fieldset>

                <div className="space-y-1.5 text-[11px]">
                  {validation.issues.length > 0 ? (
                    <ul className="list-disc space-y-0.5 rounded border border-red-200 bg-red-50 p-2 pl-5 text-red-800" aria-label="参数预检错误">
                      {validation.issues.map((issue) => <li key={`${issue.field}-${issue.message}`}>{issue.message}</li>)}
                    </ul>
                  ) : (
                    <p className="text-emerald-800">参数预检通过，可提交后端受控求解。</p>
                  )}
                  {validation.warnings.length > 0 && (
                    <ul className="list-disc space-y-0.5 rounded border border-amber-200 bg-amber-50 p-2 pl-5 text-amber-900" aria-label="参数预检警告">
                      {validation.warnings.map((warning) => <li key={warning}>{warning}</li>)}
                    </ul>
                  )}
                </div>

                <div className="flex flex-wrap gap-2">
                  <button
                    type="submit"
                    disabled={pending || !validation.valid}
                    className="workbench-primary flex-1"
                  >
                    {pending ? '计算中…' : '计算理论光谱'}
                  </button>
                  {pending && (
                    <button type="button" className="workbench-secondary" onClick={() => controller.cancelCRResearch()}>
                      停止等待
                    </button>
                  )}
                </div>
              </form>

              <ErrorAlert message={cr.error} />

              {cr.result && (
                <div className="space-y-2 border-t border-slate-200 pt-3 text-xs">
                  {stale && (
                    <p className="rounded border border-amber-200 bg-amber-50 p-2 text-[11px] leading-5 text-amber-900" role="status">
                      参数已修改：当前结果已标记为“已过期”，但仍保留显示以便对照；重新计算后更新。
                    </p>
                  )}
                  <div className="flex flex-wrap gap-2">
                    <button type="button" className="workbench-secondary text-xs" onClick={saveRun} disabled={pending}>
                      保存到结果
                    </button>
                    <button type="button" className="workbench-secondary text-xs" onClick={onOpenAnalysis} disabled={pending}>
                      在光谱分析中查看
                    </button>
                  </div>
                </div>
              )}
            </div>
          )}
        </aside>

        <div className="min-w-0 space-y-4">
          {cr.result ? (
            <>
              <section className="workbench-card space-y-3 p-3.5" aria-label="CR 理论光谱">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <h2 className="text-sm font-semibold text-slate-900">氩 CR 理论光谱</h2>
                    {stale && <InfoBadge tone="warn">已过期：结果对应上次参数</InfoBadge>}
                  </div>
                  <div className="flex flex-wrap items-center gap-1" role="tablist" aria-label="光谱视图">
                    {(Object.keys(CHART_TAB_LABELS) as ChartMode[]).map((mode) => (
                      <button
                        key={mode}
                        type="button"
                        role="tab"
                        aria-selected={chartMode === mode}
                        className="workbench-task text-xs"
                        onClick={() => setChartMode(mode)}
                      >
                        {CHART_TAB_LABELS[mode]}
                      </button>
                    ))}
                  </div>
                </div>
                <CRResultStatusStrip result={cr.result} model={selectedModel} />
                {chartMode === 'source' ? (
                  <SpectrumChart
                    x={cr.result.theory_wavelength_nm}
                    series={[{
                      name: '理论源谱（真空）',
                      data: cr.result.theory_radiance_W_m2_sr_nm,
                      color: '#184b54',
                    }]}
                    xLabel="真空波长 / nm"
                    yLabel="光谱辐射亮度 / W·m⁻²·sr⁻¹·nm⁻¹"
                    physicalXAxis
                    height={390}
                    peaks={peaks}
                    ariaLabel="理论源谱"
                  />
                ) : (
                  <SpectrumChart
                    x={cr.result.instrument_pixel_nm}
                    series={[{
                      name: '虚拟仪器期望计数（未标定）',
                      data: cr.result.instrument_expected_counts,
                      color: '#c2410c',
                    }]}
                    xLabel="真空像素中心 / nm"
                    yLabel="期望计数（未标定）"
                    physicalXAxis
                    height={390}
                    peaks={peaks}
                    ariaLabel="仪器期望计数"
                  />
                )}
              </section>

              <section className="workbench-card space-y-3 p-3.5" aria-label="CR 结果与导出">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h2 className="text-sm font-semibold text-slate-900">结果数据、质量记录与导出</h2>
                  <div className="flex flex-wrap gap-1.5">
                    <button type="button" className="workbench-secondary text-xs" onClick={() => downloadCRJson(cr.result!)}>下载结果 JSON</button>
                    <button type="button" className="workbench-secondary text-xs" onClick={() => downloadCRPopulationsCsv(cr.result!)}>下载布居 CSV</button>
                    <button type="button" className="workbench-secondary text-xs" onClick={() => downloadCRLinesCsv(cr.result!)}>下载谱线 CSV</button>
                    <button type="button" className="workbench-secondary text-xs" onClick={() => downloadCRSourceCsv(cr.result!)}>下载源谱 CSV</button>
                    <button type="button" className="workbench-secondary text-xs" onClick={() => downloadCRInstrumentCsv(cr.result!)}>下载仪器谱 CSV</button>
                  </div>
                </div>

                <nav className="flex flex-wrap gap-1.5 border-b border-slate-200 pb-2" aria-label="CR 结果视图">
                  {([
                    ['lines', '谱线识别与表格'],
                    ['populations', '能级布居'],
                    ['fractions', '粒子分数与关键线'],
                    ['quality', '质量、来源与适用域'],
                    ['diagnostics', '求解与仪器诊断'],
                  ] as Array<[ResultTab, string]>).map(([id, label]) => (
                    <button
                      key={id}
                      type="button"
                      aria-pressed={resultTab === id}
                      className="workbench-task text-xs"
                      onClick={() => setResultTab(id)}
                    >
                      {label}
                    </button>
                  ))}
                </nav>

                {resultTab === 'lines' && <CRLineTable result={cr.result} title="谱线识别与强度排序" />}
                {resultTab === 'populations' && <CRPopulationTable result={cr.result} />}
                {resultTab === 'fractions' && <CRResultSummary result={cr.result} />}
                {resultTab === 'quality' && <CRResultQuality result={cr.result} />}
                {resultTab === 'diagnostics' && <CRResultDiagnostics result={cr.result} />}
              </section>
            </>
          ) : (
            <section className="workbench-card space-y-3 p-6" aria-label="CR 理论光谱">
              {pending ? (
                <div className="space-y-2" role="status">
                  <h2 className="text-sm font-semibold text-slate-900">正在求解 Ar I / Ar II 耦合 CR 理论光谱…</h2>
                  <p className="text-xs text-slate-600">后端按受控模型资产与当前工况执行稳态求解、谱线辐射与虚拟仪器投影。</p>
                </div>
              ) : (
                <div className="space-y-2">
                  <h2 className="text-sm font-semibold text-slate-900">尚未生成理论光谱</h2>
                  <p className="text-xs leading-5 text-slate-600">
                    从左侧选择按科学角色分组的模型与条件，点击“计算理论光谱”。结果将保留在本会话中，可继续用于光谱分析、同工况模型对照、参数扫描，并保存到“数据与结果”进行复算核验。
                  </p>
                  {selectedModel && (
                    <p className="text-[11px] leading-5 text-slate-500">
                      当前模型：{selectedModel.version_label} · {selectedModel.level_count ?? '—'} 态 · {CR_ROLE_LABELS[selectedModel.role] ?? selectedModel.role}
                    </p>
                  )}
                  {validation.warnings.length > 0 && (
                    <p className="rounded border border-amber-200 bg-amber-50 p-2 text-[11px] text-amber-900">
                      {validation.warnings.join(' ')}
                    </p>
                  )}
                </div>
              )}
              <div className="rounded-md border border-dashed border-slate-300 bg-slate-50 p-4 text-xs text-slate-500">
                中央光谱区：运行后在此显示可缩放的定量理论源谱与虚拟仪器期望计数；支持悬停读数、对数纵轴、峰值定位与多曲线对照。
              </div>
            </section>
          )}
        </div>
      </div>
    </div>
  )
}
