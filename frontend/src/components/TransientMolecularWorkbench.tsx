import { useEffect, useState } from 'react'
import { SpectrumChart } from './SpectrumChart'

interface WorkbenchStatus {
  available: boolean
  n2_catalog_available: boolean
  n2_catalog_path: string
  n2_catalog_sha256: string | null
  transient_m2_available: boolean
  transient_m2_reason: string | null
  eedf_available: boolean
  capabilities: string[]
  n2_missing_physics: string[]
  multispecies_missing_physics: string[]
  transient_missing_physics: string[]
  evidence_level: string
  simulation_assumption_only: boolean
  experimental_validation: boolean
}

interface N2TrotDiagnostic {
  source_model: string
  fitted_model: string
  true_t_rot_K: number
  estimated_t_rot_K: number | null
  bias_K: number | null
  relative_bias: number | null
  reduced_statistic: number | null
  status: 'converged' | 'blocked'
  applicability_warning: string
}

interface N2SPSResult {
  catalog_id: string
  catalog_sha256: string
  wavelength_medium: 'air' | 'vacuum'
  band_ids: string[]
  band_head_wavelengths_nm: Record<string, number>
  rotational_partition_function: number
  tail_population_fraction: number
  wavelength_nm: number[]
  case_b_radiance_W_m2_sr_m: number[]
  triplet_radiance_W_m2_sr_m: number[] | null
  triplet_relative_l2_diff: number | null
  trot_diagnostic: N2TrotDiagnostic | null
  applicability_notes: string[]
  evidence_level: string
  simulation_assumption_only: boolean
  experimental_validation: boolean
}

interface BlendFeatureRow {
  ar_transition_id: string
  ar_wavelength_nm: number
  n2_band_id: string
  nearest_n2_line_wavelength_nm: number
  separation_nm: number
  n2_to_ar_center_ratio: number | null
}

interface ArN2MixedResult {
  coupling_regime: string
  n2_coupling_model: string
  wavelength_medium: 'air' | 'vacuum'
  combined_sha256: string
  wavelength_nm: number[]
  ar_i_radiance_W_m2_sr_m: number[]
  n2_sps_radiance_W_m2_sr_m: number[]
  combined_radiance_W_m2_sr_m: number[]
  ar_i_integrated_radiance_W_m2_sr: number
  n2_sps_integrated_radiance_W_m2_sr: number
  combined_integrated_radiance_W_m2_sr: number
  blended_features: BlendFeatureRow[]
  missing_physics: string[]
  evidence_level: string
  simulation_assumption_only: boolean
  experimental_validation: boolean
}

interface TransientHiPIMSResult {
  kinetics_model: string
  method: string
  scope_notice: string
  time_us: number[]
  drive_te_eV: number[]
  drive_ne_m3: number[]
  excited_4s_total_m3: number[]
  excited_4p_total_m3: number[]
  qss_excited_4p_total_m3: number[]
  max_excited_relative_lag: number
  peak_lag_time_us: number
  max_conservation_error: number
  setpoints_nm: number[]
  time_bin_centers_us: number[]
  expected_counts_2d: number[][]
  per_trigger_jitter_extra_var_2d: number[][]
  peak_instantaneous_rate_counts_s: number
  jitter_tail_probability: number
  max_quadrature_subintervals_used: number
  missing_physics: string[]
  evidence_level: string
  simulation_assumption_only: boolean
  experimental_validation: boolean
}

type SubView = 'n2' | 'mixed' | 'transient'

function heatColor(ratio: number): string {
  const r = Math.max(0, Math.min(1, ratio))
  const red = Math.round(15 + 235 * Math.pow(r, 0.7))
  const green = Math.round(35 + 170 * Math.sin(r * Math.PI * 0.85))
  const blue = Math.round(90 + 140 * (1 - r))
  return `rgb(${red}, ${green}, ${blue})`
}

function formatApiError(detail: unknown, fallback: string): string {
  if (typeof detail === 'string' && detail.trim()) {
    return detail
  }
  if (Array.isArray(detail)) {
    const parts = detail
      .map((item) => {
        if (typeof item === 'string') return item
        if (item && typeof item === 'object' && 'msg' in item) {
          const loc =
            'loc' in item && Array.isArray((item as { loc?: unknown }).loc)
              ? `${(item as { loc: unknown[] }).loc.join('.')}: `
              : ''
          return `${loc}${String((item as { msg: unknown }).msg)}`
        }
        return null
      })
      .filter((s): s is string => Boolean(s))
    if (parts.length > 0) return parts.join('; ')
  }
  return fallback
}

function safeNumber(raw: string, fallback: number): number {
  if (raw.trim() === '') return fallback
  const parsed = Number(raw)
  return Number.isFinite(parsed) ? parsed : fallback
}

export function TransientMolecularWorkbench() {
  const [status, setStatus] = useState<WorkbenchStatus | null>(null)
  const [subView, setSubView] = useState<SubView>('n2')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  // N2 SPS controls
  const [n2Trot, setN2Trot] = useState(650)
  const [n2Fwhm, setN2Fwhm] = useState(0.25)
  const [n2Medium, setN2Medium] = useState<'air' | 'vacuum'>('air')
  const [n2Triplet, setN2Triplet] = useState(true)
  const [n2Diag, setN2Diag] = useState(true)
  const [n2Result, setN2Result] = useState<N2SPSResult | null>(null)

  // Ar/N2 Mixed controls
  const [mixTrot, setMixTrot] = useState(650)
  const [mixFwhm, setMixFwhm] = useState(0.15)
  const [mixUseTriplet, setMixUseTriplet] = useState(false)
  const [mixResult, setMixResult] = useState<ArN2MixedResult | null>(null)

  // HiPIMS Transient controls
  const [kineticsModel, setKineticsModel] = useState<'maxwellian_m2_cr' | 'eedf_steady_state_notice'>(
    'maxwellian_m2_cr',
  )
  const [odeMethod, setOdeMethod] = useState<'Radau' | 'BDF'>('Radau')
  const [pulseWidthUs, setPulseWidthUs] = useState(20)
  const [peakTe, setPeakTe] = useState(3.8)
  const [gateWidthUs, setGateWidthUs] = useState(4)
  const [binCount, setBinCount] = useState(14)
  const [jitterUs, setJitterUs] = useState(0.8)
  const [selectedLineIdx, setSelectedLineIdx] = useState(0)
  const [trResult, setTrResult] = useState<TransientHiPIMSResult | null>(null)

  useEffect(() => {
    fetch('/api/workbench-v07/status')
      .then((r) => r.json())
      .then((data: WorkbenchStatus) => setStatus(data))
      .catch(() => setError('无法连接 /api/workbench-v07/status'))
  }, [])

  const runN2 = async () => {
    setBusy(true)
    setError(null)
    try {
      const resp = await fetch('/api/workbench-v07/n2-sps', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          rotational_temperature_K: n2Trot,
          ilsf_fwhm_nm: n2Fwhm,
          wavelength_medium: n2Medium,
          band_ids: ['n2-sps-0-0', 'n2-sps-0-1', 'n2-sps-0-2'],
          compare_triplet_reference: n2Triplet,
          run_trot_diagnostic: n2Diag,
        }),
      })
      const body = await resp.json()
      if (!resp.ok) {
        setError(formatApiError(body.detail, 'N2 SPS 运行失败'))
        return
      }
      setN2Result(body as N2SPSResult)
    } catch {
      setError('请求 /api/workbench-v07/n2-sps 失败')
    } finally {
      setBusy(false)
    }
  }

  const runMixed = async () => {
    setBusy(true)
    setError(null)
    try {
      const resp = await fetch('/api/workbench-v07/ar-n2-mixed', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          n2_rotational_temperature_K: mixTrot,
          ilsf_fwhm_nm: mixFwhm,
          wavelength_medium: 'air',
          n2_use_triplet_reference: mixUseTriplet,
        }),
      })
      const body = await resp.json()
      if (!resp.ok) {
        setError(formatApiError(body.detail, 'Ar/N2 混合谱运行失败'))
        return
      }
      setMixResult(body as ArN2MixedResult)
    } catch {
      setError('请求 /api/workbench-v07/ar-n2-mixed 失败')
    } finally {
      setBusy(false)
    }
  }

  const runTransient = async () => {
    setBusy(true)
    setError(null)
    try {
      const resp = await fetch('/api/workbench-v07/transient-hipims', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          kinetics_model: kineticsModel,
          method: odeMethod,
          pulse_width_us: pulseWidthUs,
          peak_te_eV: peakTe,
          gate_width_us: gateWidthUs,
          bin_count: binCount,
          trigger_jitter_std_us: jitterUs,
        }),
      })
      const body = await resp.json()
      if (!resp.ok) {
        setError(formatApiError(body.detail, 'HiPIMS 瞬态运行失败'))
        return
      }
      setTrResult(body as TransientHiPIMSResult)
      setSelectedLineIdx(0)
    } catch {
      setError('请求 /api/workbench-v07/transient-hipims 失败')
    } finally {
      setBusy(false)
    }
  }

  const maxHeat =
    trResult !== null
      ? Math.max(...trResult.expected_counts_2d.flatMap((row) => row), 1e-30)
      : 1

  return (
    <div className="space-y-4">
      <div className="rounded-lg border border-amber-300 bg-amber-50 p-3 text-xs text-amber-900">
        <div className="font-semibold">
          合成科研工作台（V0.7-D）— 仅限合成研究（simulation_assumption_only = true，experimental_validation = false）
        </div>
        <div className="mt-1">
          所有计算均在后端核心计算库执行，前端零科学重算。真实设备标定（E4）与独立放电实测验证（E5–E6）仍受门禁阻塞。
        </div>
        {status && (
          <div className="mt-1 flex flex-wrap gap-3 text-[11px] text-amber-800">
            <span>N₂ 目录：{status.n2_catalog_available ? '可用' : '缺失'}（{status.n2_catalog_path}）</span>
            <span>M2 瞬态 CR：{status.transient_m2_available ? '可用' : `受阻（${status.transient_m2_reason ?? '无本地公开数据'}）`}</span>
            <span>证据级别：{status.evidence_level}</span>
          </div>
        )}
      </div>

      <div className="flex flex-wrap gap-2">
        <button
          type="button"
          onClick={() => {
            setSubView('n2')
            setError(null)
          }}
          className={`rounded px-3 py-1.5 text-sm font-medium ${
            subView === 'n2' ? 'bg-blue-600 text-white' : 'bg-white text-slate-700 border border-slate-300'
          }`}
        >
          N₂ 分子带与转动温度诊断
        </button>
        <button
          type="button"
          onClick={() => {
            setSubView('mixed')
            setError(null)
          }}
          className={`rounded px-3 py-1.5 text-sm font-medium ${
            subView === 'mixed' ? 'bg-blue-600 text-white' : 'bg-white text-slate-700 border border-slate-300'
          }`}
        >
          Ar I + N₂ 混合谱叠加
        </button>
        <button
          type="button"
          onClick={() => {
            setSubView('transient')
            setError(null)
          }}
          className={`rounded px-3 py-1.5 text-sm font-medium ${
            subView === 'transient' ? 'bg-blue-600 text-white' : 'bg-white text-slate-700 border border-slate-300'
          }`}
        >
          HiPIMS 瞬态动力学与 SR430 门控
        </button>
      </div>

      {error && (
        <div className="rounded border border-rose-300 bg-rose-50 p-3 text-sm text-rose-800">
          {error}
        </div>
      )}

      {subView === 'n2' && (
        <div className="space-y-4 rounded-lg border border-slate-200 bg-white p-4">
          <div className="flex flex-wrap items-end gap-3 text-sm">
            <label className="flex flex-col">
              <span className="text-xs text-slate-600">转动温度 T_rot (K)</span>
              <input
                type="number"
                value={n2Trot}
                min={150}
                max={3000}
                step={50}
                onChange={(e) => setN2Trot(safeNumber(e.target.value, n2Trot))}
                className="w-28 rounded border border-slate-300 px-2 py-1"
              />
            </label>
            <label className="flex flex-col">
              <span className="text-xs text-slate-600">仪器 FWHM (nm)</span>
              <input
                type="number"
                value={n2Fwhm}
                min={0.08}
                max={1.5}
                step={0.05}
                onChange={(e) => setN2Fwhm(safeNumber(e.target.value, n2Fwhm))}
                className="w-28 rounded border border-slate-300 px-2 py-1"
              />
            </label>
            <label className="flex flex-col">
              <span className="text-xs text-slate-600">波长介质</span>
              <select
                value={n2Medium}
                onChange={(e) => setN2Medium(e.target.value as 'air' | 'vacuum')}
                className="w-60 rounded border border-slate-300 px-2 py-1"
              >
                <option value="air">AIR</option>
                <option value="vacuum">VACUUM</option>
              </select>
            </label>
            <label className="flex items-center gap-1.5 text-xs">
              <input
                type="checkbox"
                checked={n2Triplet}
                onChange={(e) => setN2Triplet(e.target.checked)}
              />
              叠加独立三重态 ³Π 参考谱
            </label>
            <label className="flex items-center gap-1.5 text-xs">
              <input
                type="checkbox"
                checked={n2Diag}
                onChange={(e) => setN2Diag(e.target.checked)}
              />
              运行 T_rot 跨模型诊断
            </label>
            <button
              type="button"
              disabled={busy}
              onClick={runN2}
              className="rounded bg-blue-600 px-4 py-1.5 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-50"
            >
              {busy ? '计算中…' : '运行 N₂ SPS 模拟'}
            </button>
          </div>

          {n2Result && (
            <div className="space-y-3">
              <div className="grid gap-3 sm:grid-cols-4 text-xs">
                <div className="rounded border border-slate-200 p-2">
                  <div className="text-slate-500">目录 ID / 介质</div>
                  <div className="font-mono font-semibold">{n2Result.catalog_id}</div>
                  <div>{n2Result.wavelength_medium.toUpperCase()}</div>
                </div>
                <div className="rounded border border-slate-200 p-2">
                  <div className="text-slate-500">转动配分函数 Q_rot</div>
                  <div className="font-mono font-semibold">
                    {n2Result.rotational_partition_function.toFixed(2)}
                  </div>
                  <div>截断尾占比 {(n2Result.tail_population_fraction * 100).toExponential(2)}%</div>
                </div>
                <div className="rounded border border-slate-200 p-2">
                  <div className="text-slate-500">Hund (b) vs ³Π 相对 L2</div>
                  <div className="font-mono font-semibold">
                    {n2Result.triplet_relative_l2_diff !== null
                      ? `${(n2Result.triplet_relative_l2_diff * 100).toFixed(2)}%`
                      : '未启用'}
                  </div>
                </div>
                <div className="rounded border border-slate-200 p-2">
                  <div className="text-slate-500">T_rot 诊断结果</div>
                  <div className="font-mono font-semibold">
                    {n2Result.trot_diagnostic?.estimated_t_rot_K != null
                      ? `${n2Result.trot_diagnostic.estimated_t_rot_K.toFixed(1)} K`
                      : '未运行'}
                  </div>
                  {n2Result.trot_diagnostic?.relative_bias != null && (
                    <div>
                      偏差 {(n2Result.trot_diagnostic.relative_bias * 100).toFixed(2)}% | χ²_ν ={' '}
                      {n2Result.trot_diagnostic.reduced_statistic?.toFixed(2)}
                    </div>
                  )}
                </div>
              </div>

              {n2Result.trot_diagnostic && (
                <div className="rounded border border-sky-200 bg-sky-50 p-2 text-xs text-sky-900">
                  <strong>适用域提示：</strong>
                  {n2Result.trot_diagnostic.applicability_warning}
                </div>
              )}

              <SpectrumChart
                x={n2Result.wavelength_nm}
                physicalXAxis
                xLabel={`波长 (${n2Result.wavelength_medium.toUpperCase()}) / nm`}
                series={[
                  {
                    name: 'Hund case (b) 最小模型',
                    data: n2Result.case_b_radiance_W_m2_sr_m,
                    color: '#2563eb',
                  },
                  ...(n2Result.triplet_radiance_W_m2_sr_m
                    ? [
                        {
                          name: '独立 ³Π 三重态参考谱',
                          data: n2Result.triplet_radiance_W_m2_sr_m,
                          color: '#dc2626',
                        },
                      ]
                    : []),
                ]}
              />
            </div>
          )}
        </div>
      )}

      {subView === 'mixed' && (
        <div className="space-y-4 rounded-lg border border-slate-200 bg-white p-4">
          <div className="rounded border border-slate-200 bg-slate-50 p-2 text-xs text-slate-700">
            物理边界：仅执行<strong>光学薄独立给定布居光谱叠加</strong>（
            <code>independent_prescribed_populations_superposition</code>
            ），不含 Ar*→N₂(C³Π_u) 能量转移或自洽 Ar–N₂ 化学动力学。
          </div>
          <div className="flex flex-wrap items-end gap-3 text-sm">
            <label className="flex flex-col">
              <span className="text-xs text-slate-600">N₂ T_rot (K)</span>
              <input
                type="number"
                value={mixTrot}
                min={150}
                max={3000}
                step={50}
                onChange={(e) => setMixTrot(safeNumber(e.target.value, mixTrot))}
                className="w-28 rounded border border-slate-300 px-2 py-1"
              />
            </label>
            <label className="flex flex-col">
              <span className="text-xs text-slate-600">线宽 FWHM (nm)</span>
              <input
                type="number"
                value={mixFwhm}
                min={0.04}
                max={1.0}
                step={0.05}
                onChange={(e) => setMixFwhm(safeNumber(e.target.value, mixFwhm))}
                className="w-28 rounded border border-slate-300 px-2 py-1"
              />
            </label>
            <label className="flex items-center gap-1.5 text-xs">
              <input
                type="checkbox"
                checked={mixUseTriplet}
                onChange={(e) => setMixUseTriplet(e.target.checked)}
              />
              N₂ 使用精确 ³Π 三重态
            </label>
            <button
              type="button"
              disabled={busy}
              onClick={runMixed}
              className="rounded bg-blue-600 px-4 py-1.5 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-50"
            >
              {busy ? '计算中…' : '运行 Ar I + N₂ 混合谱'}
            </button>
          </div>

          {mixResult && (
            <div className="space-y-3">
              <SpectrumChart
                x={mixResult.wavelength_nm}
                physicalXAxis
                xLabel="波长 (AIR) / nm"
                series={[
                  { name: '合并出射谱 (Ar I + N₂)', data: mixResult.combined_radiance_W_m2_sr_m, color: '#0f172a' },
                  { name: 'Ar I 分量', data: mixResult.ar_i_radiance_W_m2_sr_m, color: '#2563eb' },
                  { name: 'N₂ SPS (0,1) 分量', data: mixResult.n2_sps_radiance_W_m2_sr_m, color: '#ea580c' },
                ]}
              />
              <div className="text-xs">
                <div className="font-semibold text-slate-700">混线审计（检出 {mixResult.blended_features.length} 项）</div>
                <table className="mt-1 w-full border-collapse text-left">
                  <thead>
                    <tr className="border-b border-slate-200 text-slate-500">
                      <th className="py-1 pr-3">Ar I 跃迁</th>
                      <th className="py-1 pr-3">Ar 波长 (nm)</th>
                      <th className="py-1 pr-3">邻近 N₂ 谱带</th>
                      <th className="py-1 pr-3">间距 (nm)</th>
                      <th className="py-1">中心串入比 N₂/Ar</th>
                    </tr>
                  </thead>
                  <tbody>
                    {mixResult.blended_features.map((f) => (
                      <tr key={f.ar_transition_id} className="border-b border-slate-100 font-mono">
                        <td className="py-1 pr-3">{f.ar_transition_id}</td>
                        <td className="py-1 pr-3">{f.ar_wavelength_nm.toFixed(3)}</td>
                        <td className="py-1 pr-3">{f.n2_band_id}</td>
                        <td className="py-1 pr-3">{f.separation_nm.toFixed(4)}</td>
                        <td className="py-1">
                          {f.n2_to_ar_center_ratio !== null
                            ? f.n2_to_ar_center_ratio.toFixed(3)
                            : 'N/A'}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </div>
      )}

      {subView === 'transient' && (
        <div className="space-y-4 rounded-lg border border-slate-200 bg-white p-4">
          <div className="flex flex-wrap items-end gap-3 text-sm">
            <label className="flex flex-col">
              <span className="text-xs text-slate-600">动力学模型</span>
              <select
                value={kineticsModel}
                onChange={(e) =>
                  setKineticsModel(
                    e.target.value as 'maxwellian_m2_cr' | 'eedf_steady_state_notice',
                  )
                }
                className="w-60 rounded border border-slate-300 px-2 py-1"
              >
                <option value="maxwellian_m2_cr">Maxwellian M2 15 态瞬态 CR</option>
                <option value="eedf_steady_state_notice">非 Maxwellian EEDF（未审核拒绝）</option>
              </select>
            </label>
            <label className="flex flex-col">
              <span className="text-xs text-slate-600">刚性求解器</span>
              <select
                value={odeMethod}
                onChange={(e) => setOdeMethod(e.target.value as 'Radau' | 'BDF')}
                className="w-60 rounded border border-slate-300 px-2 py-1"
              >
                <option value="Radau">Radau</option>
                <option value="BDF">BDF</option>
              </select>
            </label>
            <label className="flex flex-col">
              <span className="text-xs text-slate-600">脉宽 (μs)</span>
              <input
                type="number"
                value={pulseWidthUs}
                min={2}
                max={100}
                onChange={(e) => setPulseWidthUs(safeNumber(e.target.value, pulseWidthUs))}
                className="w-20 rounded border border-slate-300 px-2 py-1"
              />
            </label>
            <label className="flex flex-col">
              <span className="text-xs text-slate-600">峰值 T_e (eV)</span>
              <input
                type="number"
                value={peakTe}
                min={1.2}
                max={5.0}
                step={0.2}
                onChange={(e) => setPeakTe(safeNumber(e.target.value, peakTe))}
                className="w-20 rounded border border-slate-300 px-2 py-1"
              />
            </label>
            <label className="flex flex-col">
              <span className="text-xs text-slate-600">门控宽 (μs)</span>
              <input
                type="number"
                value={gateWidthUs}
                min={0.5}
                max={20}
                step={0.5}
                onChange={(e) => setGateWidthUs(safeNumber(e.target.value, gateWidthUs))}
                className="w-20 rounded border border-slate-300 px-2 py-1"
              />
            </label>
            <label className="flex flex-col">
              <span className="text-xs text-slate-600">时间箱数</span>
              <input
                type="number"
                value={binCount}
                min={4}
                max={40}
                onChange={(e) => setBinCount(Math.round(safeNumber(e.target.value, binCount)))}
                className="w-16 rounded border border-slate-300 px-2 py-1"
              />
            </label>
            <label className="flex flex-col">
              <span className="text-xs text-slate-600">触发抖动 σ (μs)</span>
              <input
                type="number"
                value={jitterUs}
                min={0}
                max={5}
                step={0.2}
                onChange={(e) => setJitterUs(safeNumber(e.target.value, jitterUs))}
                className="w-20 rounded border border-slate-300 px-2 py-1"
              />
            </label>
            <button
              type="button"
              disabled={busy}
              onClick={runTransient}
              className="rounded bg-blue-600 px-4 py-1.5 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-50"
            >
              {busy ? '积分中…' : '运行 HiPIMS 瞬态模拟'}
            </button>
          </div>

          {trResult && (
            <div className="space-y-4">
              <div className="rounded border border-slate-200 bg-slate-50 p-2 text-xs text-slate-700">
                <div>{trResult.scope_notice}</div>
                <div className="mt-1 font-mono text-[11px]">
                  守恒误差 {trResult.max_conservation_error.toExponential(2)} | QSS 最大滞后{' '}
                  {(trResult.max_excited_relative_lag * 100).toFixed(1)}%（t ={' '}
                  {trResult.peak_lag_time_us.toFixed(1)} μs）| 连续峰值计数率{' '}
                  {trResult.peak_instantaneous_rate_counts_s.toExponential(2)} s⁻¹ | 抖动尾部截断{' '}
                  {trResult.jitter_tail_probability.toExponential(2)} | 缺失物理：
                  {trResult.missing_physics.join(', ')}
                </div>
              </div>

              <div className="grid gap-4 lg:grid-cols-2">
                <div>
                  <div className="mb-1 text-xs font-semibold text-slate-700">
                    驱动波形 T_e(t) (eV)
                  </div>
                  <SpectrumChart
                    x={trResult.time_us}
                    physicalXAxis
                    xLabel="时间 / μs"
                    series={[{ name: 'T_e (eV)', data: trResult.drive_te_eV, color: '#dc2626' }]}
                  />
                </div>
                <div>
                  <div className="mb-1 text-xs font-semibold text-slate-700">
                    瞬态 4p 总布居 vs 瞬时 QSS (m⁻³)
                  </div>
                  <SpectrumChart
                    x={trResult.time_us}
                    physicalXAxis
                    xLabel="时间 / μs"
                    series={[
                      { name: '瞬态 4p 总布居', data: trResult.excited_4p_total_m3, color: '#2563eb' },
                      { name: '瞬时 QSS 4p', data: trResult.qss_excited_4p_total_m3, color: '#94a3b8' },
                    ]}
                  />
                </div>
              </div>

              <div>
                <div className="mb-2 text-xs font-semibold text-slate-700">
                  波长—时间二维 SR430 门控期望计数热图（点击谱线行查看时间箱曲线）
                </div>
                <div className="overflow-x-auto">
                  <table className="border-collapse text-[11px] font-mono">
                    <thead>
                      <tr>
                        <th className="pr-2 text-left text-slate-500">波长 (nm)</th>
                        {trResult.time_bin_centers_us.map((tBin, idx) => (
                          <th key={idx} className="px-1 text-center text-slate-500">
                            {tBin.toFixed(0)}
                          </th>
                        ))}
                      </tr>
                    </thead>
                    <tbody>
                      {trResult.setpoints_nm.map((wl, sIdx) => (
                        <tr
                          key={wl}
                          onClick={() => setSelectedLineIdx(sIdx)}
                          className={`cursor-pointer ${selectedLineIdx === sIdx ? 'ring-2 ring-blue-500' : ''}`}
                        >
                          <td className="pr-2 font-semibold text-slate-700">{wl.toFixed(2)}</td>
                          {trResult.expected_counts_2d[sIdx].map((cnt, bIdx) => (
                            <td
                              key={bIdx}
                              title={`λ=${wl.toFixed(2)} nm, t=${trResult.time_bin_centers_us[bIdx].toFixed(1)} μs, E[C]=${cnt.toFixed(1)}, jitterVar=${trResult.per_trigger_jitter_extra_var_2d[sIdx][bIdx].toFixed(1)}`}
                              style={{ backgroundColor: heatColor(cnt / maxHeat) }}
                              className="h-6 w-9 text-center text-[10px] text-white"
                            >
                              {cnt >= 1000 ? `${(cnt / 1000).toFixed(1)}k` : cnt.toFixed(0)}
                            </td>
                          ))}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>

              <div>
                <div className="mb-1 text-xs font-semibold text-slate-700">
                  选定谱线（{trResult.setpoints_nm[selectedLineIdx]?.toFixed(2)} nm）时间箱期望计数与逐触发抖动额外方差
                </div>
                <SpectrumChart
                  x={trResult.time_bin_centers_us}
                  physicalXAxis
                  xLabel="门控箱中心时间 / μs"
                  series={[
                    {
                      name: '期望计数 E[C]',
                      data: trResult.expected_counts_2d[selectedLineIdx] ?? [],
                      color: '#2563eb',
                    },
                    {
                      name: '抖动额外方差 Var_jitter',
                      data: trResult.per_trigger_jitter_extra_var_2d[selectedLineIdx] ?? [],
                      color: '#ea580c',
                    },
                  ]}
                />
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  )
}
