import { useEffect, useState } from 'react'
import { useWorkbench } from '../../hooks/useWorkbench.ts'
import { Field, NumberInput, SelectInput } from '../../components/forms/Field.tsx'
import { ErrorAlert, InfoBadge, MetricCard } from '../../components/shared/StatusBanner.tsx'
import { SpectrumChart } from '../../components/spectrum/SpectrumChart.tsx'
import { formatFixed, formatSci } from '../../utils/format.ts'
import { DiagnosticsForm } from './DiagnosticsForm.tsx'
import { DiagnosticsResults } from './DiagnosticsResults.tsx'
import { useDiagnosticsStudy } from './useDiagnosticsStudy.ts'

type AnalysisTab = 'atomic-diagnostics' | 'line-fit' | 'molecular-trot'

export function AnalysisWorkspace() {
  const [tab, setTab] = useState<AnalysisTab>('atomic-diagnostics')
  const { state, controller } = useWorkbench()
  const { scientificModel, observation, analysis } = state
  const study = useDiagnosticsStudy('analysis')

  const identifySharedSpectrum = async (source: 'source' | 'observation') => {
    if (source === 'source' && scientificModel.sourceResult) {
      const sr = scientificModel.sourceResult
      const vals = sr.spectrum.emergent_W_m2_sr_nm
      const peakMax = Math.max(...vals, 0)
      await controller.identifyLines({
        wavelength_nm: sr.spectrum.wavelength_nm,
        intensity: vals,
        wavelength_medium: sr.wavelength_medium ?? 'vacuum',
        min_prominence: peakMax > 0 ? peakMax * 0.05 : 1e-6,
        match_tolerance_policy: 'fixed',
        match_tolerance_nm: 0.08,
      })
    } else if (source === 'observation' && observation.result) {
      const obs = observation.result
      const vals = obs.sampled_observation ?? obs.expected_observation
      const peakMax = Math.max(...vals, 0)
      await controller.identifyLines({
        wavelength_nm: obs.observation_axis_nm,
        intensity: vals,
        wavelength_medium: obs.wavelength_medium ?? 'vacuum',
        min_prominence: peakMax > 0 ? peakMax * 0.05 : 1e-6,
        match_tolerance_policy: 'fixed',
        match_tolerance_nm: 0.15,
      })
    }
  }

  // Single-line fit parameters
  const [lineCenterNm, setLineCenterNm] = useState(751.465)
  const [lineSigmaPm, setLineSigmaPm] = useState(25.0)
  const [noiseStd, setNoiseStd] = useState(0.02)

  // N2 SPS cross-model T_rot recovery parameters
  const [n2TrotK, setN2TrotK] = useState(650.0)
  const [n2ColM2, setN2ColM2] = useState(2.0e14)
  const [n2FwhmNm, setN2FwhmNm] = useState(0.25)
  const [n2Medium, setN2Medium] = useState<'air' | 'vacuum'>('air')
  const [n2CompareTriplet, setN2CompareTriplet] = useState(true)
  const [n2NoiseStd, setN2NoiseStd] = useState(0.015)

  useEffect(() => {
    void controller.refreshDiagnosticsStatus()
  }, [controller])

  const tabs: Array<{ id: AnalysisTab; label: string }> = [
    { id: 'atomic-diagnostics', label: '谱线识别与原子反演' },
    { id: 'line-fit', label: '单线轮廓拟合' },
    { id: 'molecular-trot', label: 'N₂ 分子转动温度诊断' },
  ]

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
              {analysis.lineIdResult && (
                <div className="rounded border border-slate-200 bg-slate-50 p-2.5">
                  <div className="font-medium text-slate-800">
                    检测到 {analysis.lineIdResult.peak_count} 个特征峰（介质：{analysis.lineIdResult.wavelength_medium}）
                  </div>
                  {analysis.lineIdResult.peaks.length > 0 && (
                    <ul className="mt-1.5 grid gap-1 font-mono text-[11px] sm:grid-cols-2 lg:grid-cols-3">
                      {analysis.lineIdResult.peaks.slice(0, 12).map((p) => (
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
                <NumberInput value={lineCenterNm} step={0.01} onChange={setLineCenterNm} />
              </Field>
              <Field label="真值高斯展宽 σ (pm)">
                <NumberInput value={lineSigmaPm} min={1} max={500} step={1} onChange={setLineSigmaPm} />
              </Field>
              <Field label="相对噪声标准差">
                <NumberInput value={noiseStd} min={0} max={0.5} step={0.005} onChange={setNoiseStd} />
              </Field>
            </div>
            <button
              type="button"
              disabled={analysis.pending}
              onClick={() =>
                void controller.fitSingleLine({
                  line_center_nm: lineCenterNm,
                  line_sigma_pm: lineSigmaPm,
                  noise_scale: noiseStd,
                })
              }
              className="rounded-md bg-[#184b54] px-4 py-1.5 text-sm font-medium text-white hover:bg-[#133b42] disabled:opacity-50"
            >
              {analysis.pending ? '拟合中…' : '执行单线拟合'}
            </button>
          </div>

          {analysis.lineFitResult && (
            <div className="workbench-card space-y-4">
              <div className="grid gap-3 sm:grid-cols-4">
                <MetricCard label="求解状态" value={analysis.lineFitResult.status} sub={`评估次数 ${analysis.lineFitResult.evaluations}`} />
                <MetricCard label="中心波长拟合 (nm)" value={formatFixed(analysis.lineFitResult.fitted_center_nm, 5)} sub={`真值 ${formatFixed(analysis.lineFitResult.true_center_nm, 5)}`} />
                <MetricCard label="高斯展宽拟合 (pm)" value={formatFixed(analysis.lineFitResult.fitted_sigma_pm, 3)} sub={`真值 ${formatFixed(analysis.lineFitResult.true_sigma_pm, 3)}`} />
                <MetricCard label="目标函数值" value={formatSci(analysis.lineFitResult.objective)} />
              </div>
              <SpectrumChart
                x={analysis.lineFitResult.wavelength_nm}
                series={[
                  { name: '观测曲线', data: analysis.lineFitResult.observed, color: '#64748b' },
                  { name: '拟合轮廓', data: analysis.lineFitResult.fitted, color: '#184b54' },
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
                <NumberInput value={n2TrotK} min={150} max={3000} step={25} onChange={setN2TrotK} />
              </Field>
              <Field label="v'=0 上态柱密度 (m⁻²)">
                <NumberInput value={n2ColM2} onChange={setN2ColM2} />
              </Field>
              <Field label="等效分辨率 FWHM (nm)" hint="< 0.25 nm 将触发精细结构偏差告警">
                <NumberInput value={n2FwhmNm} min={0.08} max={1.5} step={0.02} onChange={setN2FwhmNm} />
              </Field>
              <Field label="波长介质">
                <SelectInput
                  value={n2Medium}
                  options={[
                    { value: 'air', label: '空气波长 (air)' },
                    { value: 'vacuum', label: '真空波长 (vacuum)' },
                  ]}
                  onChange={setN2Medium}
                />
              </Field>
              <Field label="相对噪声水平">
                <NumberInput value={n2NoiseStd} min={0} max={0.2} step={0.005} onChange={setN2NoiseStd} />
              </Field>
              <div className="flex items-end pb-1">
                <label className="flex items-center gap-2 text-xs text-slate-700">
                  <input
                    type="checkbox"
                    checked={n2CompareTriplet}
                    onChange={(e) => setN2CompareTriplet(e.target.checked)}
                  />
                  使用 3×3 ³Π 三重态真值
                </label>
              </div>
            </div>
            <button
              type="button"
              disabled={analysis.pending}
              onClick={() =>
                void controller.runMolecularStudy({
                  rotational_temperature_K: n2TrotK,
                  upper_v0_column_density_m2: n2ColM2,
                  effective_resolution_fwhm_nm: n2FwhmNm,
                  wavelength_medium: n2Medium,
                  band_ids: ['n2-sps-0-0', 'n2-sps-0-1', 'n2-sps-0-2'],
                  compare_triplet_reference: n2CompareTriplet,
                  noise_relative_std: n2NoiseStd,
                })
              }
              className="rounded-md bg-[#184b54] px-4 py-1.5 text-sm font-medium text-white hover:bg-[#133b42] disabled:opacity-50"
            >
              {analysis.pending ? '分子诊断计算中…' : '运行 N₂ T_rot 诊断'}
            </button>
          </div>

          {analysis.molecularStudyResult && (
            <div className="workbench-card space-y-4">
              <div className="rounded-md border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-900">
                {analysis.molecularStudyResult.trot_diagnostic.applicability_warning}
              </div>
              <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                <MetricCard
                  label="真值 / 估计 T_rot (K)"
                  value={`${formatFixed(analysis.molecularStudyResult.trot_diagnostic.true_t_rot_K, 1)} / ${formatFixed(analysis.molecularStudyResult.trot_diagnostic.estimated_t_rot_K, 1)}`}
                  sub={analysis.molecularStudyResult.trot_diagnostic.status}
                />
                <MetricCard
                  label="绝对偏差 / 相对偏差"
                  value={`${formatFixed(analysis.molecularStudyResult.trot_diagnostic.bias_K, 1)} K`}
                  sub={
                    analysis.molecularStudyResult.trot_diagnostic.relative_bias !== null
                      ? `${(analysis.molecularStudyResult.trot_diagnostic.relative_bias * 100).toFixed(2)}%`
                      : '—'
                  }
                />
                <MetricCard
                  label="Hund (b) vs ³Π 相对 L2 差"
                  value={formatSci(analysis.molecularStudyResult.triplet_relative_l2_diff)}
                  sub={`配分函数 Q_rot = ${formatFixed(analysis.molecularStudyResult.rotational_partition_function, 1)}`}
                />
                <MetricCard
                  label="截断尾部占比"
                  value={formatSci(analysis.molecularStudyResult.tail_population_fraction)}
                  sub={`约化统计量 ${formatSci(analysis.molecularStudyResult.trot_diagnostic.reduced_statistic)}`}
                />
              </div>
              <SpectrumChart
                x={analysis.molecularStudyResult.wavelength_nm}
                series={[
                  {
                    name: 'Hund case (b) 自旋求和',
                    data: analysis.molecularStudyResult.case_b_radiance_W_m2_sr_m,
                    color: '#184b54',
                  },
                  ...(analysis.molecularStudyResult.triplet_radiance_W_m2_sr_m
                    ? [{
                        name: '精确 3×3 ³Π 三重态参考谱',
                        data: analysis.molecularStudyResult.triplet_radiance_W_m2_sr_m,
                        color: '#c2410c',
                        dash: '4 3',
                      }]
                    : []),
                ]}
                xLabel={`波长 / nm（${analysis.molecularStudyResult.wavelength_medium}）`}
                physicalXAxis
              />
            </div>
          )}
        </div>
      )}
    </div>
  )
}
