import { useEffect, useState } from 'react'
import { SpectrumChart } from './SpectrumChart'

interface DiagnosticsStatus {
  available: boolean
  message: string | null
  missing: string[]
  registered_source_rows: number | null
  computable_transitions: number | null
  identification_only_rows: number | null
  capabilities: string[]
  evidence_level: string
  simulation_assumption_only: boolean
  experimental_validation: boolean
}

interface ParameterRecoveryRow {
  name: string
  unit: string
  truth: number
  estimate: number
  absolute_error: number
  relative_error: number
  local_fisher_std: number | null
}

interface UncertaintyCategoryRow {
  category: string
  status: 'quantified' | 'unknown' | 'not_applicable'
  method: string | null
  parameter_std_physical: Record<string, number> | null
  summary_note: string
}

interface VirtualDesignRow {
  candidate_id: string
  description: string
  observation_kind: string
  nominal_resolution_nm: number
  valid_channels: number
  saturated_channels: number
  peak_snr: number
  effective_rank: number
  is_locally_full_rank: boolean
  condition_number: number | null
  fisher_logdet: number | null
  worst_parameter_relative_std: number | null
  status_note: string
}

interface SyntheticStudyResult {
  run_id: string
  status: 'converged' | 'blocked'
  reason_code: string | null
  replay_digest: string
  evaluation_point_source: 'estimated_physical' | 'truth_fallback'
  wavelength_nm: number[]
  observed_counts: number[]
  predicted_counts: Array<number | null>
  residuals_counts: Array<number | null>
  whitened_residuals: Array<number | null>
  valid_mask: boolean[]
  parameter_recovery: ParameterRecoveryRow[]
  unrecoverable_diagnosis: string[]
  data_effective_rank: number
  free_parameter_count: number
  is_data_locally_full_rank: boolean
  condition_number: number | null
  singular_values: number[]
  weakest_direction: Record<string, number>
  correlation_matrix: number[][] | null
  locality_caveat: string
  uncertainty_budget: UncertaintyCategoryRow[]
  complete_scientific_uncertainty_quantified: boolean
  experiment_design: VirtualDesignRow[]
  experiment_design_ranking: string[]
  experiment_design_caveat: string
  artifacts: Record<string, string>
  evidence_level: string
  simulation_assumption_only: boolean
  experimental_validation: boolean
}

interface IdentifiedCandidateRow {
  species: string
  source_row: number | null
  transition_id: string | null
  catalog_wavelength_nm: number
  catalog_medium: string
  wavelength_kind: string
  matched_wavelength_nm: number
  delta_wavelength_nm: number
  einstein_a_s: number | null
  computable_line_strength: boolean
  missing_fields: string[]
}

interface IdentifiedPeakRow {
  peak_index: number
  wavelength_nm: number
  peak_height: number
  prominence: number
  integrated_area: number
  fwhm_nm: number | null
  assignment_status: 'unique' | 'ambiguous' | 'unmatched'
  blended: boolean
  resolution_adequacy: 'resolved' | 'blended_at_instrument_fwhm' | 'unknown_resolution'
  nearest_candidate_separation_nm: number | null
  uncertainty_note: string
  candidates: IdentifiedCandidateRow[]
  nearby_blend_candidates: IdentifiedCandidateRow[]
}

interface LineIdentificationResult {
  wavelength_medium: string
  registered_source_rows: number
  computable_transitions: number
  identification_only_rows: number
  peak_count: number
  peaks: IdentifiedPeakRow[]
  simulation_assumption_only: boolean
  experimental_validation: boolean
}

const fmt = (value: number | null | undefined, digits = 4): string => {
  if (value === null || value === undefined || !Number.isFinite(value)) return '—'
  const abs = Math.abs(value)
  if (abs !== 0 && (abs < 1e-3 || abs >= 1e4)) return value.toExponential(digits - 1)
  return value.toPrecision(digits)
}

const fmtPercent = (value: number | null | undefined): string => {
  if (value === null || value === undefined || !Number.isFinite(value)) return '—'
  return `${(value * 100).toFixed(2)}%`
}

const formatApiError = (payload: unknown, fallbackStatus: number): string => {
  if (typeof payload === 'object' && payload !== null && 'detail' in payload) {
    const detail = (payload as { detail?: unknown }).detail
    if (typeof detail === 'string' && detail.trim().length > 0) return detail
    if (Array.isArray(detail)) {
      const parts = detail
        .map((item) => {
          if (typeof item === 'string') return item
          if (typeof item === 'object' && item !== null) {
            const rec = item as { loc?: unknown[]; msg?: unknown }
            const loc = Array.isArray(rec.loc) ? rec.loc.join('.') : ''
            const msg = typeof rec.msg === 'string' ? rec.msg : JSON.stringify(item)
            return loc ? `${loc}: ${msg}` : msg
          }
          return String(item)
        })
        .filter((s) => s.length > 0)
      if (parts.length > 0) return parts.join('；')
    }
  }
  return `HTTP ${fallbackStatus}`
}

const parseFiniteNumber = (raw: string, label: string): number => {
  const trimmed = raw.trim()
  if (trimmed.length === 0) throw new Error(`${label} 不能为空`)
  const parsed = Number(trimmed)
  if (!Number.isFinite(parsed)) throw new Error(`${label} 必须是有限数值（支持科学计数法如 5e12）`)
  return parsed
}

export function DiagnosticsWorkbench() {
  const [status, setStatus] = useState<DiagnosticsStatus | null>(null)
  const [statusError, setStatusError] = useState<string | null>(null)
  const [running, setRunning] = useState(false)
  const [runError, setRunError] = useState<string | null>(null)
  const [result, setResult] = useState<SyntheticStudyResult | null>(null)
  const [identifying, setIdentifying] = useState(false)
  const [identifyError, setIdentifyError] = useState<string | null>(null)
  const [lineIdResult, setLineIdResult] = useState<LineIdentificationResult | null>(null)

  const [wlMin, setWlMin] = useState('745')
  const [wlMax, setWlMax] = useState('820')
  const [pixels, setPixels] = useState('200')
  const [ilsfFwhm, setIlsfFwhm] = useState('0.1')
  const [trueTexc, setTrueTexc] = useState('0.85')
  const [trueCol, setTrueCol] = useState('5e12')
  const [trueSigma, setTrueSigma] = useState('25')
  const [initTexc, setInitTexc] = useState('0.65')
  const [initCol, setInitCol] = useState('2e12')
  const [initSigma, setInitSigma] = useState('18')
  const [includeNoise, setIncludeNoise] = useState(true)
  const [seed, setSeed] = useState('20261213')
  const [includeDesign, setIncludeDesign] = useState(true)

  useEffect(() => {
    const controller = new AbortController()
    fetch('/api/diagnostics/status', { signal: controller.signal })
      .then((res) => (res.ok ? res.json() : Promise.reject(new Error(`HTTP ${res.status}`))))
      .then((data: DiagnosticsStatus) => setStatus(data))
      .catch((err: unknown) => {
        if (err instanceof DOMException && err.name === 'AbortError') return
        setStatusError(err instanceof Error ? err.message : '无法加载诊断引擎状态')
      })
    return () => controller.abort()
  }, [])

  const runStudy = async () => {
    setRunning(true)
    setRunError(null)
    setLineIdResult(null)
    setIdentifyError(null)
    try {
      const payload = {
        wavelength_min_nm: parseFiniteNumber(wlMin, '波段起点'),
        wavelength_max_nm: parseFiniteNumber(wlMax, '波段终点'),
        pixel_count: Math.round(parseFiniteNumber(pixels, '像素数')),
        ilsf_fwhm_nm: parseFiniteNumber(ilsfFwhm, 'ILSF FWHM'),
        true_excitation_temperature_eV: parseFiniteNumber(trueTexc, '真值 T_exc'),
        true_upper_column_density_m2: parseFiniteNumber(trueCol, '真值 N_upper'),
        true_intrinsic_gaussian_sigma_pm: parseFiniteNumber(trueSigma, '真值 σ_int'),
        initial_excitation_temperature_eV: parseFiniteNumber(initTexc, '初值 T_exc'),
        initial_upper_column_density_m2: parseFiniteNumber(initCol, '初值 N_upper'),
        initial_intrinsic_gaussian_sigma_pm: parseFiniteNumber(initSigma, '初值 σ_int'),
        include_noise: includeNoise,
        random_seed: Math.round(parseFiniteNumber(seed, '随机种子')),
        include_experiment_design: includeDesign,
      }
      const response = await fetch('/api/diagnostics/synthetic-study', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      })
      if (!response.ok) {
        const errPayload: unknown = await response.json().catch(() => ({}))
        throw new Error(formatApiError(errPayload, response.status))
      }
      const data = (await response.json()) as SyntheticStudyResult
      setResult(data)
    } catch (err: unknown) {
      setRunError(err instanceof Error ? err.message : '诊断运行失败')
    } finally {
      setRunning(false)
    }
  }

  const runLineIdentification = async () => {
    if (!result) return
    setIdentifying(true)
    setIdentifyError(null)
    try {
      const fwhm = parseFiniteNumber(ilsfFwhm, 'ILSF FWHM')
      const response = await fetch('/api/diagnostics/identify-lines', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          wavelength_nm: result.wavelength_nm,
          intensity: result.observed_counts,
          wavelength_medium: 'vacuum',
          min_prominence: 25.0,
          match_tolerance_nm: Math.max(0.05, fwhm * 0.6),
          instrument_fwhm_nm: fwhm,
        }),
      })
      if (!response.ok) {
        const errPayload: unknown = await response.json().catch(() => ({}))
        throw new Error(formatApiError(errPayload, response.status))
      }
      const data = (await response.json()) as LineIdentificationResult
      setLineIdResult(data)
    } catch (err: unknown) {
      setIdentifyError(err instanceof Error ? err.message : '谱线识别失败')
    } finally {
      setIdentifying(false)
    }
  }

  const paramNames = result
    ? result.parameter_recovery.length > 0
      ? result.parameter_recovery.map((r) => r.name)
      : Object.keys(result.weakest_direction)
    : []

  return (
    <div className="space-y-6">
      <section className="rounded-lg border border-slate-200 bg-white p-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-base font-semibold text-slate-900">
              V0.6 科学诊断引擎（谱线识别 · 合成反演 · Fisher 相关性 · 不确定度 · 虚拟实验设计）
            </h2>
            <p className="mt-1 text-xs text-slate-600">
              所有结果由后端核心诊断库计算，证据等级 E3（仅合成假设，不构成真实实验标定或实测验证）。
            </p>
          </div>
          {status && (
            <span
              className={`rounded px-2.5 py-1 text-xs font-medium ${
                status.available
                  ? 'bg-emerald-50 text-emerald-700'
                  : 'bg-amber-50 text-amber-800'
              }`}
            >
              {status.available
                ? `源表就绪：${status.registered_source_rows} 行 / ${status.computable_transitions} 条可计算线`
                : '本地 NIST 真空源表缺失'}
            </span>
          )}
        </div>
        {statusError && (
          <p className="mt-3 rounded bg-red-50 px-3 py-2 text-xs text-red-700">{statusError}</p>
        )}
        {status && !status.available && (
          <div className="mt-3 rounded border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">
            <p className="font-medium">{status.message ?? '缺少本地原始数据表'}</p>
            {status.missing.length > 0 && (
              <p className="mt-1 font-mono text-[11px]">缺失：{status.missing.join(', ')}</p>
            )}
          </div>
        )}
      </section>

      <section className="rounded-lg border border-slate-200 bg-white p-5">
        <h3 className="text-sm font-semibold text-slate-800">合成真空 Ar I 闭环参数</h3>
        <div className="mt-3 grid grid-cols-2 gap-3 text-xs sm:grid-cols-4">
          <label className="flex flex-col gap-1">
            <span>波段起点 (nm)</span>
            <input
              type="text"
              inputMode="decimal"
              className="rounded border border-slate-300 px-2 py-1 font-mono"
              value={wlMin}
              onChange={(e) => setWlMin(e.target.value)}
            />
          </label>
          <label className="flex flex-col gap-1">
            <span>波段终点 (nm)</span>
            <input
              type="text"
              inputMode="decimal"
              className="rounded border border-slate-300 px-2 py-1 font-mono"
              value={wlMax}
              onChange={(e) => setWlMax(e.target.value)}
            />
          </label>
          <label className="flex flex-col gap-1">
            <span>像素数</span>
            <input
              type="text"
              inputMode="numeric"
              className="rounded border border-slate-300 px-2 py-1 font-mono"
              value={pixels}
              onChange={(e) => setPixels(e.target.value)}
            />
          </label>
          <label className="flex flex-col gap-1">
            <span>ILSF FWHM (nm, ≥0.02)</span>
            <input
              type="text"
              inputMode="decimal"
              className="rounded border border-slate-300 px-2 py-1 font-mono"
              value={ilsfFwhm}
              onChange={(e) => setIlsfFwhm(e.target.value)}
            />
          </label>
          <label className="flex flex-col gap-1">
            <span>真值 T_exc (eV)</span>
            <input
              type="text"
              inputMode="decimal"
              className="rounded border border-slate-300 px-2 py-1 font-mono"
              value={trueTexc}
              onChange={(e) => setTrueTexc(e.target.value)}
            />
          </label>
          <label className="flex flex-col gap-1">
            <span>真值 N_upper (m⁻²)</span>
            <input
              type="text"
              className="rounded border border-slate-300 px-2 py-1 font-mono"
              value={trueCol}
              onChange={(e) => setTrueCol(e.target.value)}
            />
          </label>
          <label className="flex flex-col gap-1">
            <span>真值 σ_int (pm)</span>
            <input
              type="text"
              inputMode="decimal"
              className="rounded border border-slate-300 px-2 py-1 font-mono"
              value={trueSigma}
              onChange={(e) => setTrueSigma(e.target.value)}
            />
          </label>
          <label className="flex flex-col gap-1">
            <span>随机种子</span>
            <input
              type="text"
              inputMode="numeric"
              className="rounded border border-slate-300 px-2 py-1 font-mono"
              value={seed}
              onChange={(e) => setSeed(e.target.value)}
            />
          </label>
          <label className="flex flex-col gap-1">
            <span>初值 T_exc (eV)</span>
            <input
              type="text"
              inputMode="decimal"
              className="rounded border border-slate-300 px-2 py-1 font-mono"
              value={initTexc}
              onChange={(e) => setInitTexc(e.target.value)}
            />
          </label>
          <label className="flex flex-col gap-1">
            <span>初值 N_upper (m⁻²)</span>
            <input
              type="text"
              className="rounded border border-slate-300 px-2 py-1 font-mono"
              value={initCol}
              onChange={(e) => setInitCol(e.target.value)}
            />
          </label>
          <label className="flex flex-col gap-1">
            <span>初值 σ_int (pm)</span>
            <input
              type="text"
              inputMode="decimal"
              className="rounded border border-slate-300 px-2 py-1 font-mono"
              value={initSigma}
              onChange={(e) => setInitSigma(e.target.value)}
            />
          </label>
          <div className="flex flex-col justify-end gap-1.5">
            <label className="flex items-center gap-1.5">
              <input
                type="checkbox"
                checked={includeNoise}
                onChange={(e) => setIncludeNoise(e.target.checked)}
              />
              <span>加入观测噪声</span>
            </label>
            <label className="flex items-center gap-1.5">
              <input
                type="checkbox"
                checked={includeDesign}
                onChange={(e) => setIncludeDesign(e.target.checked)}
              />
              <span>运行虚拟实验设计对比</span>
            </label>
          </div>
        </div>
        <div className="mt-4 flex flex-wrap items-center gap-3">
          <button
            type="button"
            disabled={running || status === null || !status.available}
            onClick={() => void runStudy()}
            className="rounded bg-blue-600 px-4 py-1.5 text-xs font-medium text-white hover:bg-blue-700 disabled:bg-slate-400"
          >
            {running ? '计算中…' : '运行科学诊断闭环'}
          </button>
          {result && (
            <button
              type="button"
              disabled={identifying || status === null || !status.available}
              onClick={() => void runLineIdentification()}
              className="rounded border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
            >
              {identifying ? '识别中…' : '对当前观测谱执行谱线识别'}
            </button>
          )}
          {runError && <span className="text-xs text-red-600">{runError}</span>}
          {identifyError && <span className="text-xs text-red-600">{identifyError}</span>}
        </div>
      </section>

      {result && (
        <div className="space-y-6">
          <section className="rounded-lg border border-slate-200 bg-white p-5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h3 className="text-sm font-semibold text-slate-800">
                  观测谱与拟合预测（run_id: <span className="font-mono">{result.run_id}</span>）
                </h3>
                <p className="mt-0.5 font-mono text-[11px] text-slate-500">
                  replay_digest: {result.replay_digest}
                </p>
              </div>
              <div className="flex gap-2 text-xs">
                {Object.entries(result.artifacts).map(([name, url]) => (
                  <a
                    key={name}
                    href={url}
                    download={name}
                    className="rounded border border-slate-300 px-2 py-0.5 text-slate-700 hover:bg-slate-50"
                  >
                    下载 {name}
                  </a>
                ))}
              </div>
            </div>
            {result.status === 'blocked' && (
              <div className="mt-3 rounded border border-amber-300 bg-amber-50 p-3 text-xs text-amber-900">
                <p className="font-semibold">
                  反演状态：blocked（reason_code: {result.reason_code ?? 'unknown'}）
                </p>
                {result.unrecoverable_diagnosis.length > 0 && (
                  <ul className="mt-1 list-disc pl-5">
                    {result.unrecoverable_diagnosis.map((line) => (
                      <li key={line}>{line}</li>
                    ))}
                  </ul>
                )}
              </div>
            )}
            <div className="mt-3">
              <SpectrumChart
                x={result.wavelength_nm}
                physicalXAxis
                series={[
                  { name: '观测计数', data: result.observed_counts, color: '#2563eb' },
                  { name: '拟合预测', data: result.predicted_counts, color: '#ea580c' },
                ]}
              />
            </div>
            <div className="mt-4">
              <h4 className="mb-1 text-xs font-medium text-slate-700">白化残差（valid 通道）</h4>
              <SpectrumChart
                x={result.wavelength_nm}
                physicalXAxis
                allowNegativeY
                series={[
                  { name: '白化残差', data: result.whitened_residuals, color: '#0f766e' },
                ]}
              />
            </div>
          </section>

          <section className="rounded-lg border border-slate-200 bg-white p-5">
            <h3 className="text-sm font-semibold text-slate-800">参数恢复与局部 Fisher / SVD 诊断</h3>
            <p className="mt-1 text-xs text-slate-600">
              数据专用有效秩：{result.data_effective_rank} / {result.free_parameter_count} · 条件数：
              {fmt(result.condition_number)} · 状态：{result.status}
              {result.reason_code ? ` (${result.reason_code})` : ''} · Fisher 评估点：
              {result.evaluation_point_source}
            </p>
            <p className="mt-1 text-xs text-slate-600">
              奇异值：
              <span className="font-mono">
                {result.singular_values.map((v) => fmt(v, 3)).join(', ') || '—'}
              </span>
              {' · '}最弱奇异方向：
              <span className="font-mono">
                {Object.entries(result.weakest_direction)
                  .map(([k, v]) => `${k}=${fmt(v, 3)}`)
                  .join(', ') || '—'}
              </span>
            </p>
            <p className="mt-1 text-[11px] text-amber-800">{result.locality_caveat}</p>
            {result.unrecoverable_diagnosis.length > 0 && result.status !== 'blocked' && (
              <div className="mt-2 rounded border border-amber-200 bg-amber-50 p-2.5 text-xs text-amber-900">
                <p className="font-medium">不可恢复/耦合诊断提示：</p>
                <ul className="mt-1 list-disc pl-5">
                  {result.unrecoverable_diagnosis.map((line) => (
                    <li key={line}>{line}</li>
                  ))}
                </ul>
              </div>
            )}
            <div className="mt-3 overflow-x-auto">
              <table className="w-full border-collapse text-left text-xs">
                <thead>
                  <tr className="border-b border-slate-200 text-slate-500">
                    <th className="py-1.5 pr-3">参数</th>
                    <th className="py-1.5 pr-3">单位</th>
                    <th className="py-1.5 pr-3">合成真值</th>
                    <th className="py-1.5 pr-3">反演估计</th>
                    <th className="py-1.5 pr-3">相对误差</th>
                    <th className="py-1.5">局部 Fisher 1σ</th>
                  </tr>
                </thead>
                <tbody>
                  {result.parameter_recovery.map((row) => (
                    <tr key={row.name} className="border-b border-slate-100">
                      <td className="py-1.5 pr-3 font-mono">{row.name}</td>
                      <td className="py-1.5 pr-3">{row.unit}</td>
                      <td className="py-1.5 pr-3 font-mono">{fmt(row.truth)}</td>
                      <td className="py-1.5 pr-3 font-mono">{fmt(row.estimate)}</td>
                      <td className="py-1.5 pr-3 font-mono">{fmtPercent(row.relative_error)}</td>
                      <td className="py-1.5 font-mono">{fmt(row.local_fisher_std)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            {result.correlation_matrix && result.correlation_matrix.length === paramNames.length && (
              <div className="mt-4">
                <h4 className="text-xs font-semibold text-slate-700">数据专用 Fisher 参数相关性矩阵</h4>
                <div className="mt-2 overflow-x-auto">
                  <table className="w-full border-collapse text-left text-xs">
                    <thead>
                      <tr className="border-b border-slate-200 text-slate-500">
                        <th className="py-1 pr-3">参数</th>
                        {paramNames.map((name) => (
                          <th key={name} className="py-1 pr-3 font-mono">
                            {name}
                          </th>
                        ))}
                      </tr>
                    </thead>
                    <tbody>
                      {result.correlation_matrix.map((row, rIdx) => (
                        <tr key={paramNames[rIdx]} className="border-b border-slate-100">
                          <td className="py-1 pr-3 font-mono text-slate-700">{paramNames[rIdx]}</td>
                          {row.map((val, cIdx) => (
                            <td key={`${rIdx}-${cIdx}`} className="py-1 pr-3 font-mono">
                              {fmt(val, 3)}
                            </td>
                          ))}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}
          </section>

          <section className="rounded-lg border border-slate-200 bg-white p-5">
            <h3 className="text-sm font-semibold text-slate-800">
              六类可分离不确定度账本（完整科学不确定度已量化：
              {result.complete_scientific_uncertainty_quantified ? '是' : '否'}）
            </h3>
            <div className="mt-3 overflow-x-auto">
              <table className="w-full border-collapse text-left text-xs">
                <thead>
                  <tr className="border-b border-slate-200 text-slate-500">
                    <th className="py-1.5 pr-3">来源类别</th>
                    <th className="py-1.5 pr-3">状态</th>
                    <th className="py-1.5 pr-3">方法</th>
                    <th className="py-1.5 pr-3">物理域 1σ</th>
                    <th className="py-1.5">说明</th>
                  </tr>
                </thead>
                <tbody>
                  {result.uncertainty_budget.map((row) => (
                    <tr key={row.category} className="border-b border-slate-100">
                      <td className="py-1.5 pr-3 font-mono">{row.category}</td>
                      <td className="py-1.5 pr-3">
                        <span
                          className={`rounded px-1.5 py-0.5 text-[11px] ${
                            row.status === 'quantified'
                              ? 'bg-emerald-50 text-emerald-700'
                              : 'bg-slate-100 text-slate-700'
                          }`}
                        >
                          {row.status}
                        </span>
                      </td>
                      <td className="py-1.5 pr-3 font-mono">{row.method ?? '—'}</td>
                      <td className="py-1.5 pr-3 font-mono text-[11px]">
                        {row.parameter_std_physical
                          ? Object.entries(row.parameter_std_physical)
                              .map(([k, v]) => `${k}: ${fmt(v, 3)}`)
                              .join('; ')
                          : '—'}
                      </td>
                      <td className="py-1.5 text-slate-600">{row.summary_note}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          {result.experiment_design.length > 0 && (
            <section className="rounded-lg border border-slate-200 bg-white p-5">
              <h3 className="text-sm font-semibold text-slate-800">
                虚拟实验设计对比（排序：{result.experiment_design_ranking.join(' > ')}）
              </h3>
              <p className="mt-1 text-[11px] text-amber-800">{result.experiment_design_caveat}</p>
              <div className="mt-3 overflow-x-auto">
                <table className="w-full border-collapse text-left text-xs">
                  <thead>
                    <tr className="border-b border-slate-200 text-slate-500">
                      <th className="py-1.5 pr-3">候选配置</th>
                      <th className="py-1.5 pr-3">分辨率 (nm)</th>
                      <th className="py-1.5 pr-3">饱和数</th>
                      <th className="py-1.5 pr-3">峰值 SNR</th>
                      <th className="py-1.5 pr-3">有效秩</th>
                      <th className="py-1.5 pr-3">Fisher logdet</th>
                      <th className="py-1.5">最差参数相对 1σ</th>
                    </tr>
                  </thead>
                  <tbody>
                    {result.experiment_design.map((row) => (
                      <tr key={row.candidate_id} className="border-b border-slate-100">
                        <td className="py-1.5 pr-3 font-mono">{row.candidate_id}</td>
                        <td className="py-1.5 pr-3 font-mono">{fmt(row.nominal_resolution_nm)}</td>
                        <td className="py-1.5 pr-3 font-mono">{row.saturated_channels}</td>
                        <td className="py-1.5 pr-3 font-mono">{fmt(row.peak_snr)}</td>
                        <td className="py-1.5 pr-3 font-mono">{row.effective_rank}</td>
                        <td className="py-1.5 pr-3 font-mono">{fmt(row.fisher_logdet)}</td>
                        <td className="py-1.5 font-mono">
                          {fmtPercent(row.worst_parameter_relative_std)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          )}

          {lineIdResult && (
            <section className="rounded-lg border border-slate-200 bg-white p-5">
              <h3 className="text-sm font-semibold text-slate-800">
                谱线识别与混叠结果（检出 {lineIdResult.peak_count} 峰；登记{' '}
                {lineIdResult.registered_source_rows} 行 / {lineIdResult.computable_transitions}{' '}
                条可计算线 / {lineIdResult.identification_only_rows} 条仅识别行）
              </h3>
              <div className="mt-3 overflow-x-auto">
                <table className="w-full border-collapse text-left text-xs">
                  <thead>
                    <tr className="border-b border-slate-200 text-slate-500">
                      <th className="py-1.5 pr-3">峰位 (nm)</th>
                      <th className="py-1.5 pr-3">FWHM (nm)</th>
                      <th className="py-1.5 pr-3">归属状态</th>
                      <th className="py-1.5 pr-3">混叠</th>
                      <th className="py-1.5 pr-3">候选跃迁（物种 / Δλ / 可算线强）</th>
                      <th className="py-1.5">不确定性说明</th>
                    </tr>
                  </thead>
                  <tbody>
                    {lineIdResult.peaks.map((peak) => (
                      <tr key={peak.peak_index} className="border-b border-slate-100">
                        <td className="py-1.5 pr-3 font-mono">{fmt(peak.wavelength_nm, 6)}</td>
                        <td className="py-1.5 pr-3 font-mono">{fmt(peak.fwhm_nm, 4)}</td>
                        <td className="py-1.5 pr-3 font-mono">{peak.assignment_status}</td>
                        <td className="py-1.5 pr-3">
                          {peak.blended ? '混叠' : peak.resolution_adequacy}
                        </td>
                        <td className="py-1.5 pr-3 font-mono text-[11px]">
                          {peak.candidates.length > 0
                            ? peak.candidates
                                .slice(0, 3)
                                .map(
                                  (c) =>
                                    `${c.species} ${fmt(c.catalog_wavelength_nm, 6)} (Δ=${fmt(
                                      c.delta_wavelength_nm,
                                      3,
                                    )}, ${c.computable_line_strength ? '可算A' : '仅识别'})`,
                                )
                                .join(' | ')
                            : '—'}
                        </td>
                        <td className="py-1.5 text-slate-600">{peak.uncertainty_note}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          )}
        </div>
      )}
    </div>
  )
}
