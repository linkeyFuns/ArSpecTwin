import { useEffect, useState } from 'react'
import type {
  InstrumentPresetSummary,
  M1RecoverySimResponse,
  M1SimulatorCatalog,
  M1SimulatorStatus,
} from '../types'
import { SpectrumChart } from './SpectrumChart'

interface RecoveryInstrumentForm {
  model_id: string
  wavelength_min_nm: number
  wavelength_max_nm: number
  pixel_count: number
  ilsf_fwhm_nm: number
  exposure_s: number
  conversion_counts_m2_sr_per_joule: number
  dark_rate_counts_s: number
  read_noise_std_counts: number
  full_well_counts: number
  adc_bits: number
}

interface RecoveryForm {
  seed: number
  true_excitation_temperature_eV: number
  true_total_upper_column_density_m2: number
  true_intrinsic_gaussian_sigma_pm: number
  initial_excitation_temperature_eV: number
  initial_total_upper_column_density_m2: number
  initial_intrinsic_gaussian_sigma_pm: number
  fix_intrinsic_width: boolean
  max_evaluations: number
  plot_wavelength_min_nm: number
  plot_wavelength_max_nm: number
}

const DEFAULT_RECOVERY: RecoveryForm = {
  seed: 42,
  true_excitation_temperature_eV: 1.5,
  true_total_upper_column_density_m2: 1.0e10,
  true_intrinsic_gaussian_sigma_pm: 20.0,
  initial_excitation_temperature_eV: 1.2,
  initial_total_upper_column_density_m2: 0.7e10,
  initial_intrinsic_gaussian_sigma_pm: 30.0,
  fix_intrinsic_width: false,
  max_evaluations: 300,
  plot_wavelength_min_nm: 650.0,
  plot_wavelength_max_nm: 950.0,
}

function instrumentFromPreset(preset: InstrumentPresetSummary): RecoveryInstrumentForm {
  return {
    model_id: preset.model_id,
    wavelength_min_nm: preset.wavelength_min_nm,
    wavelength_max_nm: preset.wavelength_max_nm,
    pixel_count: preset.pixel_count,
    ilsf_fwhm_nm: preset.ilsf_fwhm_nm[0] ?? 0.5,
    exposure_s: preset.exposure_s,
    conversion_counts_m2_sr_per_joule: preset.conversion_counts_m2_sr_per_joule,
    dark_rate_counts_s: preset.dark_rate_counts_s,
    read_noise_std_counts: preset.read_noise_std_counts,
    full_well_counts: preset.full_well_counts,
    adc_bits: preset.adc_bits,
  }
}

async function readError(res: Response): Promise<string> {
  try {
    const body = (await res.json()) as { detail?: unknown }
    if (typeof body.detail === 'string') return body.detail
    if (body.detail !== undefined) return JSON.stringify(body.detail)
  } catch {
    // Fall back to HTTP status.
  }
  return `后端返回 ${res.status}`
}

export function M1RecoverySim() {
  const [status, setStatus] = useState<M1SimulatorStatus | null>(null)
  const [catalog, setCatalog] = useState<M1SimulatorCatalog | null>(null)
  const [presetId, setPresetId] = useState('generic_silicon_oes_v1')
  const [instrument, setInstrument] = useState<RecoveryInstrumentForm | null>(null)
  const [form, setForm] = useState<RecoveryForm>(DEFAULT_RECOVERY)
  const [result, setResult] = useState<M1RecoverySimResponse | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let active = true
    const init = async () => {
      try {
        const statusRes = await fetch('/api/m1/recovery-sim/status')
        if (!statusRes.ok) throw new Error(await readError(statusRes))
        const statusData = (await statusRes.json()) as M1SimulatorStatus
        if (!active) return
        setStatus(statusData)
        if (!statusData.available) return

        const catalogRes = await fetch('/api/m1/simulator/catalog')
        if (!catalogRes.ok) throw new Error(await readError(catalogRes))
        const catalogData = (await catalogRes.json()) as M1SimulatorCatalog
        if (!active) return
        setCatalog(catalogData)
        const first = catalogData.instrument_presets[0]
        if (first) {
          setPresetId(first.preset_id)
          setInstrument(instrumentFromPreset(first))
        }
      } catch (err) {
        if (!active) return
        setError(err instanceof Error ? err.message : String(err))
      }
    }
    void init()
    return () => {
      active = false
    }
  }, [])

  const onPresetChange = (nextId: string) => {
    setPresetId(nextId)
    const chosen = catalog?.instrument_presets.find((item) => item.preset_id === nextId)
    if (chosen) setInstrument(instrumentFromPreset(chosen))
  }

  const runRecovery = async () => {
    if (!instrument) return
    setBusy(true)
    setError(null)
    try {
      const res = await fetch('/api/m1/recovery-sim/run', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          instrument_preset: presetId,
          instrument_overrides: {
            ...instrument,
            ilsf_lorentz_fraction: 0.0,
            nonlinearity_curvature: 0.0,
          },
          ...form,
        }),
      })
      if (!res.ok) throw new Error(await readError(res))
      setResult((await res.json()) as M1RecoverySimResponse)
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setBusy(false)
    }
  }

  if (error && !status) {
    return (
      <section className="rounded border border-red-200 bg-red-50 p-5 text-sm text-red-700">
        无法读取模拟反演状态：{error}
      </section>
    )
  }

  if (!status) {
    return <p className="text-sm text-slate-500">正在检查公开原子库与仪器预设…</p>
  }

  if (!status.available) {
    return (
      <section className="rounded border border-amber-300 bg-amber-50 p-5">
        <h2 className="text-base font-medium text-amber-900">模拟反演与可辨识性不可用（blocked）</h2>
        <p className="mt-2 text-sm text-amber-800">{status.message ?? '缺少公开原子快照。'}</p>
        {status.missing.length > 0 && (
          <ul className="mt-3 list-disc space-y-1 pl-5 font-mono text-xs text-amber-900">
            {status.missing.map((item) => (
              <li key={item}>{item}</li>
            ))}
          </ul>
        )}
      </section>
    )
  }

  const setInstNum =
    (key: keyof Omit<RecoveryInstrumentForm, 'model_id'>) =>
    (e: React.ChangeEvent<HTMLInputElement>) => {
      if (!instrument) return
      setInstrument({ ...instrument, [key]: Number(e.target.value) })
    }

  const setFormNum =
    (key: keyof Omit<RecoveryForm, 'fix_intrinsic_width'>) =>
    (e: React.ChangeEvent<HTMLInputElement>) => {
      setForm({ ...form, [key]: Number(e.target.value) })
    }

  return (
    <div className="space-y-6">
      <section className="rounded border border-slate-200 bg-white p-5">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h2 className="text-base font-semibold">M1 含噪模拟反演与局部 Fisher 可辨识性演练</h2>
            <p className="mt-1 text-xs text-slate-600">
              按选定仪器参数生成随机探测器含噪观测（散粒 + 读出 + ADC 量化 + 饱和掩膜），
              复用 <code className="font-mono">fit_bounded_wls</code> 与{' '}
              <code className="font-mono">fisher_diagnostics</code> 评估参数可恢复性与局部不确定度。
            </p>
          </div>
          <span className="rounded bg-amber-100 px-2 py-1 text-xs font-medium text-amber-900">
            simulation_assumption_only · 非实验验证
          </span>
        </div>

        {catalog && instrument && (
          <>
            <div className="mt-4 flex flex-wrap items-center justify-between gap-2">
              <h3 className="text-sm font-semibold text-slate-900">
                1. 仪器假设参数（解析算子要求纯 Gaussian ILSF、平坦响应、零非线性）
              </h3>
              <select
                aria-label="反演仪器预设"
                value={presetId}
                onChange={(e) => onPresetChange(e.target.value)}
                className="rounded border border-slate-300 bg-white px-2.5 py-1.5 font-mono text-xs"
              >
                {catalog.instrument_presets.map((item) => (
                  <option key={item.preset_id} value={item.preset_id}>
                    {item.preset_id} ({item.wavelength_min_nm}-{item.wavelength_max_nm} nm ·{' '}
                    {item.pixel_count} px)
                  </option>
                ))}
              </select>
            </div>

            <div className="mt-3 grid grid-cols-2 gap-3 md:grid-cols-4">
              <label className="flex flex-col gap-1 text-xs text-slate-700">
                <span>波长下限 / nm</span>
                <input
                  type="number"
                  step="1"
                  value={instrument.wavelength_min_nm}
                  onChange={setInstNum('wavelength_min_nm')}
                  className="rounded border border-slate-300 px-2 py-1 font-mono text-sm"
                />
              </label>
              <label className="flex flex-col gap-1 text-xs text-slate-700">
                <span>波长上限 / nm</span>
                <input
                  type="number"
                  step="1"
                  value={instrument.wavelength_max_nm}
                  onChange={setInstNum('wavelength_max_nm')}
                  className="rounded border border-slate-300 px-2 py-1 font-mono text-sm"
                />
              </label>
              <label className="flex flex-col gap-1 text-xs text-slate-700">
                <span>像素数</span>
                <input
                  type="number"
                  step="64"
                  value={instrument.pixel_count}
                  onChange={setInstNum('pixel_count')}
                  className="rounded border border-slate-300 px-2 py-1 font-mono text-sm"
                />
              </label>
              <label className="flex flex-col gap-1 text-xs text-slate-700">
                <span>ILSF FWHM / nm</span>
                <input
                  type="number"
                  step="0.01"
                  value={instrument.ilsf_fwhm_nm}
                  onChange={setInstNum('ilsf_fwhm_nm')}
                  className="rounded border border-slate-300 px-2 py-1 font-mono text-sm"
                />
              </label>
              <label className="flex flex-col gap-1 text-xs text-slate-700">
                <span>曝光时间 / s</span>
                <input
                  type="number"
                  step="0.01"
                  value={instrument.exposure_s}
                  onChange={setInstNum('exposure_s')}
                  className="rounded border border-slate-300 px-2 py-1 font-mono text-sm"
                />
              </label>
              <label className="flex flex-col gap-1 text-xs text-slate-700">
                <span>读出噪声 σ / counts</span>
                <input
                  type="number"
                  step="0.5"
                  value={instrument.read_noise_std_counts}
                  onChange={setInstNum('read_noise_std_counts')}
                  className="rounded border border-slate-300 px-2 py-1 font-mono text-sm"
                />
              </label>
              <label className="flex flex-col gap-1 text-xs text-slate-700">
                <span>满阱容量 / counts</span>
                <input
                  type="number"
                  step="1000"
                  value={instrument.full_well_counts}
                  onChange={setInstNum('full_well_counts')}
                  className="rounded border border-slate-300 px-2 py-1 font-mono text-sm"
                />
              </label>
              <label className="flex flex-col gap-1 text-xs text-slate-700">
                <span>随机噪声种子 seed</span>
                <input
                  type="number"
                  step="1"
                  value={form.seed}
                  onChange={setFormNum('seed')}
                  className="rounded border border-slate-300 px-2 py-1 font-mono text-sm"
                />
              </label>
            </div>

            <h3 className="mt-5 text-sm font-semibold text-slate-900">
              2. 模拟真值与反演初值（激发温度 T_exc ≠ 电子温度 T_e）
            </h3>
            <div className="mt-3 grid grid-cols-2 gap-3 md:grid-cols-4">
              <label className="flex flex-col gap-1 text-xs text-slate-700">
                <span>真值 T_exc / eV</span>
                <input
                  type="number"
                  step="0.1"
                  value={form.true_excitation_temperature_eV}
                  onChange={setFormNum('true_excitation_temperature_eV')}
                  className="rounded border border-slate-300 px-2 py-1 font-mono text-sm"
                />
              </label>
              <label className="flex flex-col gap-1 text-xs text-slate-700">
                <span>真值柱密度 / m⁻²</span>
                <input
                  type="number"
                  step="1e9"
                  value={form.true_total_upper_column_density_m2}
                  onChange={setFormNum('true_total_upper_column_density_m2')}
                  className="rounded border border-slate-300 px-2 py-1 font-mono text-sm"
                />
              </label>
              <label className="flex flex-col gap-1 text-xs text-slate-700">
                <span>真值线宽 σ / pm</span>
                <input
                  type="number"
                  step="1"
                  value={form.true_intrinsic_gaussian_sigma_pm}
                  onChange={setFormNum('true_intrinsic_gaussian_sigma_pm')}
                  className="rounded border border-slate-300 px-2 py-1 font-mono text-sm"
                />
              </label>
              <label className="flex flex-col gap-1 text-xs text-slate-700">
                <span>最大函数评估数</span>
                <input
                  type="number"
                  step="50"
                  value={form.max_evaluations}
                  onChange={setFormNum('max_evaluations')}
                  className="rounded border border-slate-300 px-2 py-1 font-mono text-sm"
                />
              </label>
              <label className="flex flex-col gap-1 text-xs text-slate-700">
                <span>初值 T_exc / eV</span>
                <input
                  type="number"
                  step="0.1"
                  value={form.initial_excitation_temperature_eV}
                  onChange={setFormNum('initial_excitation_temperature_eV')}
                  className="rounded border border-slate-300 px-2 py-1 font-mono text-sm"
                />
              </label>
              <label className="flex flex-col gap-1 text-xs text-slate-700">
                <span>初值柱密度 / m⁻²</span>
                <input
                  type="number"
                  step="1e9"
                  value={form.initial_total_upper_column_density_m2}
                  onChange={setFormNum('initial_total_upper_column_density_m2')}
                  className="rounded border border-slate-300 px-2 py-1 font-mono text-sm"
                />
              </label>
              <label className="flex flex-col gap-1 text-xs text-slate-700">
                <span>初值线宽 σ / pm</span>
                <input
                  type="number"
                  step="1"
                  value={form.initial_intrinsic_gaussian_sigma_pm}
                  onChange={setFormNum('initial_intrinsic_gaussian_sigma_pm')}
                  disabled={form.fix_intrinsic_width}
                  className="rounded border border-slate-300 px-2 py-1 font-mono text-sm disabled:bg-slate-100"
                />
              </label>
              <label className="flex items-center gap-2 pt-5 text-xs text-slate-700">
                <input
                  type="checkbox"
                  checked={form.fix_intrinsic_width}
                  onChange={(e) => setForm({ ...form, fix_intrinsic_width: e.target.checked })}
                />
                <span>固定已知本征线宽（2 参数消融）</span>
              </label>
            </div>

            <div className="mt-5 flex flex-wrap items-center gap-3">
              <button
                type="button"
                onClick={runRecovery}
                disabled={busy}
                className="rounded bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-50"
              >
                {busy ? '正在生成含噪观测并执行反演…' : '运行含噪模拟反演 + Fisher 诊断'}
              </button>
              {error && <span className="text-sm text-red-600">错误：{error}</span>}
            </div>
          </>
        )}
      </section>

      {result && (
        <section className="space-y-6 rounded border border-slate-200 bg-white p-5">
          <div>
            <h3 className="text-base font-semibold">
              反演与局部可辨识性结果（{result.fit_status} · seed={result.seed}）
            </h3>
            <p className="text-xs text-amber-700">{result.scientific_scope_note}</p>
          </div>

          <div className="grid grid-cols-2 gap-3 text-xs md:grid-cols-5">
            <div className="rounded bg-slate-50 p-3">
              <div className="text-slate-500">拟合状态</div>
              <div
                className={`mt-1 font-mono font-semibold ${
                  result.fit_status === 'fitted' ? 'text-emerald-700' : 'text-red-700'
                }`}
              >
                {result.fit_status}
              </div>
              <div className="text-slate-500">评估次数：{result.evaluations}</div>
            </div>
            <div className="rounded bg-slate-50 p-3">
              <div className="text-slate-500">有效 / 饱和像素</div>
              <div className="mt-1 font-mono font-semibold">
                {result.usable_pixel_count} / {result.pixel_count}
              </div>
              <div className="text-slate-500">饱和像素：{result.saturated_pixel_count}</div>
            </div>
            <div className="rounded bg-slate-50 p-3">
              <div className="text-slate-500">Fisher 秩 / 条件数</div>
              <div className="mt-1 font-mono font-semibold">
                {result.fisher.numerical_rank} / {result.fisher.parameter_count}
              </div>
              <div className="text-slate-500">
                cond:{' '}
                {result.fisher.condition_number !== null
                  ? result.fisher.condition_number.toExponential(2)
                  : '∞'}
              </div>
            </div>
            <div className="rounded bg-slate-50 p-3">
              <div className="text-slate-500">预测 σ[ln(T_exc)]</div>
              <div className="mt-1 font-mono font-semibold">
                {result.fisher.sigma_ln_T_exc !== null
                  ? result.fisher.sigma_ln_T_exc.toFixed(4)
                  : '不可求逆'}
              </div>
              <div className="text-slate-500">
                参考警告 rule：{result.fisher.warning_rule_passed ? '通过' : '触发警告'}
              </div>
            </div>
            <div className="rounded bg-slate-50 p-3">
              <div className="text-slate-500">峰值计数 / 满阱</div>
              <div className="mt-1 font-mono font-semibold">
                {result.peak_observed_counts.toFixed(1)} / {result.full_well_counts.toFixed(0)}
              </div>
              <div className="text-slate-500">
                目标值：{result.objective !== null ? result.objective.toExponential(3) : '—'}
              </div>
            </div>
          </div>

          <div>
            <h4 className="mb-2 text-sm font-medium text-slate-800">参数恢复对照表</h4>
            <div className="overflow-x-auto">
              <table className="min-w-full border-collapse text-left text-xs">
                <thead>
                  <tr className="border-b border-slate-200 bg-slate-50 text-slate-600">
                    <th className="px-2 py-1.5">参数</th>
                    <th className="px-2 py-1.5">单位</th>
                    <th className="px-2 py-1.5">模拟真值</th>
                    <th className="px-2 py-1.5">初值</th>
                    <th className="px-2 py-1.5">恢复值</th>
                    <th className="px-2 py-1.5">相对误差</th>
                    <th className="px-2 py-1.5">Fisher σ(ln θ)</th>
                    <th className="px-2 py-1.5">触边</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 font-mono">
                  {result.parameters.map((row) => (
                    <tr key={row.name}>
                      <td className="px-2 py-1">{row.name}</td>
                      <td className="px-2 py-1">{row.unit}</td>
                      <td className="px-2 py-1">{row.true_value.toExponential(4)}</td>
                      <td className="px-2 py-1">{row.initial_value.toExponential(4)}</td>
                      <td className="px-2 py-1">
                        {row.recovered_value !== null ? row.recovered_value.toExponential(4) : '—'}
                      </td>
                      <td className="px-2 py-1">
                        {row.relative_error_pct !== null
                          ? `${row.relative_error_pct >= 0 ? '+' : ''}${row.relative_error_pct.toFixed(2)}%`
                          : '—'}
                      </td>
                      <td className="px-2 py-1">
                        {row.fisher_log_std !== null ? row.fisher_log_std.toFixed(4) : '—'}
                      </td>
                      <td className="px-2 py-1 font-sans">
                        {row.hit_bound ? (
                          <span className="text-red-600">命中边界</span>
                        ) : (
                          <span className="text-emerald-700">内点</span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p className="mt-2 text-xs text-slate-500">{result.fisher.warning_rule_note}</p>
          </div>

          {result.fisher.correlation_matrix && (
            <div>
              <h4 className="mb-2 text-sm font-medium text-slate-800">局部 Fisher 参数相关矩阵</h4>
              <div className="overflow-x-auto">
                <table className="w-full table-fixed border-collapse text-left font-mono text-xs">
                  <thead>
                    <tr className="border-b border-slate-200 bg-slate-50 text-slate-600">
                      <th className="break-all px-2 py-1">参数</th>
                      {result.fisher.parameter_names.map((name) => (
                        <th key={name} className="break-all px-2 py-1">
                          {name}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {result.fisher.correlation_matrix.map((row, rIdx) => (
                      <tr key={result.fisher.parameter_names[rIdx]}>
                        <td className="break-all px-2 py-1 text-slate-600">
                          {result.fisher.parameter_names[rIdx]}
                        </td>
                        {row.map((val, cIdx) => (
                          <td key={`${rIdx}-${cIdx}`} className="px-2 py-1">
                            {val.toFixed(4)}
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          <div>
            <h4 className="mb-2 text-sm font-medium text-slate-800">
              含噪观测计数 vs WLS 拟合计数（饱和/不可用像素断线，不插值）
            </h4>
            <SpectrumChart
              x={result.wavelength_nm}
              series={[
                { name: '含噪观测计数', data: result.observed_counts, color: '#64748b' },
                { name: 'WLS 拟合计数', data: result.fitted_counts, color: '#dc2626' },
              ]}
            />
            <p className="mt-1 text-xs text-slate-500">灰线 = 含噪模拟观测，红线 = WLS 拟合</p>
          </div>
        </section>
      )}
    </div>
  )
}
