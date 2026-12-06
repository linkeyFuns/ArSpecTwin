import { useEffect, useState } from 'react'
import type {
  InstrumentPresetSummary,
  M1DefaultPlasmaAssumptions,
  M1SimulationRunResponse,
  M1SimulationValidateResponse,
  M1SimulatorCatalog,
  M1SimulatorStatus,
} from '../types'
import { SpectrumChart } from './SpectrumChart'
import { StepSpectrum } from './StepSpectrum'

interface InstrumentForm {
  model_id: string
  wavelength_min_nm: number
  wavelength_max_nm: number
  pixel_count: number
  ilsf_fwhm_nm: number
  ilsf_lorentz_fraction: number
  exposure_s: number
  conversion_counts_m2_sr_per_joule: number
  dark_rate_counts_s: number
  read_noise_std_counts: number
  full_well_counts: number
  adc_bits: number
  nonlinearity_curvature: number
}

function instrumentFromPreset(preset: InstrumentPresetSummary): InstrumentForm {
  return {
    model_id: preset.model_id,
    wavelength_min_nm: preset.wavelength_min_nm,
    wavelength_max_nm: preset.wavelength_max_nm,
    pixel_count: preset.pixel_count,
    ilsf_fwhm_nm: preset.ilsf_fwhm_nm[0] ?? 0.5,
    ilsf_lorentz_fraction: preset.ilsf_lorentz_fraction[0] ?? 0.0,
    exposure_s: preset.exposure_s,
    conversion_counts_m2_sr_per_joule: preset.conversion_counts_m2_sr_per_joule,
    dark_rate_counts_s: preset.dark_rate_counts_s,
    read_noise_std_counts: preset.read_noise_std_counts,
    full_well_counts: preset.full_well_counts,
    adc_bits: preset.adc_bits,
    nonlinearity_curvature: preset.nonlinearity_curvature,
  }
}

async function readError(res: Response): Promise<string> {
  try {
    const body = (await res.json()) as { detail?: unknown }
    if (typeof body.detail === 'string') return body.detail
    if (body.detail !== undefined) return JSON.stringify(body.detail)
  } catch {
    // Fall back to HTTP status when body is not JSON.
  }
  return `后端返回 ${res.status}`
}

export function M1Simulator() {
  const [status, setStatus] = useState<M1SimulatorStatus | null>(null)
  const [catalog, setCatalog] = useState<M1SimulatorCatalog | null>(null)
  const [presetId, setPresetId] = useState<string>('generic_silicon_oes_v1')
  const [instrument, setInstrument] = useState<InstrumentForm | null>(null)
  const [plasma, setPlasma] = useState<M1DefaultPlasmaAssumptions | null>(null)
  const [result, setResult] = useState<M1SimulationRunResponse | null>(null)
  const [validation, setValidation] = useState<M1SimulationValidateResponse | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let active = true
    const init = async () => {
      try {
        const statusRes = await fetch('/api/m1/simulator/status')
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
        const firstPreset = catalogData.instrument_presets[0]
        if (firstPreset) {
          setPresetId(firstPreset.preset_id)
          setInstrument(instrumentFromPreset(firstPreset))
        }
        setPlasma(catalogData.default_plasma)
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
    if (chosen) {
      setInstrument(instrumentFromPreset(chosen))
    }
  }

  const resetPreset = () => {
    const chosen = catalog?.instrument_presets.find((item) => item.preset_id === presetId)
    if (chosen) {
      setInstrument(instrumentFromPreset(chosen))
    }
  }

  const runSimulation = async () => {
    if (!instrument || !plasma) return
    setBusy(true)
    setError(null)
    setValidation(null)
    try {
      const res = await fetch('/api/m1/simulator/run', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          instrument_preset: presetId,
          instrument_overrides: instrument,
          ...plasma,
        }),
      })
      if (!res.ok) throw new Error(await readError(res))
      const data = (await res.json()) as M1SimulationRunResponse
      setResult(data)
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setBusy(false)
    }
  }

  const revalidateArtifact = async () => {
    if (!result) return
    setError(null)
    try {
      const res = await fetch(`/api/m1/simulator/runs/${result.run_id}/validate`, {
        method: 'POST',
      })
      if (!res.ok) throw new Error(await readError(res))
      setValidation((await res.json()) as M1SimulationValidateResponse)
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    }
  }

  if (error && !status) {
    return (
      <section className="rounded border border-red-200 bg-red-50 p-5 text-sm text-red-700">
        无法读取 M1 模拟状态：{error}
      </section>
    )
  }

  if (!status) {
    return <p className="text-sm text-slate-500">正在检查公开原子库与仪器配置…</p>
  }

  if (!status.available) {
    return (
      <section className="rounded border border-amber-300 bg-amber-50 p-5">
        <h2 className="text-base font-medium text-amber-900">M1 公开库模拟器不可用（blocked）</h2>
        <p className="mt-2 text-sm text-amber-800">{status.message ?? '缺少必需的本地公开库文件。'}</p>
        {status.missing.length > 0 && (
          <ul className="mt-3 list-disc space-y-1 pl-5 font-mono text-xs text-amber-900">
            {status.missing.map((item) => (
              <li key={item}>{item}</li>
            ))}
          </ul>
        )}
        <p className="mt-3 text-xs text-amber-700">
          数据边界：缺本地公开原子快照时不返回空曲线或假数据；真实实验数据接口（
          {status.experimental_intake_contract}）保持独立隔离。
        </p>
      </section>
    )
  }

  const setInstNum = (key: keyof Omit<InstrumentForm, 'model_id'>) => (
    e: React.ChangeEvent<HTMLInputElement>,
  ) => {
    if (!instrument) return
    setInstrument({ ...instrument, [key]: Number(e.target.value) })
  }

  const setPlasmaNum = (key: keyof Omit<M1DefaultPlasmaAssumptions, 'enable_grid_convergence'>) => (
    e: React.ChangeEvent<HTMLInputElement>,
  ) => {
    if (!plasma) return
    setPlasma({ ...plasma, [key]: Number(e.target.value) })
  }

  return (
    <div className="space-y-6">
      {catalog && (
        <section className="rounded border border-slate-200 bg-white p-5">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <h2 className="text-base font-semibold">M1 公开原子库与仪器数字孪生模拟器</h2>
              <p className="mt-1 text-xs text-slate-600">
                复用核心计算库 <code className="font-mono">build_m1_simulation_preview</code>
                （NIST 公开原子快照 + 通用阵列光谱仪模型），所有运行均产出哈希绑定产物并独立校验。
              </p>
            </div>
            <div className="flex flex-wrap gap-2 text-xs">
              <span className="rounded bg-amber-100 px-2 py-1 font-medium text-amber-900">
                simulation_assumption_only
              </span>
              <span className="rounded bg-slate-100 px-2 py-1 font-mono text-slate-700">
                实验接口保留：{status.experimental_intake_contract}
              </span>
            </div>
          </div>

          <div className="mt-4 grid grid-cols-1 gap-3 text-xs md:grid-cols-3">
            <div className="min-w-0 rounded bg-slate-50 p-3">
              <div className="text-slate-500">公开原子快照（{catalog.species}）</div>
              <div className="mt-1 break-all font-mono font-medium">{catalog.atomic_snapshot_id}</div>
              <div className="mt-1 text-slate-500">
                {catalog.level_count} 能级 · {catalog.transition_count} 跃迁 · 介质{' '}
                {catalog.wavelength_medium}
              </div>
              <div className="mt-1 truncate font-mono text-[11px] text-slate-400">
                {catalog.atomic_snapshot_sha256}
              </div>
            </div>

            <div className="min-w-0 rounded bg-slate-50 p-3">
              <div className="text-slate-500">谱线选择清单</div>
              <div className="mt-1 break-all font-mono font-medium">{catalog.line_selection_id}</div>
              <div className="mt-1 break-all text-slate-500">
                {catalog.selected_line_count} 条谱线 · 审查状态：{catalog.line_selection_review_status}
              </div>
              <div className="mt-1 truncate font-mono text-[11px] text-slate-400">
                {catalog.line_selection_sha256}
              </div>
            </div>

            <div className="min-w-0 rounded bg-slate-50 p-3">
              <div className="text-slate-500">科学边界提示</div>
              <div className="mt-1 text-slate-700">
                当前未接入真实实验数据；<code className="font-mono">T_exc</code>{' '}
                为有效激发温度（非电子温度）。未来实验数据与标定曲线将通过{' '}
                <code className="font-mono">{status.experimental_intake_contract}</code> 独立接入。
              </div>
            </div>
          </div>
        </section>
      )}

      {catalog && instrument && plasma && (
        <section className="rounded border border-slate-200 bg-white p-5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h3 className="text-sm font-semibold text-slate-900">1. 仪器参数配置（通用阵列模板，可随时替换为真实仪器参数）</h3>
              <p className="mt-0.5 text-xs text-slate-500">
                切换预设自动填充下方参数；直接修改表单即可覆盖预设并在运行目录留存本次 <code className="font-mono">instrument-config.yaml</code>。
              </p>
            </div>
            <div className="flex items-center gap-2">
              <select
                aria-label="仪器预设"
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
              <button
                type="button"
                onClick={resetPreset}
                className="rounded border border-slate-300 px-2.5 py-1.5 text-xs hover:bg-slate-50"
              >
                恢复预设值
              </button>
            </div>
          </div>

          <div className="mt-4 grid grid-cols-2 gap-3 md:grid-cols-4">
            <label className="flex flex-col gap-1 text-xs text-slate-700">
              <span>仪器模型 ID</span>
              <input
                type="text"
                value={instrument.model_id}
                onChange={(e) => setInstrument({ ...instrument, model_id: e.target.value })}
                className="rounded border border-slate-300 px-2 py-1 font-mono text-sm"
              />
            </label>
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
              <span>ILSF Lorentz 比例 (0–1)</span>
              <input
                type="number"
                step="0.05"
                value={instrument.ilsf_lorentz_fraction}
                onChange={setInstNum('ilsf_lorentz_fraction')}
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
              <span>转换系数 (counts·m²·sr/J)</span>
              <input
                type="number"
                step="1e7"
                value={instrument.conversion_counts_m2_sr_per_joule}
                onChange={setInstNum('conversion_counts_m2_sr_per_joule')}
                className="rounded border border-slate-300 px-2 py-1 font-mono text-sm"
              />
            </label>
            <label className="flex flex-col gap-1 text-xs text-slate-700">
              <span>暗电流计数率 / (counts/s)</span>
              <input
                type="number"
                step="0.1"
                value={instrument.dark_rate_counts_s}
                onChange={setInstNum('dark_rate_counts_s')}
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
              <span>ADC 位数</span>
              <input
                type="number"
                step="1"
                value={instrument.adc_bits}
                onChange={setInstNum('adc_bits')}
                className="rounded border border-slate-300 px-2 py-1 font-mono text-sm"
              />
            </label>
          </div>

          <h3 className="mt-6 text-sm font-semibold text-slate-900">
            2. M1 物理与数值网格假设（激发温度 ≠ 电子温度）
          </h3>
          <div className="mt-3 grid grid-cols-2 gap-3 md:grid-cols-4">
            <label className="flex flex-col gap-1 text-xs text-slate-700">
              <span>激发温度 T_exc / eV</span>
              <input
                type="number"
                step="0.1"
                value={plasma.excitation_temperature_eV}
                onChange={setPlasmaNum('excitation_temperature_eV')}
                className="rounded border border-slate-300 px-2 py-1 font-mono text-sm"
              />
            </label>
            <label className="flex flex-col gap-1 text-xs text-slate-700">
              <span>上能级总柱密度 / m⁻²</span>
              <input
                type="number"
                step="1e9"
                value={plasma.total_upper_column_density_m2}
                onChange={setPlasmaNum('total_upper_column_density_m2')}
                className="rounded border border-slate-300 px-2 py-1 font-mono text-sm"
              />
            </label>
            <label className="flex flex-col gap-1 text-xs text-slate-700">
              <span>本征 Gaussian σ / pm</span>
              <input
                type="number"
                step="1"
                value={plasma.intrinsic_gaussian_sigma_pm}
                onChange={setPlasmaNum('intrinsic_gaussian_sigma_pm')}
                className="rounded border border-slate-300 px-2 py-1 font-mono text-sm"
              />
            </label>
            <label className="flex flex-col gap-1 text-xs text-slate-700">
              <span>本征 Lorentz HWHM / pm</span>
              <input
                type="number"
                step="1"
                value={plasma.intrinsic_lorentz_hwhm_pm}
                onChange={setPlasmaNum('intrinsic_lorentz_hwhm_pm')}
                className="rounded border border-slate-300 px-2 py-1 font-mono text-sm"
              />
            </label>
            <label className="flex flex-col gap-1 text-xs text-slate-700">
              <span>显示波段下限 / nm</span>
              <input
                type="number"
                step="10"
                value={plasma.plot_wavelength_min_nm}
                onChange={setPlasmaNum('plot_wavelength_min_nm')}
                className="rounded border border-slate-300 px-2 py-1 font-mono text-sm"
              />
            </label>
            <label className="flex flex-col gap-1 text-xs text-slate-700">
              <span>显示波段上限 / nm</span>
              <input
                type="number"
                step="10"
                value={plasma.plot_wavelength_max_nm}
                onChange={setPlasmaNum('plot_wavelength_max_nm')}
                className="rounded border border-slate-300 px-2 py-1 font-mono text-sm"
              />
            </label>
            <label className="flex flex-col gap-1 text-xs text-slate-700">
              <span>源网格点数</span>
              <input
                type="number"
                step="5000"
                value={plasma.source_grid_points}
                onChange={setPlasmaNum('source_grid_points')}
                className="rounded border border-slate-300 px-2 py-1 font-mono text-sm"
              />
            </label>
            <label className="flex items-center gap-2 pt-5 text-xs text-slate-700">
              <input
                type="checkbox"
                checked={plasma.enable_grid_convergence}
                onChange={(e) =>
                  setPlasma({ ...plasma, enable_grid_convergence: e.target.checked })
                }
              />
              <span>启用源网格收敛核对（1e-3）</span>
            </label>
          </div>

          <div className="mt-5 flex flex-wrap items-center gap-3">
            <button
              type="button"
              onClick={runSimulation}
              disabled={busy}
              className="rounded bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-50"
            >
              {busy ? '正在运行 M1 正演与产物校验…' : '运行 M1 公开库正演模拟'}
            </button>
            {error && <span className="text-sm text-red-600">错误：{error}</span>}
          </div>
        </section>
      )}

      {result && (
        <section className="space-y-6 rounded border border-slate-200 bg-white p-5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h3 className="text-base font-semibold">
                模拟结果（run_id: <code className="font-mono">{result.run_id}</code>）
              </h3>
              <p className="text-xs text-amber-700">{result.excitation_temperature_note}</p>
            </div>
            <button
              type="button"
              onClick={revalidateArtifact}
              className="rounded border border-slate-300 px-3 py-1.5 text-xs font-medium hover:bg-slate-50"
            >
              重新核对产物哈希
            </button>
          </div>

          {validation && (
            <div className="rounded border border-emerald-200 bg-emerald-50 p-3 text-xs text-emerald-900">
              独立校验通过（{validation.status}）：{validation.selected_line_count} 条谱线 ·{' '}
              {validation.pixel_count} 像素 · manifest{' '}
              <code className="font-mono">{validation.manifest_sha256.slice(0, 22)}…</code>
            </div>
          )}

          <div className="grid grid-cols-2 gap-3 text-xs md:grid-cols-5">
            <div className="rounded bg-slate-50 p-3">
              <div className="text-slate-500">产物状态</div>
              <div className="mt-1 font-mono font-semibold text-emerald-700">{result.status}</div>
              <div className="text-slate-500">
                收敛：{result.grid_convergence ? result.grid_convergence.status : '未启用'}
              </div>
            </div>
            <div className="rounded bg-slate-50 p-3">
              <div className="text-slate-500">探测器峰值 / 满阱</div>
              <div className="mt-1 font-mono font-semibold">
                {result.peak_detector_counts.toFixed(1)} / {result.full_well_counts.toFixed(0)}
              </div>
              <div className="text-slate-500">饱和像素：{result.saturated_pixel_count}</div>
            </div>
            <div className="rounded bg-slate-50 p-3">
              <div className="text-slate-500">总积分线辐亮度</div>
              <div className="mt-1 font-mono font-semibold">
                {result.total_integrated_line_radiance_W_m2_sr.toExponential(3)}
              </div>
              <div className="text-slate-500">W·m⁻²·sr⁻¹（{result.selected_line_count} 线）</div>
            </div>
            <div className="rounded bg-slate-50 p-3">
              <div className="text-slate-500">ILSF 能量保留率</div>
              <div className="mt-1 font-mono font-semibold">
                {result.spectral_throughput_audit.ilsf_retained_fraction !== null
                  ? result.spectral_throughput_audit.ilsf_retained_fraction.toFixed(5)
                  : '—'}
              </div>
              <div className="text-slate-500">源网格：{result.source_grid_points} 点</div>
            </div>
            <div className="rounded bg-slate-50 p-3">
              <div className="text-slate-500">仪器模型</div>
              <div className="mt-1 truncate font-mono font-semibold">{result.instrument_model_id}</div>
              <div className="text-slate-500">{result.pixel_count} 像素（{result.wavelength_medium}）</div>
            </div>
          </div>

          <div className="space-y-4">
            <div>
              <h4 className="mb-2 text-sm font-medium text-slate-800">
                探测器像素计数谱（确定性数字化计数，{result.plot_wavelength_min_nm}–
                {result.plot_wavelength_max_nm} nm）
              </h4>
              <StepSpectrum
                centersNm={result.pixel_centers_nm}
                edgesNm={result.pixel_edges_nm}
                counts={result.detector_counts}
                boundsNm={[result.plot_wavelength_min_nm, result.plot_wavelength_max_nm]}
              />
            </div>

            <div>
              <h4 className="mb-2 text-sm font-medium text-slate-800">
                M1 本征线谱密度（W·m⁻²·sr⁻¹·nm⁻¹，仪器卷积前）
              </h4>
              <SpectrumChart
                x={result.intrinsic_wavelength_nm}
                series={[
                  {
                    name: '本征谱辐亮度密度',
                    data: result.intrinsic_spectral_density_W_m2_sr_nm,
                    color: '#2563eb',
                  },
                ]}
                xLabel={`${result.wavelength_medium} 波长 / nm`}
              />
            </div>
          </div>

          <div>
            <h4 className="mb-2 text-sm font-medium text-slate-800">
              选定 Ar I 谱线逐线积分辐亮度（来自 NIST 原子快照）
            </h4>
            <div className="overflow-x-auto">
              <table className="min-w-full border-collapse text-left text-xs">
                <thead>
                  <tr className="border-b border-slate-200 bg-slate-50 text-slate-600">
                    <th className="px-2 py-1.5">波长 / nm</th>
                    <th className="px-2 py-1.5">跃迁 ID</th>
                    <th className="px-2 py-1.5">上能级 → 下能级</th>
                    <th className="px-2 py-1.5">E_u / eV</th>
                    <th className="px-2 py-1.5">A_ul / s⁻¹</th>
                    <th className="px-2 py-1.5">积分辐亮度 / (W·m⁻²·sr⁻¹)</th>
                    <th className="px-2 py-1.5">相对份额</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 font-mono">
                  {result.lines.map((line) => (
                    <tr key={line.transition_id}>
                      <td className="px-2 py-1">{line.wavelength_nm.toFixed(4)}</td>
                      <td className="px-2 py-1">{line.transition_id}</td>
                      <td className="px-2 py-1">
                        {line.upper_level_id} → {line.lower_level_id}
                      </td>
                      <td className="px-2 py-1">{line.upper_energy_eV.toFixed(4)}</td>
                      <td className="px-2 py-1">{line.einstein_a_s.toExponential(3)}</td>
                      <td className="px-2 py-1">
                        {line.integrated_radiance_W_m2_sr.toExponential(4)}
                      </td>
                      <td className="px-2 py-1">
                        {(line.relative_radiance_fraction * 100).toFixed(2)}%
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            <div>
              <h4 className="mb-2 text-sm font-medium text-slate-800">上能级相对玻尔兹曼布居</h4>
              <div className="overflow-x-auto">
                <table className="min-w-full border-collapse text-left text-xs">
                  <thead>
                    <tr className="border-b border-slate-200 bg-slate-50 text-slate-600">
                      <th className="px-2 py-1.5">能级 ID</th>
                      <th className="px-2 py-1.5">能量 / eV</th>
                      <th className="px-2 py-1.5">简并度 g</th>
                      <th className="px-2 py-1.5">相对布居</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 font-mono">
                    {result.upper_levels.map((level) => (
                      <tr key={level.level_id}>
                        <td className="px-2 py-1">{level.level_id}</td>
                        <td className="px-2 py-1">{level.energy_eV.toFixed(4)}</td>
                        <td className="px-2 py-1">{level.degeneracy}</td>
                        <td className="px-2 py-1">{level.relative_population.toFixed(5)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>

            <div>
              <h4 className="mb-2 text-sm font-medium text-slate-800">可追溯产物与下载</h4>
              <div className="space-y-2 rounded bg-slate-50 p-3 text-xs">
                <div className="font-mono text-[11px] text-slate-600">
                  <div>manifest: {result.manifest_sha256}</div>
                  <div>arrays: {result.arrays_sha256}</div>
                  <div>instrument: {result.instrument_config_sha256}</div>
                </div>
                <div className="flex flex-wrap gap-2 pt-2">
                  {result.artifacts.map((name) => (
                    <a
                      key={name}
                      href={`/api/m1/simulator/runs/${result.run_id}/artifacts/${encodeURIComponent(name)}`}
                      className="rounded border border-slate-300 bg-white px-2.5 py-1 font-mono text-xs text-blue-700 hover:bg-blue-50"
                    >
                      {name}
                    </a>
                  ))}
                </div>
              </div>
            </div>
          </div>
        </section>
      )}
    </div>
  )
}
