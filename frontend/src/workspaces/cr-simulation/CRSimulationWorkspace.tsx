import { useMemo, useState, type FormEvent } from 'react'
import { useWorkbench } from '../../hooks/useWorkbench.ts'
import { Field } from '../../components/forms/Field.tsx'
import { ErrorAlert, InfoBadge } from '../../components/shared/StatusBanner.tsx'
import { SpectrumChart } from '../../components/spectrum/SpectrumChart.tsx'
import { CRLineTable } from '../../components/cr/CRLineTable.tsx'
import { CRPopulationTable } from '../../components/cr/CRPopulationTable.tsx'
import { CRResultStatusStrip } from '../../components/cr/CRStatus.tsx'
import type { CRDraft, CRResearchResult } from '../../types/crResearch.ts'
import {
  CR_AVAILABILITY_LABELS,
  CR_MODE_LABELS,
  CR_ROLE_LABELS,
  draftFromRequest,
  groupCRModels,
  isResultStale,
  modelById,
  peaksFromResult,
  recommendedCRModelId,
  slabTransfer,
  validateCRDraft,
} from '../../utils/crResearch.ts'
import {
  downloadCRInstrumentCsv,
  downloadCRJson,
  downloadCRLinesCsv,
  downloadCROpticalDepthCsv,
  downloadCRPopulationsCsv,
  downloadCRSourceCsv,
} from '../../utils/crExport.ts'
import { CRModelDetails } from './CRModelDetails.tsx'
import { DCMSGlobalPanel } from './DCMSGlobalPanel.tsx'
import {
  CRResultContext,
  CRResultDiagnostics,
  CRResultQuality,
  CRResultSummary,
} from './CRResultPanels.tsx'

type ResultTab = 'lines' | 'populations' | 'fractions' | 'quality' | 'diagnostics'
type ChartMode = 'source' | 'emissivity' | 'relative' | 'species' | 'sticks' | 'instrument' | 'continuum'

const CHART_TAB_LABELS: Record<ChartMode, string> = {
  source: '理论源谱',
  emissivity: '体发射系数',
  relative: '相对强度',
  species: '价态分谱',
  sticks: '棒谱',
  instrument: '虚拟仪器谱',
  continuum: '连续谱诊断',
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
  const [speciesView, setSpeciesView] = useState<'all' | 'mixed' | 'ArI' | 'ArII' | 'ArIII'>('all')
  const [comparison, setComparison] = useState<CRResearchResult | null>(null)
  const [resultTab, setResultTab] = useState<ResultTab>('fractions')
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false)

  const selectedModel = modelById(cr.catalog, cr.selected_model_id)
  const result = cr.result
  const slab = result ? slabTransfer(result) : null
  const legacySlabEmissivity = slab !== null && !result?.forward?.emissivity_basis
  const resultModel = result ? modelById(cr.catalog, result.model_id) : null
  const resultModelMissing = result !== null && resultModel === null
  const groups = useMemo(() => groupCRModels(cr.catalog?.models ?? []), [cr.catalog])
  const validation = useMemo(() => validateCRDraft(cr.draft, selectedModel), [cr.draft, selectedModel])
  const recommendedId = useMemo(() => recommendedCRModelId(cr.catalog), [cr.catalog])
  const recommendedModel = modelById(cr.catalog, recommendedId)
  const pending = cr.status === 'pending' && cr.pending_request !== null
  const stale = result !== null && (cr.result_stale || isResultStale(result, cr.draft))
  const peaks = useMemo(() => result?.forward
    ? (result.key_lines ?? []).flatMap((line) => line.wavelength_nm != null && line.radiance_W_m2_sr != null
      ? [{ x: line.wavelength_nm, label: line.name.replace('ArII_', 'Ar II ').replace('ArI_', 'Ar I ').replace('p', '.') }]
      : [])
    : peaksFromResult(result), [result])
  const saving = cr.save_status.status === 'saving'
  const chartModes: ChartMode[] = ['source']
  if (result?.forward?.emissivity_W_m3_sr_nm && !legacySlabEmissivity) chartModes.push('emissivity')
  if (result?.forward?.relative_to_total_peak) chartModes.push('relative')
  if (result?.forward) chartModes.push('species')
  if (result?.lines?.some((line) => line.vacuum_center_nm != null)) chartModes.push('sticks')
  if (result?.instrument_pixel_nm.length) chartModes.push('instrument')
  const continuum = result?.optical_diagnostics?.continuum
  const lineDepth = result?.optical_diagnostics?.line_depth
  if (continuum) chartModes.push('continuum')
  const activeChart = chartModes.includes(chartMode) ? chartMode : 'source'
  const speciesKeys = Object.keys(result?.forward?.species_radiance_W_m2_sr_nm ?? {})
  const effectiveSpeciesView = (
    speciesView === 'all' || speciesView === 'mixed' || speciesKeys.includes(speciesView)
  ) ? speciesView : 'all'
  const sticks = useMemo(() => {
    if (activeChart !== 'sticks' || !result?.lines) return []
    return result.lines.flatMap((line) => line.vacuum_center_nm == null ? [] : [{
      x: line.vacuum_center_nm, y: line.radiance_W_m2_sr,
    }]).sort((a, b) => a.x - b.x)
  }, [activeChart, result])
  const canOverlay = result && comparison && comparison !== result
    && comparison.theory_wavelength_nm.length === result.theory_wavelength_nm.length
    && comparison.theory_wavelength_nm.every((value, index) => result.theory_wavelength_nm[index] === value)

  const patch = (field: keyof CRDraft, value: string | boolean) => {
    controller.editCRDraft({ [field]: value } as Partial<CRDraft>)
  }

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    if (!validation.valid || pending) return
    await controller.runCRResearch()
  }

  const saveRun = async () => {
    await controller.saveCurrentCRRun()
  }

  if (cr.catalog_status === 'loading' && !cr.catalog) {
    return <div className="workbench-card text-sm text-slate-600" role="status">正在读取受控 CR 模型注册表与资产可用性…</div>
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
    <div className="space-y-3">
      <DCMSGlobalPanel />
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2 text-[11px] text-slate-600">
          <InfoBadge tone="neutral">理论研究候选 · 显式核验资产</InfoBadge>
          <span>默认模型服从注册表；当前：{selectedModel?.version_label ?? '未选择'}</span>
          {selectedModel && (
            <span className="font-mono text-[10px] text-slate-500">
              {CR_ROLE_LABELS[selectedModel.role] ?? selectedModel.role} · {selectedModel.level_count ?? '—'} 态
            </span>
          )}
        </div>
        <div className="flex flex-wrap gap-1.5">
          <button type="button" className="workbench-secondary px-2 py-1 text-[11px]" onClick={onOpenCompare}>转到参数扫描与模型对照</button>
          <button type="button" className="workbench-secondary px-2 py-1 text-[11px]" onClick={onOpenResults}>已归档结果</button>
        </div>
      </div>

      <div className={`grid gap-3 ${sidebarCollapsed ? 'lg:grid-cols-[42px_minmax(0,1fr)]' : 'lg:grid-cols-[340px_minmax(0,1fr)] xl:grid-cols-[360px_minmax(0,1fr)]'}`}>
        <aside className="min-w-0">
          {sidebarCollapsed ? (
            <button
              type="button"
              className="workbench-secondary sticky top-3 flex h-10 w-full items-center justify-center text-xs lg:w-10"
              onClick={() => setSidebarCollapsed(false)}
              aria-label="展开参数面板"
              title="展开参数面板"
            >
              <span className="lg:rotate-90">参数面板</span>
            </button>
          ) : (
            <div className="workbench-card sticky top-3 max-h-[calc(100vh-1.5rem)] space-y-3 overflow-y-auto p-3">
              <div className="flex items-center justify-between gap-2">
                <h2 className="text-sm font-semibold text-slate-900">模型与工况参数</h2>
                <button type="button" className="workbench-secondary px-2 py-0.5 text-[11px]" onClick={() => setSidebarCollapsed(true)}>收起</button>
              </div>

              <form onSubmit={(event) => void handleSubmit(event)} className="space-y-3">
                <div className="space-y-3">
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
                  {cr.catalog && cr.selected_model_id === cr.catalog.default_model_id && (
                    <p className="text-[11px] leading-5 text-slate-500">当前为后端注册表默认模型 {cr.catalog.default_model_id}。</p>
                  )}
                  {recommendedModel && recommendedId && recommendedId !== cr.selected_model_id && recommendedModel.availability === 'available' && (
                    <div className="flex flex-wrap items-center justify-between gap-2 rounded border border-[#b9d6d8] bg-[#eef7f7] px-2 py-1.5 text-[11px] text-[#184b54]">
                      <span>注册表推荐的显式研究候选：{recommendedModel.version_label}（不会自动替换默认模型）</span>
                      <button type="button" className="workbench-secondary px-2 py-0.5 text-[10px]" onClick={() => controller.selectCRModel(recommendedId)}>
                        选择推荐候选
                      </button>
                    </div>
                  )}

                  {selectedModel && <CRModelDetails model={selectedModel} />}
                  {!!cr.catalog?.standard_cases?.length && (
                    <Field label="标准工况">
                      <select name="standard_case" value="" className="workbench-input block w-full"
                        onChange={(event) => {
                          const selected = cr.catalog?.standard_cases?.find((item) => item.case_id === event.target.value)
                          if (!selected) return
                          controller.selectCRModel(selected.request.model_id)
                          controller.editCRDraft(draftFromRequest(selected.request))
                          setChartMode('source')
                        }}>
                        <option value="">选择并载入参数</option>
                        {cr.catalog.standard_cases.map((item) =>
                          <option key={item.case_id} value={item.case_id}>{item.label}</option>)}
                      </select>
                    </Field>
                  )}

                  <div className="grid grid-cols-2 gap-2">
                    <Field label="求解模式">
                      <select name="mode" value={cr.draft.mode} onChange={(event) => patch('mode', event.target.value)} className="workbench-input block w-full">
                        {(Object.keys(CR_MODE_LABELS) as Array<keyof typeof CR_MODE_LABELS>).map((mode) => (
                          <option
                            key={mode}
                            value={mode}
                            disabled={
                              mode === 'specified_state'
                                ? !selectedModel?.supports_specified_state
                                : (selectedModel ? !selectedModel.supported_modes.includes(mode) : false)
                            }
                          >
                            {CR_MODE_LABELS[mode]}
                          </option>
                        ))}
                      </select>
                    </Field>

                    <Field label="电子温度 Te（eV）">
                      {cr.draft.temperature_policy === 'frozen_default' && selectedModel?.temperature_nodes_eV && selectedModel.temperature_nodes_eV.length > 0 ? (
                        <select name="te" value={cr.draft.te_eV} onChange={(event) => patch('te_eV', event.target.value)} className="workbench-input block w-full">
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

                    <Field label="温度求值策略">
                      <select name="temperature_policy" value={cr.draft.temperature_policy} onChange={(event) => patch('temperature_policy', event.target.value)} className="workbench-input block w-full">
                        <option value="frozen_default">冻结节点（默认）</option>
                        <option value="continuous_upsilon_logte_v1">连续温度（log-Te，候选）</option>
                        <option value="continuous_upsilon_te_v1">连续温度（linear-Te，候选）</option>
                      </select>
                    </Field>

                    {(cr.draft.mode === 'fixed_ne' || cr.draft.mode === 'specified_state') && (
                      <Field label="电子密度 ne（m⁻³）">
                        <input name="ne" type="number" step="any" min="1" value={cr.draft.ne_m3}
                          onChange={(event) => patch('ne_m3', event.target.value)} className="workbench-input block w-full" />
                      </Field>
                    )}

                    {cr.draft.mode === 'specified_state' ? (
                      <>
                        <Field label="Ar I 数密度（m⁻³）">
                          <input name="species_ar1_m3" type="number" step="any" min="0" value={cr.draft.species_ar1_m3}
                            onChange={(event) => patch('species_ar1_m3', event.target.value)} className="workbench-input block w-full" />
                        </Field>
                        <Field label="Ar II 数密度（m⁻³）">
                          <input name="species_ar2_m3" type="number" step="any" min="0" value={cr.draft.species_ar2_m3}
                            onChange={(event) => patch('species_ar2_m3', event.target.value)} className="workbench-input block w-full" />
                        </Field>
                        <Field label="Ar III 数密度（m⁻³）">
                          <input name="species_ar3_m3" type="number" step="any" min="0" value={cr.draft.species_ar3_m3}
                            onChange={(event) => patch('species_ar3_m3', event.target.value)} className="workbench-input block w-full" />
                        </Field>
                      </>
                    ) : (
                    <>
                    <Field label="密度输入方式">
                      <select name="density_input_mode" value={cr.draft.density_input_mode} onChange={(event) => patch('density_input_mode', event.target.value)} className="workbench-input block w-full">
                        <option value="density">直接指定数密度</option>
                        <option value="pressure">由气压与 Tg 换算</option>
                      </select>
                    </Field>

                    {cr.draft.density_input_mode === 'density' ? (
                      <Field label={selectedModel?.model_scope === 'internal_ar2_fixed_density_comparison' ? '固定 Ar II 密度（m⁻³）' : '总氩密度（m⁻³）'}>
                        <input name="total" type="number" step="any" min="1" value={cr.draft.total_ar_m3}
                          onChange={(event) => patch('total_ar_m3', event.target.value)} className="workbench-input block w-full" />
                      </Field>
                    ) : (
                      <>
                        <Field label="气压 p（Pa）">
                          <input name="pressure_Pa" type="number" step="any" min="0" value={cr.draft.pressure_Pa}
                            onChange={(event) => patch('pressure_Pa', event.target.value)} className="workbench-input block w-full" />
                        </Field>
                        <Field label="气体温度 Tg（K）">
                          <input name="gas_temperature_K" type="number" step="any" min="1" value={cr.draft.gas_temperature_K}
                            onChange={(event) => patch('gas_temperature_K', event.target.value)} className="workbench-input block w-full" />
                        </Field>
                        <Field label="状态方程假设">
                          <select name="pressure_eos" value={cr.draft.pressure_eos} onChange={(event) => patch('pressure_eos', event.target.value)} className="workbench-input block w-full">
                            <option value="heavy_ideal_gas">重粒子理想气体</option>
                            <option value="two_temperature_ideal_gas">双温理想气体（含电子压）</option>
                          </select>
                        </Field>
                      </>
                    )}
                    </>
                    )}
                  </div>

                  {selectedModel?.temperature_nodes_eV && (
                    <p className="rounded border border-amber-200 bg-amber-50 px-2 py-1.5 text-[11px] leading-5 text-amber-900">
                      {cr.draft.temperature_policy === 'frozen_default'
                        ? `冻结策略可用节点：${selectedModel.temperature_nodes_eV.map((value) => value.toFixed(2)).join('、')} eV。`
                        : '连续温度属于研究候选。请根据结果中的适用域与证据状态判断是否适用于当前工况。'}
                    </p>
                  )}
                  {selectedModel?.temperature_domain_eV && (
                    <p className="text-[11px] leading-5 text-slate-600">
                      已扫描证据域：{selectedModel.temperature_domain_eV[0]}–{selectedModel.temperature_domain_eV[1]} eV
                      {selectedModel.temperature_bounds_eV ? ` · 硬温度界：${selectedModel.temperature_bounds_eV[0]}–${selectedModel.temperature_bounds_eV[1]} eV` : ''}
                    </p>
                  )}

                  <div className="grid grid-cols-2 gap-2">
                    <Field label="真空波段下限（nm）">
                      <input name="min" type="number" step="any" min="200" max="1100" value={cr.draft.min_nm}
                        onChange={(event) => patch('min_nm', event.target.value)} className="workbench-input block w-full" />
                    </Field>
                    <Field label="真空波段上限（nm）">
                      <input name="max" type="number" step="any" min="200" max="1100" value={cr.draft.max_nm}
                        onChange={(event) => patch('max_nm', event.target.value)} className="workbench-input block w-full" />
                    </Field>
                    <Field label="光程（m）">
                      <input name="los" type="number" step="any" min="0" value={cr.draft.los_m}
                        onChange={(event) => patch('los_m', event.target.value)} className="workbench-input block w-full" />
                    </Field>
                    <Field label="源谱线型">
                      <select name="line_policy" value={cr.draft.line_policy} onChange={(event) => patch('line_policy', event.target.value)} className="workbench-input block w-full">
                        <option value="thin_gaussian_v1">固定高斯（默认）</option>
                        <option value="physical_voigt_v1">物理展宽 Voigt（窄窗）</option>
                      </select>
                    </Field>
                    {cr.draft.line_policy === 'thin_gaussian_v1' ? (
                      <Field label="源谱高斯 σ（nm）">
                        <input name="gaussian_sigma_nm" type="number" step="any" min="0.01" max="2" value={cr.draft.gaussian_sigma_nm}
                          onChange={(event) => patch('gaussian_sigma_nm', event.target.value)} className="workbench-input block w-full" />
                      </Field>
                    ) : (
                      <>
                        {cr.draft.density_input_mode !== 'pressure' && (
                          <Field label="气体温度 Tg（K）">
                            <input name="gas_temperature_K" type="number" step="any" min="1" value={cr.draft.gas_temperature_K}
                              onChange={(event) => patch('gas_temperature_K', event.target.value)} className="workbench-input block w-full" />
                          </Field>
                        )}
                        <div className="col-span-2 flex flex-wrap gap-3 text-[11px] text-slate-700">
                          <label className="flex items-center gap-1"><input type="checkbox" checked={cr.draft.include_natural} onChange={(e) => patch('include_natural', e.target.checked)} />自然线宽</label>
                          <label className="flex items-center gap-1"><input type="checkbox" checked={cr.draft.include_van_der_waals} onChange={(e) => patch('include_van_der_waals', e.target.checked)} />范德瓦尔斯</label>
                          <label className="flex items-center gap-1"><input type="checkbox" checked={cr.draft.include_stark} onChange={(e) => patch('include_stark', e.target.checked)} />斯塔克（半经验）</label>
                        </div>
                      </>
                    )}
                  </div>

                  <details className="rounded-md border border-slate-200 bg-slate-50/70 p-2" data-testid="dcms-boundary-panel">
                    <summary className="cursor-pointer text-xs font-medium text-slate-700">DCMS 开放边界与自吸收（研究假设）</summary>
                    <div className="mt-2 space-y-2 text-xs">
                      <button
                        type="button"
                        className="workbench-secondary w-full px-2 py-1 text-[11px]"
                        onClick={() => controller.editCRDraft({
                          mode: 'fixed_ne',
                          te_eV: '2',
                          ne_m3: '5e16',
                          density_input_mode: 'pressure',
                          pressure_Pa: '0.55',
                          gas_temperature_K: '400',
                          pressure_eos: 'heavy_ideal_gas',
                          los_m: '0.05',
                          min_nm: '200',
                          max_nm: '1100',
                          forward_mode: 'source',
                          line_policy: 'thin_gaussian_v1',
                          open_boundary_enabled: true,
                          ion_loss_mode: 'bohm_unmagnetized_ref_v1',
                          effective_loss_length_m: '0.02',
                          sheath_edge_factor: '0.5',
                          metastable_wall_loss_s: '1000',
                          escape_factor_mode: 'voigt_slab_self_consistent_v1',
                          escape_length_m: '',
                          hot_electron_fraction: '0',
                          transfer_mode: 'uniform_slab_isolated_v1',
                        })}
                      >
                        载入典型 DCMS 氩工况（0.55 Pa, 400 K, 2.0 eV）
                      </button>
                      <label className="flex items-center gap-1.5 text-slate-800">
                        <input
                          name="open_boundary_enabled"
                          type="checkbox"
                          checked={cr.draft.open_boundary_enabled}
                          onChange={(event) => patch('open_boundary_enabled', event.target.checked)}
                        />
                        启用核守恒壁损失与辐射陷获
                      </label>
                      <Field label="自吸收辐射传输">
                        <select
                          name="transfer_mode"
                          value={cr.draft.transfer_mode}
                          onChange={(event) => patch('transfer_mode', event.target.value)}
                          className="workbench-input block w-full"
                        >
                          <option value="optically_thin">光学薄（默认）</option>
                          <option value="uniform_slab_isolated_v1">均匀平板隔离线（宽波段）</option>
                          <option value="uniform_slab_grid_v1">均匀平板逐点 Voigt（窄窗）</option>
                        </select>
                      </Field>
                      {cr.draft.density_input_mode !== 'pressure'
                        && cr.draft.line_policy !== 'physical_voigt_v1'
                        && (cr.draft.transfer_mode !== 'optically_thin'
                          || (cr.draft.open_boundary_enabled && (
                            cr.draft.escape_factor_mode === 'voigt_slab_self_consistent_v1'
                            || cr.draft.escape_factor_mode === 'mewe_self_consistent_v1'
                          ))) && (
                          <Field label="气体温度 Tg（K）">
                            <input
                              name="gas_temperature_K"
                              type="number"
                              step="any"
                              min="1"
                              value={cr.draft.gas_temperature_K}
                              onChange={(event) => patch('gas_temperature_K', event.target.value)}
                              className="workbench-input block w-full"
                            />
                          </Field>
                        )}
                      {cr.draft.open_boundary_enabled && (
                        <div className="grid grid-cols-2 gap-2">
                          <Field label="离子壁损失模型">
                            <select
                              name="ion_loss_mode"
                              value={cr.draft.ion_loss_mode}
                              onChange={(event) => patch('ion_loss_mode', event.target.value)}
                              className="workbench-input block w-full"
                            >
                              <option value="bohm_unmagnetized_ref_v1">Bohm 参考</option>
                              <option value="explicit_frequency">显式频率</option>
                              <option value="none">关闭</option>
                            </select>
                          </Field>
                          <Field label="4s 亚稳态壁淬灭（s⁻¹）">
                            <input
                              name="metastable_wall_loss_s"
                              type="number"
                              step="any"
                              min="0"
                              value={cr.draft.metastable_wall_loss_s}
                              onChange={(event) => patch('metastable_wall_loss_s', event.target.value)}
                              className="workbench-input block w-full"
                            />
                          </Field>
                          {cr.draft.ion_loss_mode === 'bohm_unmagnetized_ref_v1' && (
                            <>
                              <Field label="损失长度 Leff（m）">
                                <input
                                  name="effective_loss_length_m"
                                  type="number"
                                  step="any"
                                  min="0"
                                  value={cr.draft.effective_loss_length_m}
                                  onChange={(event) => patch('effective_loss_length_m', event.target.value)}
                                  className="workbench-input block w-full"
                                />
                              </Field>
                              <Field label="鞘边系数 hL">
                                <input
                                  name="sheath_edge_factor"
                                  type="number"
                                  step="any"
                                  min="0"
                                  max="1"
                                  value={cr.draft.sheath_edge_factor}
                                  onChange={(event) => patch('sheath_edge_factor', event.target.value)}
                                  className="workbench-input block w-full"
                                />
                              </Field>
                            </>
                          )}
                          {cr.draft.ion_loss_mode === 'explicit_frequency' && (
                            <Field label="离子壁损失频率（s⁻¹）">
                              <input
                                name="ion_wall_loss_s"
                                type="number"
                                step="any"
                                min="0"
                                value={cr.draft.ion_wall_loss_s}
                                onChange={(event) => patch('ion_wall_loss_s', event.target.value)}
                                className="workbench-input block w-full"
                              />
                            </Field>
                          )}
                          <Field label="辐射陷获逃逸模式">
                            <select
                              name="escape_factor_mode"
                              value={cr.draft.escape_factor_mode}
                              onChange={(event) => patch('escape_factor_mode', event.target.value)}
                              className="workbench-input block w-full"
                            >
                              <option value="none">关闭</option>
                              <option value="voigt_slab_self_consistent_v1">自洽 Voigt 平板</option>
                              <option value="mewe_self_consistent_v1">自洽 Mewe</option>
                            </select>
                          </Field>
                          {(cr.draft.escape_factor_mode === 'voigt_slab_self_consistent_v1'
                            || cr.draft.escape_factor_mode === 'mewe_self_consistent_v1') && (
                            <Field label="逃逸长度 Lesc（m，留空=L/2）">
                              <input
                                name="escape_length_m"
                                type="number"
                                step="any"
                                min="0"
                                value={cr.draft.escape_length_m}
                                onChange={(event) => patch('escape_length_m', event.target.value)}
                                className="workbench-input block w-full"
                              />
                            </Field>
                          )}
                          <Field label="热电子份额 f_hot">
                            <input
                              name="hot_electron_fraction"
                              type="number"
                              step="any"
                              min="0"
                              max="0.99"
                              value={cr.draft.hot_electron_fraction}
                              onChange={(event) => patch('hot_electron_fraction', event.target.value)}
                              className="workbench-input block w-full"
                            />
                          </Field>
                          {Number(cr.draft.hot_electron_fraction) > 0 && (
                            <Field label="热电子温度 Te,hot（eV）">
                              <input
                                name="hot_electron_temperature_eV"
                                type="number"
                                step="any"
                                min="0.01"
                                value={cr.draft.hot_electron_temperature_eV}
                                onChange={(event) => patch('hot_electron_temperature_eV', event.target.value)}
                                className="workbench-input block w-full"
                              />
                            </Field>
                          )}
                        </div>
                      )}
                    </div>
                  </details>

                  <details className="rounded-md border border-slate-200 bg-slate-50/70 p-2">
                    <summary className="cursor-pointer text-xs font-medium text-slate-700">仪器模拟与输出选项</summary>
                    <label className="mt-2 flex items-center gap-1 text-xs">
                      <input name="continuum_diagnostic" type="checkbox" checked={cr.draft.continuum_diagnostic}
                        onChange={(event) => patch('continuum_diagnostic', event.target.checked)} />连续谱诊断
                    </label>
                    <label className="mt-2 flex items-center gap-1 text-xs">
                      <input name="line_depth_diagnostic" type="checkbox" checked={cr.draft.line_depth_diagnostic}
                        onChange={(event) => patch('line_depth_diagnostic', event.target.checked)} />有符号线中心光学厚度
                    </label>
                    <Field label="计算模式">
                      <select name="forward_mode" value={cr.draft.forward_mode} className="workbench-input block w-full"
                        onChange={(event) => patch('forward_mode', event.target.value)}>
                        <option value="source">仅理论源谱</option>
                        <option value="observe">理论源谱及虚拟仪器</option>
                        <option value="legacy">旧版观测与归档复算</option>
                      </select>
                    </Field>
                    {cr.draft.forward_mode !== 'source' && (
                    <div className="mt-2 grid grid-cols-2 gap-2">
                      <Field label="仪器线宽 FWHM（nm）">
                        <input name="fwhm" type="number" step="any" min="0.01" max="10" value={cr.draft.instrument_fwhm_nm}
                          onChange={(event) => patch('instrument_fwhm_nm', event.target.value)} className="workbench-input block w-full" />
                      </Field>
                      <Field label="仪器像素数">
                        <input name="pixels" type="number" step="1" min="2" max="4096" value={cr.draft.pixel_count}
                          onChange={(event) => patch('pixel_count', event.target.value)} className="workbench-input block w-full" />
                      </Field>
                      <Field label="曝光时间（s）">
                        <input name="exposure_s" type="number" step="any" min="0" value={cr.draft.exposure_s}
                          onChange={(event) => patch('exposure_s', event.target.value)} className="workbench-input block w-full" />
                      </Field>
                      <Field label="计数转换系数（counts m² sr / J）">
                        <input name="conversion" type="number" step="any" min="0" value={cr.draft.conversion_counts_m2_sr_per_joule}
                          onChange={(event) => patch('conversion_counts_m2_sr_per_joule', event.target.value)} className="workbench-input block w-full" />
                      </Field>
                    </div>
                    )}
                      <label className="mt-2 flex items-end gap-2 pb-1 text-xs text-slate-700">
                        <input type="checkbox" checked={cr.draft.include_lines}
                          onChange={(event) => patch('include_lines', event.target.checked)} />
                        返回完整谱线表
                      </label>
                  </details>
                </div>

                <div className="space-y-1.5 text-[11px]">
                  {validation.issues.length > 0 ? (
                    <ul className="list-disc space-y-0.5 rounded border border-red-200 bg-red-50 p-2 pl-5 text-red-800" aria-label="参数预检错误">
                      {validation.issues.map((issue) => <li key={`${issue.field}-${issue.message}`}>{issue.message}</li>)}
                    </ul>
                  ) : (
                    <p className="text-emerald-800">
                      参数预检通过，可提交后端受控求解。
                      {validation.grid_points !== null && ` 理论网格约 ${validation.grid_points.toLocaleString()} 点。`}
                    </p>
                  )}
                  {validation.warnings.length > 0 && (
                    <ul className="list-disc space-y-0.5 rounded border border-amber-200 bg-amber-50 p-2 pl-5 text-amber-900" aria-label="参数预检警告">
                      {validation.warnings.map((warning) => <li key={warning}>{warning}</li>)}
                    </ul>
                  )}
                </div>

                <div className="sticky bottom-0 z-10 -mx-1 flex flex-wrap gap-2 border-t border-slate-200 bg-white/95 px-1 pb-1 pt-2">
                  <button type="submit" disabled={pending || !validation.valid} className="workbench-primary flex-1">
                    {pending ? '计算中…' : '计算理论光谱'}
                  </button>
                  {pending && (
                    <button
                      type="button"
                      className="workbench-secondary"
                      aria-label="停止浏览器等待（不宣称服务器已取消）"
                      onClick={() => controller.cancelCRResearch()}
                    >
                      停止等待
                    </button>
                  )}
                </div>
              </form>

              {result && (
                <div className="space-y-2 border-t border-slate-200 pt-3 text-xs">
                  {stale && (
                    <p className="rounded border border-amber-200 bg-amber-50 p-2 text-[11px] leading-5 text-amber-900" role="status">
                      参数已修改：当前结果已标记为“已过期”，但仍保留显示以便对照；重新计算后更新。结果条件见右侧“结果对应条件”。
                    </p>
                  )}
                  <div className="flex flex-wrap items-center gap-2">
                    <button type="button" className="workbench-secondary text-xs" onClick={() => void saveRun()} disabled={saving}>
                      {saving ? '正在归档到本地运行目录…' : '保存到结果'}
                    </button>
                    <button type="button" className="workbench-secondary text-xs" onClick={onOpenAnalysis}>在光谱分析中查看</button>
                  </div>
                  {cr.save_status.status === 'saved' && cr.save_status.run_id && (
                    <p className="rounded border border-emerald-200 bg-emerald-50 p-2 text-[11px] leading-5 text-emerald-800" role="status">
                      已完整归档到受控本地运行目录：{cr.save_status.run_id}（含输入、光谱、布居、模型跃迁表、诊断与质量证据）。
                    </p>
                  )}
                  {cr.save_status.status === 'failed' && <ErrorAlert message={cr.save_status.error ?? '完整结果归档失败。'} />}
                </div>
              )}
            </div>
          )}
        </aside>

        <div className="min-w-0 space-y-3">
          <ErrorAlert message={cr.error} />

          {pending && cr.pending_request && (
            <div className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-[#b9d6d8] bg-[#eef7f7] px-3 py-2 text-xs text-[#184b54]" role="status">
              <span>
                正在计算新条件（{cr.pending_request.model_id} · Te={cr.pending_request.te_eV} eV · {CR_MODE_LABELS[cr.pending_request.mode ?? 'fixed_ne']}）。
                {result ? ' 下方仍显示上次成功结果，计算失败或停止等待不会清空它。' : ' 完成后将显示结果。'}
              </span>
              <button type="button" className="workbench-secondary px-2 py-0.5 text-[11px]" onClick={() => controller.cancelCRResearch()}>
                停止浏览器等待
              </button>
            </div>
          )}

          {result ? (
            <>
              <section className="workbench-card space-y-2.5 p-3" aria-label="CR 理论光谱">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <h2 className="text-sm font-semibold text-slate-900">氩 CR 理论光谱</h2>
                    {stale && <InfoBadge tone="warn">结果条件与当前草稿不同（保留显示）</InfoBadge>}
                    {cr.last_outcome.kind === 'failed' && result && <InfoBadge tone="neutral">上次请求失败，以下为最近成功结果</InfoBadge>}
                  </div>
                  <div className="flex flex-wrap items-center gap-1" role="tablist" aria-label="光谱视图">
                    {chartModes.map((mode) => (
                      <button key={mode} type="button" role="tab" aria-selected={activeChart === mode} className="workbench-task text-xs" onClick={() => setChartMode(mode)}>
                        {CHART_TAB_LABELS[mode]}
                      </button>
                    ))}
                  </div>
                </div>
                <CRResultStatusStrip result={result} model={resultModel} />
                <CRResultContext result={result} model={resultModel} resultModelMissing={resultModelMissing} />
                <div className="flex flex-wrap gap-2 text-xs">
                  <button type="button" className="workbench-secondary" onClick={() => setComparison(result)}>保留当前源谱用于叠加</button>
                  {comparison && <button type="button" className="workbench-secondary" onClick={() => setComparison(null)}>清除叠加</button>}
                  {comparison && comparison !== result && !canOverlay && <span>叠加需要相同的真空波长网格。</span>}
                </div>
                {activeChart === 'source' ? (
                  <SpectrumChart
                    x={result.theory_wavelength_nm}
                    series={[
                      { name: slab ? '出射光谱（真空）' : '理论源谱（真空）', data: result.theory_radiance_W_m2_sr_nm, color: '#184b54' },
                      ...(canOverlay && comparison ? [{ name: `已保留 · ${comparison.model_id}`,
                        data: comparison.theory_radiance_W_m2_sr_nm, color: '#a14511', dash: '5 3' }] : []),
                    ]}
                    xLabel="真空波长 / nm"
                    yLabel="光谱辐射亮度 / W·m⁻²·sr⁻¹·nm⁻¹"
                    physicalXAxis
                    height={390}
                    peaks={peaks}
                    ariaLabel="理论源谱"
                  />
                ) : activeChart === 'emissivity' ? (
                  <SpectrumChart x={result.theory_wavelength_nm} physicalXAxis height={390}
                    series={[{ name: '本征体发射系数', data: result.forward?.emissivity_W_m3_sr_nm ?? [], color: '#0f766e' }]}
                    xLabel="真空波长 / nm" yLabel="体发射系数 / W·m⁻³·sr⁻¹·nm⁻¹" ariaLabel="体发射系数谱" />
                ) : activeChart === 'continuum' && continuum ? (
                  <SpectrumChart x={result.theory_wavelength_nm} physicalXAxis height={390}
                    series={[
                      { name: '自由–自由', data: continuum.free_free_W_m2_sr_nm, color: '#184b54' },
                      { name: '自由–束缚近似', data: continuum.approximate_free_bound_W_m2_sr_nm, color: '#a14511', dash: '5 3' },
                    ]}
                    xLabel="真空波长 / nm" yLabel="辐亮度 / W·m⁻²·sr⁻¹·nm⁻¹" ariaLabel="连续谱诊断" />
                ) : activeChart === 'relative' ? (
                  <SpectrumChart x={result.theory_wavelength_nm} physicalXAxis height={390}
                    series={[{ name: '总谱相对强度', data: result.forward?.relative_to_total_peak ?? [], color: '#184b54' }]}
                    yLabel="辐亮度 / 本窗口总谱峰值" ariaLabel="相对强度源谱" />
                ) : activeChart === 'species' ? (
                  <div className="space-y-2">
                    <div className="flex flex-wrap gap-1 text-[11px]" role="group" aria-label="价态显示筛选">
                      {(['all', 'mixed', 'ArI', 'ArII', 'ArIII'] as const)
                        .filter((opt) => opt === 'all' || opt === 'mixed' || opt in (result.forward?.species_radiance_W_m2_sr_nm ?? {}))
                        .map((opt) => (
                          <button
                            key={opt}
                            type="button"
                            aria-pressed={effectiveSpeciesView === opt}
                            className="workbench-task px-2 py-0.5 text-[11px]"
                            onClick={() => setSpeciesView(opt)}
                          >
                            {opt === 'all' ? '全分谱' : opt === 'mixed' ? '混合总谱' : opt}
                          </button>
                        ))}
                    </div>
                    <SpectrumChart x={result.theory_wavelength_nm} physicalXAxis height={390}
                      series={[
                        ...(effectiveSpeciesView === 'mixed'
                          ? [{ name: '混合总谱', data: result.theory_radiance_W_m2_sr_nm, color: '#184b54' }]
                          : Object.entries(result.forward?.species_radiance_W_m2_sr_nm ?? {})
                              .filter(([name]) => effectiveSpeciesView === 'all' || effectiveSpeciesView === name)
                              .map(([name, data], index) => ({
                                name, data, color: ['#184b54', '#a14511', '#5639a8'][index % 3],
                              }))),
                      ]}
                      yLabel="光谱辐射亮度 / W·m⁻²·sr⁻¹·nm⁻¹" ariaLabel="价态分谱" />
                  </div>
                ) : activeChart === 'sticks' ? (
                  <SpectrumChart x={[result.theory_wavelength_nm[0], ...sticks.map((line) => line.x), result.theory_wavelength_nm.at(-1)!]}
                    series={[{ name: '积分线辐亮度', data: [0, ...sticks.map((line) => line.y), 0], color: '#184b54' }]}
                    sticks physicalXAxis height={390} yLabel="线辐亮度 / W·m⁻²·sr⁻¹" ariaLabel="棒谱" />
                ) : (
                  <SpectrumChart
                    x={result.instrument_pixel_nm}
                    series={[
                      { name: '虚拟仪器总期望计数（未标定）', data: result.instrument_expected_counts, color: '#c2410c' },
                      ...Object.entries(result.forward?.species_instrument_expected_counts ?? {}).map(([name, data], index) => ({
                        name: `${name} 期望计数`,
                        data,
                        color: ['#184b54', '#7c2d12', '#5639a8'][index % 3],
                        dash: '4 2',
                      })),
                    ]}
                    xLabel="真空像素中心 / nm"
                    yLabel="期望计数（未标定）"
                    physicalXAxis
                    height={390}
                    peaks={peaks}
                    ariaLabel="仪器期望计数"
                  />
                )}
              </section>

              <section className="workbench-card space-y-2.5 p-3" aria-label="CR 结果与导出">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h2 className="text-sm font-semibold text-slate-900">结果数据与质量记录</h2>
                  <div className="flex flex-wrap gap-1.5">
                    <button type="button" className="workbench-secondary px-2 py-1 text-[11px]" onClick={() => downloadCRJson(result)}>下载结果 JSON</button>
                    <button type="button" className="workbench-secondary px-2 py-1 text-[11px]" onClick={() => downloadCRPopulationsCsv(result)}>下载布居 CSV</button>
                    <button type="button" className="workbench-secondary px-2 py-1 text-[11px]" onClick={() => downloadCRLinesCsv(result)}>下载谱线 CSV</button>
                    <button type="button" className="workbench-secondary px-2 py-1 text-[11px]" onClick={() => downloadCRSourceCsv(result)}>下载源谱 CSV</button>
                    {lineDepth && <button type="button" className="workbench-secondary px-2 py-1 text-[11px]" onClick={() => downloadCROpticalDepthCsv(result)}>下载光学厚度 CSV</button>}
                    {!!result.instrument_pixel_nm.length && <button type="button" className="workbench-secondary px-2 py-1 text-[11px]" onClick={() => downloadCRInstrumentCsv(result)}>下载仪器谱 CSV</button>}
                  </div>
                </div>

                <nav className="flex flex-wrap gap-1.5 border-b border-slate-200 pb-2" aria-label="CR 结果视图">
                  {([
                    ['lines', '模型跃迁表'],
                    ['populations', '能级布居'],
                    ['fractions', '粒子分数与关键线'],
                    ['quality', '质量、来源与适用域'],
                    ['diagnostics', '求解与仪器诊断'],
                  ] as Array<[ResultTab, string]>).map(([id, label]) => (
                    <button key={id} type="button" aria-pressed={resultTab === id} className="workbench-task text-xs" onClick={() => setResultTab(id)}>
                      {label}
                    </button>
                  ))}
                </nav>

                {resultTab === 'lines' && <CRLineTable result={result} title="CR 模型跃迁表（后端返回）" />}
                {resultTab === 'populations' && <CRPopulationTable result={result} />}
                {resultTab === 'fractions' && <CRResultSummary result={result} />}
                {resultTab === 'quality' && <CRResultQuality result={result} model={resultModel} />}
                {resultTab === 'diagnostics' && <>
                  <CRResultDiagnostics result={result} />
                  {lineDepth && <p className="text-xs">线中心光学厚度超过 {lineDepth.advisory_threshold} 的谱线 {lineDepth.above_advisory_count} 条，负吸收 {lineDepth.negative_depth_count} 条。结果按光学薄模型计算。</p>}
                </>}
              </section>
            </>
          ) : (
            <section className="workbench-card flex min-h-[520px] flex-col justify-center gap-4 p-6" aria-label="CR 理论光谱">
              {pending ? (
                <div className="space-y-2" role="status">
                  <h2 className="text-sm font-semibold text-slate-900">正在求解 Ar I / Ar II 耦合 CR 理论光谱…</h2>
                  <p className="text-xs text-slate-600">后端按受控模型资产与当前工况执行稳态求解、谱线辐射与虚拟仪器投影。</p>
                </div>
              ) : (
                <div className="mx-auto max-w-2xl space-y-4">
                  <div className="space-y-1.5 text-center">
                    <h2 className="text-base font-semibold text-slate-900">尚未生成理论光谱</h2>
                    <p className="text-xs leading-5 text-slate-600">
                      从左侧确认模型与工况后点击“计算理论光谱”。当前模型{selectedModel ? `（${selectedModel.version_label}，${selectedModel.level_count ?? '—'} 态）` : ''}将使用受控资产求解；结果可完整归档到受控本地运行目录，并用于共享分析、同工况对照与参数扫描。
                    </p>
                  </div>
                  <ol className="grid gap-2 text-[11px] leading-5 text-slate-600 sm:grid-cols-3">
                    <li className="rounded-md border border-slate-200 bg-slate-50 p-2.5"><span className="font-semibold text-slate-800">1. 确认条件</span><br />模型、模式、温度/密度、波段与观测参数；预检会显示实际网格点数和约束原因。</li>
                    <li className="rounded-md border border-slate-200 bg-slate-50 p-2.5"><span className="font-semibold text-slate-800">2. 求解查看</span><br />结果保留模型/条件身份、数值验收、物理适用域、截断差异和完整警告。</li>
                    <li className="rounded-md border border-slate-200 bg-slate-50 p-2.5"><span className="font-semibold text-slate-800">3. 保存流转</span><br />保存到受控本地归档，可刷新后直接恢复，或送入共享光谱分析、模型对照与扫描。</li>
                  </ol>
                  {validation.warnings.length > 0 && (
                    <p className="rounded border border-amber-200 bg-amber-50 p-2 text-[11px] text-amber-900">{validation.warnings.join(' ')}</p>
                  )}
                </div>
              )}
            </section>
          )}
        </div>
      </div>
    </div>
  )
}
