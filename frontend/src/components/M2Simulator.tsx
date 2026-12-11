import { useEffect, useState } from 'react'
import type {
  InstrumentPresetSummary,
  M2DefaultConditions,
  M2SimulationRunResponse,
  M2SimulationValidateResponse,
  M2SimulatorCatalog,
  M2SimulatorStatus,
} from '../types'
import { M2EedfRates } from './M2EedfRates'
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

const ROLE_LABELS: Record<'ground' | '4s_metastable' | '4s_resonance' | '4p', string> = {
  ground: '基态',
  '4s_metastable': '4s 亚稳态',
  '4s_resonance': '4s 共振态',
  '4p': '4p 激发态',
}

export function M2Simulator() {
  const [status, setStatus] = useState<M2SimulatorStatus | null>(null)
  const [catalog, setCatalog] = useState<M2SimulatorCatalog | null>(null)
  const [presetId, setPresetId] = useState<string>('generic_silicon_oes_v1')
  const [instrument, setInstrument] = useState<InstrumentForm | null>(null)
  const [conditions, setConditions] = useState<M2DefaultConditions | null>(null)
  const [result, setResult] = useState<M2SimulationRunResponse | null>(null)
  const [validation, setValidation] = useState<M2SimulationValidateResponse | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let active = true
    const init = async () => {
      try {
        const statusRes = await fetch('/api/m2/simulator/status')
        if (!statusRes.ok) throw new Error(await readError(statusRes))
        const statusData = (await statusRes.json()) as M2SimulatorStatus
        if (!active) return
        setStatus(statusData)
        if (!statusData.available) return

        const catalogRes = await fetch('/api/m2/simulator/catalog')
        if (!catalogRes.ok) throw new Error(await readError(catalogRes))
        const catalogData = (await catalogRes.json()) as M2SimulatorCatalog
        if (!active) return
        setCatalog(catalogData)
        const firstPreset = catalogData.instrument_presets[0]
        if (firstPreset) {
          setPresetId(firstPreset.preset_id)
          setInstrument(instrumentFromPreset(firstPreset))
        }
        setConditions(catalogData.default_conditions)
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
    if (!instrument || !conditions) return
    setBusy(true)
    setError(null)
    setValidation(null)
    try {
      const res = await fetch('/api/m2/simulator/run', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          instrument_preset: presetId,
          instrument_overrides: instrument,
          ...conditions,
        }),
      })
      if (!res.ok) throw new Error(await readError(res))
      const data = (await res.json()) as M2SimulationRunResponse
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
      const res = await fetch(`/api/m2/simulator/runs/${result.run_id}/validate`, {
        method: 'POST',
      })
      if (!res.ok) throw new Error(await readError(res))
      setValidation((await res.json()) as M2SimulationValidateResponse)
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    }
  }

  if (error && !status) {
    return (
      <section className="rounded border border-red-200 bg-red-50 p-5 text-sm text-red-700">
        无法读取 M2 CR 模拟状态：{error}
      </section>
    )
  }

  if (!status) {
    return <p className="text-sm text-slate-500">正在检查公开 NIST / LXCat 截面库与仪器配置…</p>
  }

  if (!status.available) {
    return (
      <section className="rounded border border-amber-300 bg-amber-50 p-5">
        <h2 className="text-base font-medium text-amber-900">M2 CR 公开库模拟器不可用（blocked）</h2>
        <p className="mt-2 text-sm text-amber-800">
          {status.message ?? '缺少必需的本地公开截面/原子数据文件。'}
        </p>
        {status.missing.length > 0 && (
          <ul className="mt-3 list-disc space-y-1 pl-5 font-mono text-xs text-amber-900">
            {status.missing.map((item) => (
              <li key={item}>{item}</li>
            ))}
          </ul>
        )}
        <p className="mt-3 text-xs text-amber-700">
          数据边界：缺本地公开截面或哈希校验失败时不伪造速率或空曲线；真实实验数据接口（
          {status.experimental_intake_contract}）保持独立隔离。
        </p>
      </section>
    )
  }

  const setInstNum =
    (key: keyof Omit<InstrumentForm, 'model_id'>) => (e: React.ChangeEvent<HTMLInputElement>) => {
      if (!instrument) return
      setInstrument({ ...instrument, [key]: Number(e.target.value) })
    }

  const setCondNum =
    (key: keyof Omit<M2DefaultConditions, 'onset_policy'>) =>
    (e: React.ChangeEvent<HTMLInputElement>) => {
      if (!conditions) return
      setConditions({ ...conditions, [key]: Number(e.target.value) })
    }

  return (
    <div className="space-y-6">
      <M2EedfRates readError={readError} />
      {catalog && (
        <section className="rounded border border-slate-200 bg-white p-5">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <h2 className="text-base font-semibold">
                M2 约化碰撞–辐射（CR）公开库与仪器数字孪生模拟器
              </h2>
              <p className="mt-1 text-xs text-slate-600">
                复用核心计算库 15 态 {catalog.expected_active_process_count} 过程稳态 CR
                （NIST 29 线 + LXCat Puech 14 基态 + NGFSRDW 34 逐级 + 6 混合 + 2 VUV 共振），
                全部原始截面均经清单 SHA-256 核对。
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
              <div className="text-slate-500">原子与辐射覆盖（NIST）</div>
              <div className="mt-1 break-all font-mono font-medium">{catalog.atomic_snapshot_id}</div>
              <div className="mt-1 text-slate-500">
                {catalog.state_count} 态 · {catalog.optical_transition_count} 条 4p→4s 光学线 ·{' '}
                {catalog.resonance_branch_count} 条 VUV 共振线
              </div>
              <div className="mt-1 truncate font-mono text-[11px] text-slate-400">
                {catalog.atomic_snapshot_sha256}
              </div>
            </div>

            <div className="min-w-0 rounded bg-slate-50 p-3">
              <div className="text-slate-500">电子碰撞截面（LXCat Puech + NGFSRDW）</div>
              <div className="mt-1 font-mono font-medium">
                {catalog.ground_channel_count} 基态 · {catalog.stepwise_channel_count} 逐级 ·{' '}
                {catalog.mixing_channel_count} 混合
              </div>
              <div className="mt-1 text-slate-500">
                已绑定 {catalog.source_bindings.length} 份本地哈希来源文件（unreviewed / 禁止再分发）
              </div>
            </div>

            <div className="min-w-0 rounded bg-slate-50 p-3">
              <div className="text-slate-500">物理适用边界</div>
              <div className="mt-1 text-slate-700">{catalog.scientific_scope_note}</div>
            </div>
          </div>
        </section>
      )}

      {catalog && instrument && conditions && (
        <section className="rounded border border-slate-200 bg-white p-5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h3 className="text-sm font-semibold text-slate-900">
                1. 仪器参数配置（与 M1 共用同一套预设/覆盖契约）
              </h3>
              <p className="mt-0.5 text-xs text-slate-500">
                默认通用硅阵列 200–1100 nm；超出仪器波段的 4p→4s 谱线（如 1148.8 nm）仍保留在 29 线表中并标记波段外。
              </p>
            </div>
            <div className="flex items-center gap-2">
              <select
                aria-label="M2 仪器预设"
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
          </div>

          <h3 className="mt-6 text-sm font-semibold text-slate-900">
            2. M2 等离子体与约化 CR 条件（Maxwellian T_e，非 E/N 求解）
          </h3>
          <div className="mt-3 grid grid-cols-2 gap-3 md:grid-cols-4">
            <label className="flex flex-col gap-1 text-xs text-slate-700">
              <span>电子温度 T_e / eV (0.3–15)</span>
              <input
                type="number"
                step="0.1"
                value={conditions.electron_temperature_eV}
                onChange={setCondNum('electron_temperature_eV')}
                className="rounded border border-slate-300 px-2 py-1 font-mono text-sm"
              />
            </label>
            <label className="flex flex-col gap-1 text-xs text-slate-700">
              <span>电子密度 n_e / m⁻³</span>
              <input
                type="number"
                step="1e15"
                value={conditions.electron_density_m3}
                onChange={setCondNum('electron_density_m3')}
                className="rounded border border-slate-300 px-2 py-1 font-mono text-sm"
              />
            </label>
            <label className="flex flex-col gap-1 text-xs text-slate-700">
              <span>中性氩密度 n_Ar / m⁻³</span>
              <input
                type="number"
                step="1e20"
                value={conditions.neutral_argon_density_m3}
                onChange={setCondNum('neutral_argon_density_m3')}
                className="rounded border border-slate-300 px-2 py-1 font-mono text-sm"
              />
            </label>
            <label className="flex flex-col gap-1 text-xs text-slate-700">
              <span>视线光程 L / m</span>
              <input
                type="number"
                step="0.01"
                value={conditions.line_of_sight_m}
                onChange={setCondNum('line_of_sight_m')}
                className="rounded border border-slate-300 px-2 py-1 font-mono text-sm"
              />
            </label>
            <label className="flex flex-col gap-1 text-xs text-slate-700">
              <span>1s4 共振逃逸因子 β_1s4 (0–1)</span>
              <input
                type="number"
                step="0.01"
                value={conditions.beta_1s4}
                onChange={setCondNum('beta_1s4')}
                className="rounded border border-slate-300 px-2 py-1 font-mono text-sm"
              />
            </label>
            <label className="flex flex-col gap-1 text-xs text-slate-700">
              <span>1s2 共振逃逸因子 β_1s2 (0–1)</span>
              <input
                type="number"
                step="0.01"
                value={conditions.beta_1s2}
                onChange={setCondNum('beta_1s2')}
                className="rounded border border-slate-300 px-2 py-1 font-mono text-sm"
              />
            </label>
            <label className="flex flex-col gap-1 text-xs text-slate-700">
              <span>NGFSRDW 阈值策略</span>
              <select
                value={conditions.onset_policy}
                onChange={(e) =>
                  setConditions({
                    ...conditions,
                    onset_policy: e.target.value as 'zero_onset' | 'clipped_table',
                  })
                }
                className="rounded border border-slate-300 bg-white px-2 py-1.5 font-mono text-sm"
              >
                {catalog.onset_policies.map((policy) => (
                  <option key={policy} value={policy}>
                    {policy}
                  </option>
                ))}
              </select>
            </label>
            <label className="flex flex-col gap-1 text-xs text-slate-700">
              <span>本征 Gaussian σ / pm</span>
              <input
                type="number"
                step="1"
                value={conditions.intrinsic_gaussian_sigma_pm}
                onChange={setCondNum('intrinsic_gaussian_sigma_pm')}
                className="rounded border border-slate-300 px-2 py-1 font-mono text-sm"
              />
            </label>
            <label className="flex flex-col gap-1 text-xs text-slate-700">
              <span>本征 Lorentz HWHM / pm</span>
              <input
                type="number"
                step="1"
                value={conditions.intrinsic_lorentz_hwhm_pm}
                onChange={setCondNum('intrinsic_lorentz_hwhm_pm')}
                className="rounded border border-slate-300 px-2 py-1 font-mono text-sm"
              />
            </label>
            <label className="flex flex-col gap-1 text-xs text-slate-700">
              <span>显示波段下限 / nm</span>
              <input
                type="number"
                step="10"
                value={conditions.plot_wavelength_min_nm}
                onChange={setCondNum('plot_wavelength_min_nm')}
                className="rounded border border-slate-300 px-2 py-1 font-mono text-sm"
              />
            </label>
            <label className="flex flex-col gap-1 text-xs text-slate-700">
              <span>显示波段上限 / nm</span>
              <input
                type="number"
                step="10"
                value={conditions.plot_wavelength_max_nm}
                onChange={setCondNum('plot_wavelength_max_nm')}
                className="rounded border border-slate-300 px-2 py-1 font-mono text-sm"
              />
            </label>
            <label className="flex flex-col gap-1 text-xs text-slate-700">
              <span>源网格点数</span>
              <input
                type="number"
                step="5000"
                value={conditions.source_grid_points}
                onChange={setCondNum('source_grid_points')}
                className="rounded border border-slate-300 px-2 py-1 font-mono text-sm"
              />
            </label>
          </div>

          <div className="mt-5 flex flex-wrap items-center gap-3">
            <button
              type="button"
              onClick={runSimulation}
              disabled={busy}
              className="rounded bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-50"
            >
              {busy ? '正在积分截面、求解 15 态 CR 并仿真仪器…' : '运行 M2 CR 公开库正演模拟'}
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
                M2 CR 模拟结果（run_id: <code className="font-mono">{result.run_id}</code> · T_e ={' '}
                {result.electron_temperature_eV} eV · {result.onset_policy}）
              </h3>
              <p className="text-xs text-amber-700">{result.scientific_scope_note}</p>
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
              独立校验通过（{validation.status}）：{validation.state_count} 态 ·{' '}
              {validation.active_process_count} 过程 · {validation.optical_line_count} 线 ·{' '}
              {validation.pixel_count} 像素 · manifest{' '}
              <code className="font-mono">{validation.manifest_sha256.slice(0, 22)}…</code>
            </div>
          )}

          <div className="grid grid-cols-2 gap-3 text-xs md:grid-cols-5">
            <div className="rounded bg-slate-50 p-3">
              <div className="text-slate-500">CR 过程与秩</div>
              <div className="mt-1 font-mono font-semibold text-emerald-700">
                {result.solver.active_process_count} 过程 · rank {result.solver.matrix_rank}
              </div>
              <div className="text-slate-500">禁用过程：{result.solver.disabled_process_count}</div>
            </div>
            <div className="rounded bg-slate-50 p-3">
              <div className="text-slate-500">稳态相对残差</div>
              <div className="mt-1 font-mono font-semibold">
                {result.solver.relative_residual.toExponential(2)}
              </div>
              <div className="text-slate-500">
                cond: {result.solver.condition_number.toExponential(2)}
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
              <div className="text-slate-500">29 线总积分辐亮度</div>
              <div className="mt-1 font-mono font-semibold">
                {result.total_integrated_line_radiance_W_m2_sr.toExponential(3)}
              </div>
              <div className="text-slate-500">W·m⁻²·sr⁻¹</div>
            </div>
            <div className="rounded bg-slate-50 p-3">
              <div className="text-slate-500">ILSF 保留率</div>
              <div className="mt-1 font-mono font-semibold">
                {result.spectral_throughput_audit.ilsf_retained_fraction !== null
                  ? result.spectral_throughput_audit.ilsf_retained_fraction.toFixed(5)
                  : '—'}
              </div>
              <div className="text-slate-500">
                {result.pixel_count} px（{result.wavelength_medium}）
              </div>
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
                M2 29 线光学薄本征谱密度（W·m⁻²·sr⁻¹·nm⁻¹，仪器卷积前）
              </h4>
              <SpectrumChart
                x={result.intrinsic_wavelength_nm}
                series={[
                  {
                    name: 'CR 本征谱辐亮度密度',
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
              15 态稳态布居（Σn = {result.neutral_argon_density_m3.toExponential(2)} m⁻³）
            </h4>
            <div className="overflow-x-auto">
              <table className="min-w-full border-collapse text-left text-xs">
                <thead>
                  <tr className="border-b border-slate-200 bg-slate-50 text-slate-600">
                    <th className="px-2 py-1.5">类别</th>
                    <th className="px-2 py-1.5">能级描述</th>
                    <th className="px-2 py-1.5">能量 / eV</th>
                    <th className="px-2 py-1.5">g</th>
                    <th className="px-2 py-1.5">体密度 / m⁻³</th>
                    <th className="px-2 py-1.5">布居占比</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 font-mono">
                  {result.states.map((st) => (
                    <tr key={st.state_id}>
                      <td className="px-2 py-1 font-sans">{ROLE_LABELS[st.role]}</td>
                      <td className="px-2 py-1">{st.display_name}</td>
                      <td className="px-2 py-1">{st.energy_eV.toFixed(4)}</td>
                      <td className="px-2 py-1">{st.degeneracy}</td>
                      <td className="px-2 py-1">{st.density_m3.toExponential(4)}</td>
                      <td className="px-2 py-1">{st.fraction.toExponential(3)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          <div>
            <h4 className="mb-2 text-sm font-medium text-slate-800">
              29 条 Ar I 4p→4s 光学跃迁逐线积分辐亮度
            </h4>
            <div className="overflow-x-auto">
              <table className="min-w-full border-collapse text-left text-xs">
                <thead>
                  <tr className="border-b border-slate-200 bg-slate-50 text-slate-600">
                    <th className="px-2 py-1.5">波长 / nm</th>
                    <th className="px-2 py-1.5">波段内</th>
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
                      <td className="px-2 py-1 font-sans">
                        {line.in_detector_band ? '是' : '波段外'}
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
                    href={`/api/m2/simulator/runs/${result.run_id}/artifacts/${encodeURIComponent(name)}`}
                    className="rounded border border-slate-300 bg-white px-2.5 py-1 font-mono text-xs text-blue-700 hover:bg-blue-50"
                  >
                    {name}
                  </a>
                ))}
              </div>
            </div>
          </div>
        </section>
      )}
    </div>
  )
}
