import { useState } from 'react'
import { LineFitRequestBounds, N2TrotRecoveryRequestBounds } from '../../api/generated/api.generated.ts'
import { useWorkbench } from '../../hooks/useWorkbench.ts'
import { Field, NumberInput, SelectInput } from '../../components/forms/Field.tsx'
import { ErrorAlert, InfoBadge, MetricCard } from '../../components/shared/StatusBanner.tsx'
import { SpectrumChart, type SpectrumPeakMarker } from '../../components/spectrum/SpectrumChart.tsx'
import { CRLineTable } from '../../components/cr/CRLineTable.tsx'
import { CRResultStatusStrip } from '../../components/cr/CRStatus.tsx'
import { downloadCRInstrumentCsv, downloadCRJson, downloadCRLinesCsv, downloadCRSourceCsv } from '../../utils/crExport.ts'
import { modelById } from '../../utils/crResearch.ts'
import { formatFixed, formatSci } from '../../utils/format.ts'
import { DiagnosticsForm } from './DiagnosticsForm.tsx'
import { DiagnosticsResults } from './DiagnosticsResults.tsx'
import { useDiagnosticsStudy } from './useDiagnosticsStudy.ts'

type AnalysisTab = 'cr-spectrum' | 'atomic-diagnostics' | 'line-fit' | 'molecular-trot'

export function AnalysisWorkspace() {
  const { state, controller } = useWorkbench()
  const { scientificModel, observation, analysis, crResearch } = state
  const [tab, setTab] = useState<AnalysisTab>(() => (crResearch.result ? 'cr-spectrum' : 'atomic-diagnostics'))
  const [crChartMode, setCrChartMode] = useState<'source' | 'instrument'>('source')
  const study = useDiagnosticsStudy('analysis')
  const sharedIdentification = analysis.lineIdSpectrum &&
    (analysis.lineIdSpectrum === scientificModel.sourceResult ||
      analysis.lineIdSpectrum === observation.result) ? analysis.lineIdResult : null

  const identifySharedSpectrum = async (source: 'source' | 'observation') => {
    if (source === 'source' && scientificModel.sourceResult) {
      const sr = scientificModel.sourceResult
      const vals = sr.spectrum.emergent_W_m2_sr_nm
      await controller.identifyLines({
        wavelength_nm: sr.spectrum.wavelength_nm,
        intensity: vals,
        wavelength_medium: sr.wavelength_medium ?? 'vacuum',
        relative_prominence_fraction: 0.05,
        match_tolerance_policy: 'fixed',
        match_tolerance_nm: 0.08,
      }, sr)
    } else if (source === 'observation' && observation.result) {
      const obs = observation.result
      const vals = obs.sampled_observation ?? obs.expected_observation
      await controller.identifyLines({
        wavelength_nm: obs.observation_axis_nm,
        intensity: vals,
        wavelength_medium: obs.wavelength_medium ?? 'vacuum',
        relative_prominence_fraction: 0.05,
        match_tolerance_policy: 'fixed',
        match_tolerance_nm: 0.15,
      }, obs)
    }
  }

  const { lineFit, molecularStudy } = analysis
  const { draft: lineDraft, result: lineFitResult } = lineFit
  const { draft: molecularDraft, result: molecularStudyResult } = molecularStudy

  const tabs: Array<{ id: AnalysisTab; label: string }> = [
    { id: 'cr-spectrum', label: 'CR 理论光谱与峰值查询' },
    { id: 'atomic-diagnostics', label: '谱线识别与原子反演' },
    { id: 'line-fit', label: '单线轮廓拟合' },
    { id: 'molecular-trot', label: 'N₂ 分子转动温度诊断' },
  ]
  const crResult = crResearch.result
  const crModel = crResult ? modelById(crResearch.catalog, crResult.model_id) : null
  const crPeaks: SpectrumPeakMarker[] = crResult
    ? [...(crResult.main_lines ?? [])]
      .sort((left, right) => right.radiance_W_m2_sr - left.radiance_W_m2_sr)
      .slice(0, 8)
      .map((line) => ({ x: line.wavelength_nm, label: line.transition_id }))
    : []

  return (
    <div className="space-y-5">
      <nav aria-label="光谱分析任务" className="flex flex-wrap gap-2">
        {tabs.map((item) => (
          <button
            key={item.id}
            type="button"
            aria-pressed={tab === item.id}
            onClick={() => setTab(item.id)}
            className="workbench-task"
          >
            {item.label}
          </button>
        ))}
      </nav>

      <ErrorAlert message={analysis.error} />

      {tab === 'cr-spectrum' && (
        <div className="space-y-4">
          {crResult ? (
            <>
              <div className="workbench-card space-y-3 p-3.5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <h2 className="text-sm font-semibold text-slate-900">共享 CR 理论光谱分析</h2>
                    <p className="mt-0.5 text-xs text-slate-600">
                      直接复用当前会话中由“氩 CR 模拟”产生的真实研究结果（不重算科学量）；支持定量坐标、悬停读数、缩放/对数轴、峰值标记与谱线筛选。
                    </p>
                  </div>
                  <div className="flex flex-wrap gap-1" role="tablist" aria-label="CR 分析光谱视图">
                    {([
                      ['source', '理论源谱'],
                      ['instrument', '虚拟仪器谱'],
                    ] as Array<['source' | 'instrument', string]>).map(([mode, label]) => (
                      <button
                        key={mode}
                        type="button"
                        role="tab"
                        aria-selected={crChartMode === mode}
                        className="workbench-task text-xs"
                        onClick={() => setCrChartMode(mode)}
                      >
                        {label}
                      </button>
                    ))}
                  </div>
                </div>
                <CRResultStatusStrip result={crResult} model={crModel} />
                <div className="flex flex-wrap gap-1.5">
                  <button type="button" className="workbench-secondary text-xs" onClick={() => downloadCRJson(crResult)}>下载结果 JSON</button>
                  <button type="button" className="workbench-secondary text-xs" onClick={() => downloadCRSourceCsv(crResult)}>下载源谱 CSV</button>
                  <button type="button" className="workbench-secondary text-xs" onClick={() => downloadCRInstrumentCsv(crResult)}>下载仪器谱 CSV</button>
                  <button type="button" className="workbench-secondary text-xs" onClick={() => downloadCRLinesCsv(crResult)}>下载谱线 CSV</button>
                </div>
                {crChartMode === 'source' ? (
                  <SpectrumChart
                    x={crResult.theory_wavelength_nm}
                    series={[{ name: '理论源谱（真空）', data: crResult.theory_radiance_W_m2_sr_nm, color: '#184b54' }]}
                    xLabel="真空波长 / nm"
                    yLabel="光谱辐射亮度 / W·m⁻²·sr⁻¹·nm⁻¹"
                    physicalXAxis
                    height={380}
                    peaks={crPeaks}
                    ariaLabel="CR 理论源谱分析"
                  />
                ) : (
                  <SpectrumChart
                    x={crResult.instrument_pixel_nm}
                    series={[{ name: '虚拟仪器期望计数（未标定）', data: crResult.instrument_expected_counts, color: '#c2410c' }]}
                    xLabel="真空像素中心 / nm"
                    yLabel="期望计数（未标定）"
                    physicalXAxis
                    height={380}
                    peaks={crPeaks}
                    ariaLabel="CR 仪器谱分析"
                  />
                )}
              </div>

              <div className="workbench-card space-y-3 p-3.5">
                <h2 className="text-sm font-semibold text-slate-900">峰值与谱线识别查询</h2>
                {(crResult.main_lines ?? []).length > 0 && (
                  <div className="flex flex-wrap gap-2 text-[11px]">
                    {(crResult.main_lines ?? []).slice(0, 5).map((line) => (
                      <span key={line.transition_id} className="rounded border border-slate-200 bg-slate-50 px-2 py-1 font-mono">
                        {line.transition_id} · {line.wavelength_nm.toFixed(3)} nm · {line.radiance_W_m2_sr.toExponential(3)}
                      </span>
                    ))}
                  </div>
                )}
                <CRLineTable result={crResult} title="CR 模型谱线识别与筛选" />
              </div>
            </>
          ) : (
            <div className="workbench-card space-y-2 p-6 text-xs text-slate-600">
              <h2 className="text-sm font-semibold text-slate-900">尚未载入 CR 理论光谱</h2>
              <p className="leading-5">
                请先在默认工作区“氩 CR 模拟”运行模型，或在“参数扫描与模型对照”中加载某个模型结果；共享结果会自动进入本分析页。
              </p>
            </div>
          )}
        </div>
      )}

      {tab === 'atomic-diagnostics' && (
        <div className="space-y-5">
          <div className="workbench-card flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-sm font-semibold text-slate-900">谱线识别、参数反演与可辨识性分析</h2>
              <p className="mt-0.5 text-xs text-slate-600">
                统一 WLS/MAP/Poisson 反演、局部 Fisher 信息矩阵 / SVD 与 6 类不确定度分解（仅合成 E3）。
              </p>
            </div>
            {study.status && (
              <InfoBadge tone={study.status.available ? 'ok' : 'warn'}>
                {study.status.available
                  ? `NIST 真空线表就绪：${study.status.registered_source_rows} 行 / ${study.status.computable_transitions} 条跃迁`
                  : '本地 NIST 真空源表缺失'}
              </InfoBadge>
            )}
          </div>
          <ErrorAlert message={study.statusError} />

          {(scientificModel.sourceResult || observation.result) && (
            <div className="workbench-card space-y-3 text-xs">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h3 className="font-semibold text-slate-900">共享工作台光谱快速谱线识别</h3>
                  <p className="text-slate-600">
                    直接复用当前会话中的物理源谱或虚拟仪器观测谱调用 /api/diagnostics/identify-lines。
                  </p>
                </div>
                <div className="flex flex-wrap gap-2">
                  {scientificModel.sourceResult && (
                    <button
                      type="button"
                      disabled={analysis.pending}
                      onClick={() => void identifySharedSpectrum('source')}
                      className="workbench-secondary text-xs"
                    >
                      识别当前物理源谱 ({scientificModel.sourceResult.wavelength_medium ?? 'vacuum'})
                    </button>
                  )}
                  {observation.result && (
                    <button
                      type="button"
                      disabled={analysis.pending}
                      onClick={() => void identifySharedSpectrum('observation')}
                      className="workbench-secondary text-xs"
                    >
                      识别当前虚拟观测谱 ({observation.result.wavelength_medium ?? 'vacuum'})
                    </button>
                  )}
                </div>
              </div>
              {sharedIdentification && (
                <div className="rounded border border-slate-200 bg-slate-50 p-2.5">
                  <div className="font-medium text-slate-800">
                    检测到 {sharedIdentification.peak_count} 个特征峰（介质：{sharedIdentification.wavelength_medium}）
                  </div>
                  {sharedIdentification.peaks.length > 0 && (
                    <ul className="mt-1.5 grid gap-1 font-mono text-[11px] sm:grid-cols-2 lg:grid-cols-3">
                      {sharedIdentification.peaks.slice(0, 12).map((p) => (
                        <li key={p.peak_index}>
                          {p.wavelength_nm.toFixed(3)} nm · {p.assignment_status}
                          {p.candidates[0] ? ` → ${p.candidates[0].species} ${p.candidates[0].catalog_wavelength_nm.toFixed(3)} nm` : ''}
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              )}
            </div>
          )}

          <DiagnosticsForm {...study.form} />
          {study.result && <DiagnosticsResults result={study.result} lineIdResult={study.lineIdResult} />}
        </div>
      )}

      {tab === 'line-fit' && (
        <div className="space-y-5">
          <div className="workbench-card space-y-4">
            <div>
              <h2 className="text-sm font-semibold text-slate-900">合成单谱线有界最小二乘拟合</h2>
              <p className="mt-0.5 text-xs text-slate-600">
                调用统一诊断接口 /api/diagnostics/fit-line 评估孤立谱线中心波长与高斯展宽参数的反演收敛性。
              </p>
            </div>
            <div className="grid gap-3 sm:grid-cols-3">
              <Field label="真值中心波长 (nm)">
                <NumberInput value={lineDraft.line_center_nm ?? null} min={LineFitRequestBounds.line_center_nm.exclusiveMinimum} max={LineFitRequestBounds.line_center_nm.exclusiveMaximum} step={0.01} onChange={(line_center_nm) => controller.editLineFit({ line_center_nm })} />
              </Field>
              <Field label="真值高斯展宽 σ (pm)">
                <NumberInput value={lineDraft.line_sigma_pm ?? null} min={LineFitRequestBounds.line_sigma_pm.exclusiveMinimum} step={1} onChange={(line_sigma_pm) => controller.editLineFit({ line_sigma_pm })} />
              </Field>
              <Field label="相对噪声标准差">
                <NumberInput value={lineDraft.noise_scale ?? null} min={LineFitRequestBounds.noise_scale.minimum} max={LineFitRequestBounds.noise_scale.maximum} step={0.005} onChange={(noise_scale) => controller.editLineFit({ noise_scale })} />
              </Field>
            </div>
            <button
              type="button"
              disabled={lineFit.status === 'pending'}
              onClick={() => void controller.fitSingleLine()}
              className="rounded-md bg-[#184b54] px-4 py-1.5 text-sm font-medium text-white hover:bg-[#133b42] disabled:opacity-50"
            >
              {lineFit.status === 'pending' ? '拟合中…' : '执行单线拟合'}
            </button>
          </div>

          <ErrorAlert message={lineFit.error} />
          {lineFit.status === 'stale' && <p role="status">单线拟合结果已过期，请重新计算。</p>}
          {lineFitResult && (
            <div className="workbench-card space-y-4">
              <div className="grid gap-3 sm:grid-cols-4">
                <MetricCard label="求解状态" value={lineFitResult.status} sub={`评估次数 ${lineFitResult.evaluations}`} />
                <MetricCard label="中心波长拟合 (nm)" value={formatFixed(lineFitResult.fitted_center_nm, 5)} sub={`真值 ${formatFixed(lineFitResult.true_center_nm, 5)}`} />
                <MetricCard label="高斯展宽拟合 (pm)" value={formatFixed(lineFitResult.fitted_sigma_pm, 3)} sub={`真值 ${formatFixed(lineFitResult.true_sigma_pm, 3)}`} />
                <MetricCard label="目标函数值" value={formatSci(lineFitResult.objective)} />
              </div>
              <SpectrumChart
                x={lineFitResult.wavelength_nm}
                series={[
                  { name: '观测曲线', data: lineFitResult.observed, color: '#64748b' },
                  { name: '拟合轮廓', data: lineFitResult.fitted, color: '#184b54' },
                ]}
                physicalXAxis
              />
            </div>
          )}
        </div>
      )}

      {tab === 'molecular-trot' && (
        <div className="space-y-5">
          <div className="workbench-card space-y-4">
            <div>
              <h2 className="text-sm font-semibold text-slate-900">N₂ 第二正带系（SPS）跨模型转动温度诊断</h2>
              <p className="mt-0.5 text-xs text-slate-600">
                以精确 3×3 ³Π 三重态参考谱为合成真值、Hund case (b) 为拟合模型，量化高/低分辨下的 T_rot 系统偏差（/api/diagnostics/molecular-study）。
              </p>
            </div>
            <div className="grid gap-3 sm:grid-cols-3 lg:grid-cols-6">
              <Field label="真值转动温度 T_rot (K)">
                <NumberInput value={molecularDraft.rotational_temperature_K ?? null} min={N2TrotRecoveryRequestBounds.rotational_temperature_K.minimum} max={N2TrotRecoveryRequestBounds.rotational_temperature_K.maximum} step={25} onChange={(rotational_temperature_K) => controller.editMolecularStudy({ rotational_temperature_K })} />
              </Field>
              <Field label="v'=0 上态柱密度 (m⁻²)">
                <NumberInput value={molecularDraft.upper_v0_column_density_m2 ?? null} min={N2TrotRecoveryRequestBounds.upper_v0_column_density_m2.minimum} max={N2TrotRecoveryRequestBounds.upper_v0_column_density_m2.maximum} onChange={(upper_v0_column_density_m2) => controller.editMolecularStudy({ upper_v0_column_density_m2 })} />
              </Field>
              <Field label="等效分辨率 FWHM (nm)" hint="< 0.25 nm 将触发精细结构偏差告警">
                <NumberInput value={molecularDraft.effective_resolution_fwhm_nm ?? null} min={N2TrotRecoveryRequestBounds.effective_resolution_fwhm_nm.minimum} max={N2TrotRecoveryRequestBounds.effective_resolution_fwhm_nm.maximum} step={0.02} onChange={(effective_resolution_fwhm_nm) => controller.editMolecularStudy({ effective_resolution_fwhm_nm })} />
              </Field>
              <Field label="波长介质">
                <SelectInput
                  value={molecularDraft.wavelength_medium ?? 'air'}
                  options={[
                    { value: 'air', label: '空气波长 (air)' },
                    { value: 'vacuum', label: '真空波长 (vacuum)' },
                  ]}
                  onChange={(wavelength_medium) => controller.editMolecularStudy({ wavelength_medium })}
                />
              </Field>
              <Field label="相对噪声水平">
                <NumberInput value={molecularDraft.noise_relative_std ?? null} min={N2TrotRecoveryRequestBounds.noise_relative_std.minimum} max={N2TrotRecoveryRequestBounds.noise_relative_std.maximum} step={0.005} onChange={(noise_relative_std) => controller.editMolecularStudy({ noise_relative_std })} />
              </Field>
              <div className="flex items-end pb-1">
                <label className="flex items-center gap-2 text-xs text-slate-700">
                  <input
                    type="checkbox"
                    checked={molecularDraft.compare_triplet_reference ?? false}
                    onChange={(e) => controller.editMolecularStudy({ compare_triplet_reference: e.target.checked })}
                  />
                  使用 3×3 ³Π 三重态真值
                </label>
              </div>
            </div>
            <button
              type="button"
              disabled={molecularStudy.status === 'pending'}
              onClick={() => void controller.runMolecularStudy()}
              className="rounded-md bg-[#184b54] px-4 py-1.5 text-sm font-medium text-white hover:bg-[#133b42] disabled:opacity-50"
            >
              {molecularStudy.status === 'pending' ? '分子诊断计算中…' : '运行 N₂ T_rot 诊断'}
            </button>
          </div>

          <ErrorAlert message={molecularStudy.error} />
          {molecularStudy.status === 'stale' && <p role="status">分子诊断结果已过期，请重新计算。</p>}
          {molecularStudyResult && (
            <div className="workbench-card space-y-4">
              <div className="rounded-md border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-900">
                {molecularStudyResult.trot_diagnostic.applicability_warning}
              </div>
              <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                <MetricCard
                  label="真值 / 估计 T_rot (K)"
                  value={`${formatFixed(molecularStudyResult.trot_diagnostic.true_t_rot_K, 1)} / ${formatFixed(molecularStudyResult.trot_diagnostic.estimated_t_rot_K, 1)}`}
                  sub={molecularStudyResult.trot_diagnostic.status}
                />
                <MetricCard
                  label="绝对偏差 / 相对偏差"
                  value={`${formatFixed(molecularStudyResult.trot_diagnostic.bias_K, 1)} K`}
                  sub={
                    molecularStudyResult.trot_diagnostic.relative_bias !== null
                      ? `${(molecularStudyResult.trot_diagnostic.relative_bias * 100).toFixed(2)}%`
                      : '—'
                  }
                />
                <MetricCard
                  label="Hund (b) vs ³Π 相对 L2 差"
                  value={formatSci(molecularStudyResult.triplet_relative_l2_diff)}
                  sub={`配分函数 Q_rot = ${formatFixed(molecularStudyResult.rotational_partition_function, 1)}`}
                />
                <MetricCard
                  label="截断尾部占比"
                  value={formatSci(molecularStudyResult.tail_population_fraction)}
                  sub={`约化统计量 ${formatSci(molecularStudyResult.trot_diagnostic.reduced_statistic)}`}
                />
              </div>
              <SpectrumChart
                x={molecularStudyResult.wavelength_nm}
                series={[
                  {
                    name: 'Hund case (b) 自旋求和',
                    data: molecularStudyResult.case_b_radiance_W_m2_sr_m,
                    color: '#184b54',
                  },
                  ...(molecularStudyResult.triplet_radiance_W_m2_sr_m
                    ? [{
                        name: '精确 3×3 ³Π 三重态参考谱',
                        data: molecularStudyResult.triplet_radiance_W_m2_sr_m,
                        color: '#c2410c',
                        dash: '4 3',
                      }]
                    : []),
                ]}
                xLabel={`波长 / nm（${molecularStudyResult.wavelength_medium}）`}
                physicalXAxis
              />
            </div>
          )}
        </div>
      )}
    </div>
  )
}
