import { useEffect, useState } from 'react'
import { requestJson } from '../api/client'
import {
  BroadbandDefaultAssumptionsDefaults,
  type ApiSchemas,
} from '../types/api.generated'
import { SpectrumChart } from './SpectrumChart'

type BroadbandArICatalog = ApiSchemas['BroadbandArICatalogResponse']
type BroadbandArIStatus = ApiSchemas['BroadbandArIStatusResponse']
type BroadbandArIRunResponse = ApiSchemas['BroadbandArIRunResponse']
type BroadbandArIValidateResponse = ApiSchemas['BroadbandArIValidateResponse']
type BroadbandBandPreset = ApiSchemas['BroadbandBandPreset']
type BroadbandDischargePreset = ApiSchemas['BroadbandDischargePreset']
type BroadbandDefaultAssumptions = Required<ApiSchemas['BroadbandDefaultAssumptions']>
type BroadbandBroadeningMode = BroadbandDefaultAssumptions['broadening_mode']
type BroadbandPhotonEnergyMode = BroadbandDefaultAssumptions['photon_energy_convention']
type BroadbandPopulationMode = BroadbandDefaultAssumptions['population_mode']
type BroadbandSelfAbsorptionMode = BroadbandDefaultAssumptions['self_absorption_mode']
type InstrumentPresetSummary = ApiSchemas['InstrumentPresetSummary']

interface InstrumentForm {
  model_id: string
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

function artifactUrl(runId: string, name: string): string {
  return `/api/broadband/ar-i/runs/${encodeURIComponent(runId)}/artifacts/${encodeURIComponent(name)}`
}

export function BroadbandArISimulator() {
  const [status, setStatus] = useState<BroadbandArIStatus | null>(null)
  const [catalog, setCatalog] = useState<BroadbandArICatalog | null>(null)
  const [plasma, setPlasma] = useState<BroadbandDefaultAssumptions | null>(null)
  const [activeDischargePreset, setActiveDischargePreset] = useState<string>('layer1_ar_i_default')
  const [presetId, setPresetId] = useState<string>('generic_silicon_oes_v1')
  const [instrument, setInstrument] = useState<InstrumentForm | null>(null)
  const [showInstrumentEditor, setShowInstrumentEditor] = useState(false)
  const [result, setResult] = useState<BroadbandArIRunResponse | null>(null)
  const [validation, setValidation] = useState<BroadbandArIValidateResponse | null>(null)
  const [speciesFilter, setSpeciesFilter] = useState<string>('ALL')
  const [familyFilter, setFamilyFilter] = useState<string>('ALL')
  const [lineLimit, setLineLimit] = useState<number>(20)
  const [running, setRunning] = useState(false)
  const [validating, setValidating] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let active = true
    ;(async () => {
      try {
        const st = await requestJson('GET /api/broadband/ar-i/status')
        if (!active) return
        setStatus(st)
        if (!st.available) return

        const cat = await requestJson('GET /api/broadband/ar-i/catalog')
        if (!active) return
        setCatalog(cat)
        const dcms = cat.discharge_presets.find((p) => p.preset_id === 'dcms_typical')
        if (dcms) {
          setPlasma({ ...BroadbandDefaultAssumptionsDefaults, ...dcms.assumptions })
          setActiveDischargePreset(dcms.preset_id)
        } else {
          setPlasma({ ...BroadbandDefaultAssumptionsDefaults, ...cat.defaults })
          setActiveDischargePreset('layer1_ar_i_default')
        }
        const chosen =
          cat.instrument_presets.find((p) => p.preset_id === cat.default_preset) ??
          cat.instrument_presets[0]
        if (chosen) {
          setPresetId(chosen.preset_id)
          setInstrument(instrumentFromPreset(chosen))
        }
      } catch (err) {
        if (active) setError(err instanceof Error ? err.message : String(err))
      }
    })()
    return () => {
      active = false
    }
  }, [])

  function selectPreset(nextId: string) {
    setPresetId(nextId)
    const found = catalog?.instrument_presets.find((p) => p.preset_id === nextId)
    if (found) setInstrument(instrumentFromPreset(found))
  }

  function applyBandPreset(preset: BroadbandBandPreset) {
    if (!plasma) return
    setPlasma({
      ...plasma,
      wavelength_min_nm: preset.wavelength_min_nm,
      wavelength_max_nm: preset.wavelength_max_nm,
    })
  }

  function applyDischargePreset(preset: BroadbandDischargePreset) {
    setPlasma({ ...BroadbandDefaultAssumptionsDefaults, ...preset.assumptions })
    setActiveDischargePreset(preset.preset_id)
  }

  async function runSimulation() {
    if (!plasma || !instrument) return
    setRunning(true)
    setError(null)
    setValidation(null)
    try {
      const data = await requestJson('POST /api/broadband/ar-i/run', {
        body: {
          ...plasma,
          instrument_preset: presetId,
          instrument_overrides: {
            model_id: instrument.model_id,
            wavelength_min_nm: plasma.wavelength_min_nm,
            wavelength_max_nm: plasma.wavelength_max_nm,
            pixel_count: instrument.pixel_count,
            ilsf_fwhm_nm: instrument.ilsf_fwhm_nm,
            ilsf_lorentz_fraction: instrument.ilsf_lorentz_fraction,
            exposure_s: instrument.exposure_s,
            conversion_counts_m2_sr_per_joule: instrument.conversion_counts_m2_sr_per_joule,
            dark_rate_counts_s: instrument.dark_rate_counts_s,
            read_noise_std_counts: instrument.read_noise_std_counts,
            full_well_counts: instrument.full_well_counts,
            adc_bits: instrument.adc_bits,
            nonlinearity_curvature: instrument.nonlinearity_curvature,
          },
        },
      })
      setResult(data)
      setSpeciesFilter('ALL')
      setFamilyFilter('ALL')
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setRunning(false)
    }
  }

  async function revalidateRun() {
    if (!result) return
    setValidating(true)
    setError(null)
    try {
      const data = await requestJson('POST /api/broadband/ar-i/runs/{run_id}/validate', {
        params: { run_id: result.run_id },
      })
      setValidation(data)
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setValidating(false)
    }
  }

  if (status && !status.available) {
    return (
      <div className="space-y-4">
        <div className="rounded border border-amber-300 bg-amber-50 p-4 text-sm text-amber-900">
          <div className="font-semibold">Ar I / Ar II 宽波段全光谱模拟器当前不可用（blocked）</div>
          <p className="mt-1">{status.message}</p>
          {!!status.missing?.length && (
            <ul className="mt-2 list-disc pl-5 font-mono text-xs">
              {status.missing.map((item) => (
                <li key={item}>{item}</li>
              ))}
            </ul>
          )}
        </div>
      </div>
    )
  }

  if (!status || !catalog || !plasma || !instrument) {
    return (
      <div className="rounded border border-slate-200 bg-white p-4 text-sm text-slate-600">
        {error ? `加载失败：${error}` : '正在校验本地 NIST Ar I / Ar II 公开数据与仪器模板…'}
      </div>
    )
  }

  const filteredLines = result
    ? result.lines.filter(
        (row) =>
          (speciesFilter === 'ALL' || row.species === speciesFilter) &&
          (familyFilter === 'ALL' || row.family === familyFilter),
      )
    : []
  const shownLines = filteredLines.slice(0, lineLimit)

  return (
    <div className="space-y-5">
      {/* Header & Scientific Scope */}
      <div className="rounded border border-slate-200 bg-white p-4">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="min-w-0">
            <h2 className="text-base font-semibold text-slate-900">
              Ar 放电光谱模拟 · Ar I / Ar II · 200–1100 nm
            </h2>
            <p className="mt-1 text-xs text-slate-600">
              基于已校验 SHA-256 的本地 NIST ASD v{catalog.source_version}（Ar I{' '}
              <span className="font-semibold text-slate-800">
                {catalog.total_transition_count} 线 / {catalog.level_count} 能级
              </span>
              {catalog.ar_ii_available ? (
                <>
                  {' '}
                  + Ar II{' '}
                  <span className="font-semibold text-slate-800">
                    {catalog.ar_ii_transition_count} 线 / {catalog.ar_ii_level_count} 能级
                  </span>
                </>
              ) : (
                ' · 本地未检出 Ar II 原始导出'
              )}
              ），支持 A1 物理展宽（多普勒 / 自然 / 范德瓦尔斯 / 半经验斯塔克）、A2
              均匀平板自吸收（含 4s 亚稳态覆盖）与 A3 Ar II 离子线 + 电子–离子连续谱。
            </p>
          </div>
          <span className="shrink-0 rounded bg-amber-100 px-2.5 py-1 font-mono text-xs text-amber-900">
            simulation_assumption_only · Layer 1/2
          </span>
        </div>

        <div className="mt-3 grid gap-2 text-xs text-slate-600 md:grid-cols-3">
          <div className="min-w-0 rounded bg-slate-50 p-2">
            <div className="text-slate-500">Ar I 原始导出 / SHA-256</div>
            <div className="break-all font-mono text-slate-800">{catalog.nist_raw_path}</div>
            <div className="break-all font-mono text-[11px] text-slate-500">
              {catalog.nist_raw_sha256.slice(0, 24)}…
            </div>
          </div>
          <div className="min-w-0 rounded bg-slate-50 p-2">
            <div className="text-slate-500">Ar II 原始导出 / 状态</div>
            <div className="break-all font-mono text-slate-800">
              {catalog.ar_ii_available ? catalog.ar_ii_raw_path : '未检出（blocked）'}
            </div>
            <div className="break-all font-mono text-[11px] text-slate-500">
              {catalog.ar_ii_raw_sha256 ? `${catalog.ar_ii_raw_sha256.slice(0, 24)}…` : '—'}
            </div>
          </div>
          <div className="min-w-0 rounded bg-slate-50 p-2">
            <div className="text-slate-500">审查状态 / 实验接口</div>
            <div className="break-all font-mono text-slate-800">
              {catalog.review_status} · EXP-AR-v1.0.0 独立保留
            </div>
          </div>
        </div>
      </div>

      {/* Discharge Presets Banner */}
      <div className="rounded border border-slate-200 bg-white p-4">
        <div className="mb-2 text-xs font-semibold text-slate-800">
          放电工况预设
        </div>
        <div className="grid gap-2 md:grid-cols-3">
          {catalog.discharge_presets.map((dp) => {
            const active = activeDischargePreset === dp.preset_id
            const missingIonSource = dp.requires_ar_ii && !catalog.ar_ii_available
            return (
              <button
                key={dp.preset_id}
                type="button"
                disabled={missingIonSource}
                onClick={() => applyDischargePreset(dp)}
                className={`rounded border p-2.5 text-left text-xs transition disabled:cursor-not-allowed disabled:opacity-60 ${
                  active
                    ? 'border-blue-600 bg-blue-50 text-blue-950'
                    : 'border-slate-200 bg-slate-50 text-slate-700 hover:bg-slate-100'
                }`}
              >
                <div className="font-semibold">{dp.label}</div>
                <div className="mt-1 text-[11px] text-slate-600">
                  {missingIonSource ? '混合谱模拟需要 Ar II 源表' : dp.description}
                </div>
              </button>
            )
          })}
        </div>
      </div>

      {/* Parameter Form */}
      <div className="grid gap-4 lg:grid-cols-2">
        {/* Plasma & Layer-2 Physics Card */}
        <div className="space-y-3 rounded border border-slate-200 bg-white p-4">
          <h3 className="text-sm font-semibold text-slate-900">1. 等离子体与层次 2 物理参数</h3>

          {/* Band Presets */}
          <div>
            <div className="mb-1 text-xs font-medium text-slate-600">波段快速预设</div>
            <div className="flex flex-wrap gap-1.5">
              {catalog.band_presets.map((bp) => {
                const active =
                  plasma.wavelength_min_nm === bp.wavelength_min_nm &&
                  plasma.wavelength_max_nm === bp.wavelength_max_nm
                return (
                  <button
                    key={bp.preset_id}
                    type="button"
                    onClick={() => applyBandPreset(bp)}
                    title={bp.description}
                    className={`rounded border px-2.5 py-1 text-xs ${
                      active
                        ? 'border-blue-600 bg-blue-50 font-semibold text-blue-700'
                        : 'border-slate-300 bg-white text-slate-700 hover:bg-slate-50'
                    }`}
                  >
                    {bp.label}
                  </button>
                )
              })}
            </div>
          </div>

          <div className="grid grid-cols-2 gap-3 text-xs">
            <label className="block">
              <span className="text-slate-600">起始波长 / nm</span>
              <input
                type="number"
                step="10"
                min={190}
                max={1099}
                value={plasma.wavelength_min_nm}
                onChange={(e) =>
                  setPlasma({ ...plasma, wavelength_min_nm: Number(e.target.value) })
                }
                className="mt-1 w-full rounded border border-slate-300 px-2 py-1"
              />
            </label>
            <label className="block">
              <span className="text-slate-600">截止波长 / nm</span>
              <input
                type="number"
                step="10"
                min={201}
                max={1150}
                value={plasma.wavelength_max_nm}
                onChange={(e) =>
                  setPlasma({ ...plasma, wavelength_max_nm: Number(e.target.value) })
                }
                className="mt-1 w-full rounded border border-slate-300 px-2 py-1"
              />
            </label>

            <label className="block">
              <span className="text-slate-600">Ar I 有效激发温度 T_exc / eV</span>
              <input
                type="number"
                step="0.05"
                min={0.15}
                max={10}
                value={plasma.excitation_temperature_eV}
                onChange={(e) =>
                  setPlasma({ ...plasma, excitation_temperature_eV: Number(e.target.value) })
                }
                className="mt-1 w-full rounded border border-slate-300 px-2 py-1"
              />
            </label>

            <label className="block">
              <span className="text-slate-600">粒子布居参数化</span>
              <select
                value={plasma.population_mode}
                onChange={(e) =>
                  setPlasma({
                    ...plasma,
                    population_mode: e.target.value as BroadbandPopulationMode,
                  })
                }
                className="mt-1 w-full rounded border border-slate-300 px-2 py-1"
              >
                <option value="boltzmann_neutral_gas">中性 Ar 密度 n_Ar + 光程 L（截断 Z）</option>
                <option value="boltzmann_upper_column">直接指定上能级总柱密度 N_upper</option>
              </select>
            </label>

            {plasma.population_mode === 'boltzmann_neutral_gas' ? (
              <>
                <label className="block">
                  <span className="text-slate-600">中性 Ar 密度 n_Ar / m⁻³</span>
                  <input
                    type="number"
                    step="1e19"
                    value={plasma.neutral_argon_density_m3}
                    onChange={(e) =>
                      setPlasma({ ...plasma, neutral_argon_density_m3: Number(e.target.value) })
                    }
                    className="mt-1 w-full rounded border border-slate-300 px-2 py-1"
                  />
                </label>
                <label className="block">
                  <span className="text-slate-600">视线光程 L / m</span>
                  <input
                    type="number"
                    step="0.01"
                    min={0.0001}
                    value={plasma.line_of_sight_m}
                    onChange={(e) =>
                      setPlasma({ ...plasma, line_of_sight_m: Number(e.target.value) })
                    }
                    className="mt-1 w-full rounded border border-slate-300 px-2 py-1"
                  />
                </label>
              </>
            ) : (
              <label className="col-span-2 block">
                <span className="text-slate-600">上能级总柱密度 N_upper / m⁻²</span>
                <input
                  type="number"
                  step="1e11"
                  value={plasma.total_upper_column_density_m2}
                  onChange={(e) =>
                    setPlasma({
                      ...plasma,
                      total_upper_column_density_m2: Number(e.target.value),
                    })
                  }
                  className="mt-1 w-full rounded border border-slate-300 px-2 py-1"
                />
              </label>
            )}

            {/* Stage A1 Broadening */}
            <label className="block">
              <span className="text-slate-600">A1 本征展宽模式</span>
              <select
                value={plasma.broadening_mode}
                onChange={(e) =>
                  setPlasma({
                    ...plasma,
                    broadening_mode: e.target.value as BroadbandBroadeningMode,
                  })
                }
                className="mt-1 w-full rounded border border-slate-300 px-2 py-1"
              >
                <option value="physical_plasma">
                  A1 物理展宽（多普勒 + 自然 + vdW + 斯塔克）
                </option>
                <option value="doppler_gas_temperature">仅气体温度 T_g 热多普勒展宽</option>
                <option value="manual">手动统一 Gaussian σ / Lorentz γ</option>
              </select>
            </label>

            {plasma.broadening_mode !== 'manual' ? (
              <label className="block">
                <span className="text-slate-600">气体温度 T_g / K</span>
                <input
                  type="number"
                  step="50"
                  min={100}
                  max={20000}
                  value={plasma.gas_temperature_K}
                  onChange={(e) =>
                    setPlasma({ ...plasma, gas_temperature_K: Number(e.target.value) })
                  }
                  className="mt-1 w-full rounded border border-slate-300 px-2 py-1"
                />
              </label>
            ) : (
              <label className="block">
                <span className="text-slate-600">Gaussian σ / pm</span>
                <input
                  type="number"
                  step="1"
                  min={0}
                  max={500}
                  value={plasma.intrinsic_gaussian_sigma_pm}
                  onChange={(e) =>
                    setPlasma({
                      ...plasma,
                      intrinsic_gaussian_sigma_pm: Number(e.target.value),
                    })
                  }
                  className="mt-1 w-full rounded border border-slate-300 px-2 py-1"
                />
              </label>
            )}

            {(plasma.broadening_mode === 'physical_plasma' || plasma.include_continuum) && (
              <>
                <label className="block">
                  <span className="text-slate-600">电子密度 n_e / m⁻³</span>
                  <input
                    type="number"
                    step="1e17"
                    min={0}
                    value={plasma.electron_density_m3}
                    onChange={(e) =>
                      setPlasma({ ...plasma, electron_density_m3: Number(e.target.value) })
                    }
                    className="mt-1 w-full rounded border border-slate-300 px-2 py-1"
                  />
                </label>
                <label className="block">
                  <span className="text-slate-600">电子温度 T_e / eV</span>
                  <input
                    type="number"
                    step="0.2"
                    min={0.2}
                    max={25}
                    value={plasma.electron_temperature_eV}
                    onChange={(e) =>
                      setPlasma({ ...plasma, electron_temperature_eV: Number(e.target.value) })
                    }
                    className="mt-1 w-full rounded border border-slate-300 px-2 py-1"
                  />
                </label>
              </>
            )}

            {/* Stage A2 Self-Absorption */}
            <label className="block">
              <span className="text-slate-600">A2 均匀平板自吸收 τ(λ)</span>
              <select
                value={plasma.self_absorption_mode}
                onChange={(e) =>
                  setPlasma({
                    ...plasma,
                    self_absorption_mode: e.target.value as BroadbandSelfAbsorptionMode,
                  })
                }
                className="mt-1 w-full rounded border border-slate-300 px-2 py-1"
              >
                <option value="none">关闭（光学薄极限）</option>
                <option value="explicit_4s_metastable_override">
                  磁控溅射 4s 亚稳态密度覆盖（推荐）
                </option>
                <option value="boltzmann_lower_levels">玻尔兹曼下能级密度</option>
              </select>
            </label>

            {plasma.self_absorption_mode === 'explicit_4s_metastable_override' ? (
              <label className="block">
                <span className="text-slate-600">Ar I 4s 亚稳态总密度 n_4s / m⁻³</span>
                <input
                  type="number"
                  step="1e16"
                  min={0}
                  value={plasma.metastable_4s_density_m3}
                  onChange={(e) =>
                    setPlasma({ ...plasma, metastable_4s_density_m3: Number(e.target.value) })
                  }
                  className="mt-1 w-full rounded border border-slate-300 px-2 py-1"
                />
              </label>
            ) : (
              <label className="block">
                <span className="text-slate-600">附加 Lorentz HWHM γ / pm</span>
                <input
                  type="number"
                  step="1"
                  min={0}
                  max={500}
                  value={plasma.intrinsic_lorentz_hwhm_pm}
                  onChange={(e) =>
                    setPlasma({ ...plasma, intrinsic_lorentz_hwhm_pm: Number(e.target.value) })
                  }
                  className="mt-1 w-full rounded border border-slate-300 px-2 py-1"
                />
              </label>
            )}
          </div>

          {/* Stage A3 Ar II & Continuum Controls */}
          <div className="space-y-2 rounded border border-slate-200 bg-slate-50 p-3 text-xs">
            <div className="font-semibold text-slate-800">A3 Ar II 离子线与电子–离子连续谱</div>
            <div className="flex flex-wrap items-center gap-4">
              <label className="flex items-center gap-1.5">
                <input
                  type="checkbox"
                  disabled={!catalog.ar_ii_available}
                  checked={plasma.include_ar_ii}
                  onChange={(e) => setPlasma({ ...plasma, include_ar_ii: e.target.checked })}
                />
                <span>
                  包含 NIST Ar II 离子线（
                  {catalog.ar_ii_available ? `${catalog.ar_ii_transition_count} 条` : '缺原始文件'}
                  ）
                </span>
              </label>
              <label className="flex items-center gap-1.5">
                <input
                  type="checkbox"
                  checked={plasma.include_continuum}
                  onChange={(e) => setPlasma({ ...plasma, include_continuum: e.target.checked })}
                />
                <span>包含自由–自由 + 自由–束缚连续谱</span>
              </label>
            </div>
            {plasma.include_ar_ii && (
              <div className="grid grid-cols-2 gap-3 pt-1">
                <label className="block">
                  <span className="text-slate-600">Ar⁺ 离子占比 n_Ar⁺ / n_Ar</span>
                  <input
                    type="number"
                    step="0.005"
                    min={1e-6}
                    max={10}
                    value={plasma.ar_ii_ion_fraction}
                    onChange={(e) =>
                      setPlasma({ ...plasma, ar_ii_ion_fraction: Number(e.target.value) })
                    }
                    className="mt-1 w-full rounded border border-slate-300 bg-white px-2 py-1"
                  />
                </label>
                <label className="block">
                  <span className="text-slate-600">Ar II 有效激发温度 T_exc,II / eV</span>
                  <input
                    type="number"
                    step="0.1"
                    min={0.3}
                    max={15}
                    value={plasma.ar_ii_excitation_temperature_eV}
                    onChange={(e) =>
                      setPlasma({
                        ...plasma,
                        ar_ii_excitation_temperature_eV: Number(e.target.value),
                      })
                    }
                    className="mt-1 w-full rounded border border-slate-300 bg-white px-2 py-1"
                  />
                </label>
              </div>
            )}
            {plasma.include_continuum && (
              <div className="grid grid-cols-2 gap-3 pt-1">
                <label className="block">
                  <span className="text-slate-600">自由–自由 Gaunt 因子 g_ff</span>
                  <input
                    type="number"
                    step="0.1"
                    min={0}
                    max={10}
                    value={plasma.continuum_gaunt_ff}
                    onChange={(e) =>
                      setPlasma({ ...plasma, continuum_gaunt_ff: Number(e.target.value) })
                    }
                    className="mt-1 w-full rounded border border-slate-300 bg-white px-2 py-1"
                  />
                </label>
                <label className="block">
                  <span className="text-slate-600">自由–束缚 Biberman ξ_fb</span>
                  <input
                    type="number"
                    step="0.1"
                    min={0}
                    max={10}
                    value={plasma.continuum_biberman_xi_fb}
                    onChange={(e) =>
                      setPlasma({ ...plasma, continuum_biberman_xi_fb: Number(e.target.value) })
                    }
                    className="mt-1 w-full rounded border border-slate-300 bg-white px-2 py-1"
                  />
                </label>
              </div>
            )}
          </div>

          <div className="grid grid-cols-2 gap-3 text-xs">
            <label className="block">
              <span className="text-slate-600">光子能量约定</span>
              <select
                value={plasma.photon_energy_convention}
                onChange={(e) =>
                  setPlasma({
                    ...plasma,
                    photon_energy_convention: e.target.value as BroadbandPhotonEnergyMode,
                  })
                }
                className="mt-1 w-full rounded border border-slate-300 px-2 py-1"
              >
                <option value="hc_over_tabulated_wavelength">表列波长 hc/λ（历史兼容）</option>
                <option value="level_energy_difference">上下能级差 ΔE = E_k − E_i</option>
              </select>
            </label>
            <div className="flex flex-col justify-end gap-1.5 text-slate-700">
              <label className="flex items-center gap-1.5">
                <input
                  type="checkbox"
                  checked={plasma.require_observed_wavelength}
                  onChange={(e) =>
                    setPlasma({ ...plasma, require_observed_wavelength: e.target.checked })
                  }
                />
                仅使用 NIST 实测波长线
              </label>
              <label className="flex items-center gap-1.5">
                <input
                  type="checkbox"
                  checked={plasma.include_detector_noise}
                  onChange={(e) =>
                    setPlasma({ ...plasma, include_detector_noise: e.target.checked })
                  }
                />
                叠加探测器散粒+读出噪声
              </label>
            </div>
          </div>
        </div>

        {/* Instrument Parameters Card */}
        <div className="space-y-3 rounded border border-slate-200 bg-white p-4">
          <div className="flex items-center justify-between gap-2">
            <h3 className="text-sm font-semibold text-slate-900">
              2. 通用光谱仪参数（可配置假设）
            </h3>
            <button
              type="button"
              onClick={() => setShowInstrumentEditor((v) => !v)}
              className="text-xs text-blue-600 hover:underline"
            >
              {showInstrumentEditor ? '收起高级参数' : '展开全部仪器参数'}
            </button>
          </div>

          <div className="grid grid-cols-2 gap-3 text-xs">
            <label className="col-span-2 block">
              <span className="text-slate-600">通用光谱仪模板（configs/instruments/*.yaml）</span>
              <select
                value={presetId}
                onChange={(e) => selectPreset(e.target.value)}
                className="mt-1 w-full rounded border border-slate-300 px-2 py-1"
              >
                {catalog.instrument_presets.map((p) => (
                  <option key={p.preset_id} value={p.preset_id}>
                    {p.preset_id} ({p.wavelength_min_nm}–{p.wavelength_max_nm} nm, {p.pixel_count}{' '}
                    px, FWHM {p.ilsf_fwhm_nm[0]} nm)
                  </option>
                ))}
              </select>
            </label>

            <label className="block">
              <span className="text-slate-600">像素数</span>
              <input
                type="number"
                min={64}
                max={16384}
                step={256}
                value={instrument.pixel_count}
                onChange={(e) =>
                  setInstrument({ ...instrument, pixel_count: Number(e.target.value) })
                }
                className="mt-1 w-full rounded border border-slate-300 px-2 py-1"
              />
            </label>

            <label className="block">
              <span className="text-slate-600">仪器线型 ILSF FWHM / nm</span>
              <input
                type="number"
                min={0.01}
                max={10}
                step={0.05}
                value={instrument.ilsf_fwhm_nm}
                onChange={(e) =>
                  setInstrument({ ...instrument, ilsf_fwhm_nm: Number(e.target.value) })
                }
                className="mt-1 w-full rounded border border-slate-300 px-2 py-1"
              />
            </label>

            <label className="block">
              <span className="text-slate-600">曝光时间 / s</span>
              <input
                type="number"
                min={1e-6}
                step={0.01}
                value={instrument.exposure_s}
                onChange={(e) =>
                  setInstrument({ ...instrument, exposure_s: Number(e.target.value) })
                }
                className="mt-1 w-full rounded border border-slate-300 px-2 py-1"
              />
            </label>

            <label className="block">
              <span className="text-slate-600">满井计数 / counts</span>
              <input
                type="number"
                min={100}
                step={1000}
                value={instrument.full_well_counts}
                onChange={(e) =>
                  setInstrument({ ...instrument, full_well_counts: Number(e.target.value) })
                }
                className="mt-1 w-full rounded border border-slate-300 px-2 py-1"
              />
            </label>

            {showInstrumentEditor && (
              <>
                <label className="block">
                  <span className="text-slate-600">ILSF Lorentz 占比</span>
                  <input
                    type="number"
                    min={0}
                    max={1}
                    step={0.05}
                    value={instrument.ilsf_lorentz_fraction}
                    onChange={(e) =>
                      setInstrument({
                        ...instrument,
                        ilsf_lorentz_fraction: Number(e.target.value),
                      })
                    }
                    className="mt-1 w-full rounded border border-slate-300 px-2 py-1"
                  />
                </label>
                <label className="block">
                  <span className="text-slate-600">转换系数 / counts·m²·sr·J⁻¹</span>
                  <input
                    type="number"
                    step={1e7}
                    value={instrument.conversion_counts_m2_sr_per_joule}
                    onChange={(e) =>
                      setInstrument({
                        ...instrument,
                        conversion_counts_m2_sr_per_joule: Number(e.target.value),
                      })
                    }
                    className="mt-1 w-full rounded border border-slate-300 px-2 py-1"
                  />
                </label>
                <label className="block">
                  <span className="text-slate-600">暗计数率 / counts·s⁻¹</span>
                  <input
                    type="number"
                    min={0}
                    step={0.1}
                    value={instrument.dark_rate_counts_s}
                    onChange={(e) =>
                      setInstrument({ ...instrument, dark_rate_counts_s: Number(e.target.value) })
                    }
                    className="mt-1 w-full rounded border border-slate-300 px-2 py-1"
                  />
                </label>
                <label className="block">
                  <span className="text-slate-600">读出噪声标准差 / counts</span>
                  <input
                    type="number"
                    min={0}
                    step={0.5}
                    value={instrument.read_noise_std_counts}
                    onChange={(e) =>
                      setInstrument({
                        ...instrument,
                        read_noise_std_counts: Number(e.target.value),
                      })
                    }
                    className="mt-1 w-full rounded border border-slate-300 px-2 py-1"
                  />
                </label>
                <label className="block">
                  <span className="text-slate-600">ADC 位深 / bits</span>
                  <input
                    type="number"
                    min={8}
                    max={24}
                    value={instrument.adc_bits}
                    onChange={(e) =>
                      setInstrument({ ...instrument, adc_bits: Number(e.target.value) })
                    }
                    className="mt-1 w-full rounded border border-slate-300 px-2 py-1"
                  />
                </label>
                <label className="block">
                  <span className="text-slate-600">非线性曲率</span>
                  <input
                    type="number"
                    min={-0.5}
                    max={0.5}
                    step={0.01}
                    value={instrument.nonlinearity_curvature}
                    onChange={(e) =>
                      setInstrument({
                        ...instrument,
                        nonlinearity_curvature: Number(e.target.value),
                      })
                    }
                    className="mt-1 w-full rounded border border-slate-300 px-2 py-1"
                  />
                </label>
              </>
            )}
          </div>

          <div className="flex flex-wrap items-center gap-3 pt-2">
            <button
              type="button"
              disabled={running}
              onClick={() => void runSimulation()}
              className="rounded bg-blue-600 px-4 py-1.5 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-50"
            >
              {running ? '正在计算全光谱…' : '生成宽波段全光谱'}
            </button>
            {result && (
              <button
                type="button"
                disabled={validating}
                onClick={() => void revalidateRun()}
                className="rounded border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
              >
                {validating ? '正在复验…' : '独立复验落盘产物 SHA-256'}
              </button>
            )}
          </div>
        </div>
      </div>

      {error && (
        <div className="rounded border border-red-300 bg-red-50 p-3 text-sm text-red-800">
          {error}
        </div>
      )}

      {validation && (
        <div className="rounded border border-emerald-300 bg-emerald-50 p-3 text-xs text-emerald-900">
          <span className="font-semibold">产物复验通过（{validation.status}）</span>：run{' '}
          <span className="font-mono">{validation.run_id}</span> · {validation.total_line_count}{' '}
          条谱线 · {validation.source_grid_points} 自适应网格点 · {validation.pixel_count} 像素 ·
          NPZ / pixel CSV / line CSV / 仪器 YAML / NIST 原始导出 SHA-256 全部一致。
        </div>
      )}

      {result && (
        <div className="space-y-4">
          {/* KPI Summary */}
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <div className="min-w-0 rounded border border-slate-200 bg-white p-3">
              <div className="text-xs text-slate-500">物种 / 谱线 / 自适应网格</div>
              <div className="mt-1 text-base font-semibold text-slate-900">
                {result.species} · {result.total_line_count} 线
              </div>
              <div className="mt-0.5 text-xs text-slate-600">
                Ar I {result.ar_i_line_count} / Ar II {result.ar_ii_line_count} ·{' '}
                {result.source_grid_points} 点
              </div>
            </div>

            <div className="min-w-0 rounded border border-slate-200 bg-white p-3">
              <div className="text-xs text-slate-500">A1 物理展宽（pm）</div>
              <div className="mt-1 text-sm font-semibold text-slate-900">
                σ_D = {result.doppler_sigma_min_pm.toFixed(3)}–
                {result.doppler_sigma_max_pm.toFixed(3)} pm
              </div>
              <div className="mt-0.5 text-xs text-slate-600">
                γ_max = {result.total_lorentz_hwhm_max_pm?.toExponential(2) ?? '—'} (nat{' '}
                {result.natural_hwhm_max_pm?.toExponential(1) ?? '—'} / vdW{' '}
                {result.vdw_hwhm_max_pm?.toExponential(1) ?? '—'} / Stark{' '}
                {result.stark_hwhm_max_pm?.toExponential(1) ?? '—'})
              </div>
            </div>

            <div className="min-w-0 rounded border border-slate-200 bg-white p-3">
              <div className="text-xs text-slate-500">A2 均匀平板自吸收</div>
              <div className="mt-1 text-base font-semibold text-slate-900">
                τ₀,max = {result.max_line_center_optical_depth?.toFixed(3) ?? '—'}
              </div>
              <div className="mt-0.5 text-xs text-slate-600">
                总透射比 {result.self_absorption_transmission_ratio === undefined
                  ? '—' : (result.self_absorption_transmission_ratio * 100).toFixed(2) + '%'} · 厚线(τ₀
                &gt; 0.1) {result.optically_thick_line_count} 条
              </div>
            </div>

            <div className="min-w-0 rounded border border-slate-200 bg-white p-3">
              <div className="text-xs text-slate-500">A3 辐亮度构成 / 探测器峰值</div>
              <div className="mt-1 text-sm font-semibold text-slate-900">
                峰值 {result.peak_detector_counts.toFixed(1)} /{' '}
                {result.full_well_counts.toFixed(0)} ({result.saturated_pixel_count} sat)
              </div>
              <div className="mt-0.5 text-xs text-slate-600">
                Ar I {result.ar_i_integrated_radiance_W_m2_sr?.toExponential(2) ?? '—'} · Ar II{' '}
                {result.ar_ii_integrated_radiance_W_m2_sr?.toExponential(2) ?? '—'} · 连续谱{' '}
                {result.continuum_integrated_radiance_W_m2_sr?.toExponential(2) ?? '—'}
              </div>
            </div>
          </div>

          {/* Detector Spectrum Chart */}
          <div className="rounded border border-slate-200 bg-white p-4">
            <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
              <h3 className="text-sm font-semibold text-slate-900">
                探测器像素全光谱（{result.wavelength_min_nm.toFixed(1)}–
                {result.wavelength_max_nm.toFixed(1)} nm，{result.pixel_count} px）
              </h3>
              <div className="flex items-center gap-3 text-xs text-slate-600">
                <span className="inline-flex items-center gap-1">
                  <span className="inline-block h-2 w-4 bg-blue-600" />
                  {result.include_detector_noise ? '含噪定量计数（ADC+饱和）' : '探测器定量计数'}
                </span>
                <span className="inline-flex items-center gap-1">
                  <span className="inline-block h-2 w-4 bg-slate-400" />
                  线性期望计数
                </span>
              </div>
            </div>
            <SpectrumChart
              x={result.pixel_centers_nm}
              series={[
                {
                  name: 'expected',
                  data: result.expected_linear_counts,
                  color: '#94a3b8',
                },
                {
                  name: 'detector',
                  data: result.detector_counts,
                  color: '#2563eb',
                },
              ]}
            />
          </div>

          {/* Intrinsic Spectrum Envelope Chart */}
          <div className="rounded border border-slate-200 bg-white p-4">
            <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
              <h3 className="text-sm font-semibold text-slate-900">
                出射源谱密度峰值包络（W m⁻² sr⁻¹ nm⁻¹，含自吸收与连续谱，2048 显示桶）
              </h3>
              <span className="text-xs text-slate-500">
                完整 {result.source_grid_points} 点自适应源谱（薄极限 + 出射）已存入
                broadband-ar-i.npz
              </span>
            </div>
            <SpectrumChart
              x={result.intrinsic_wavelength_nm}
              series={[
                {
                  name: 'emergent',
                  data: result.intrinsic_spectral_density_W_m2_sr_nm,
                  color: '#0f766e',
                },
              ]}
            />
          </div>

          {/* Family Breakdown Table */}
          <div className="rounded border border-slate-200 bg-white p-4">
            <h3 className="mb-2 text-sm font-semibold text-slate-900">
              跃迁壳层分组贡献（后端聚合）
            </h3>
            <div className="overflow-x-auto">
              <table className="w-full border-collapse text-left text-xs">
                <thead>
                  <tr className="border-b border-slate-200 text-slate-500">
                    <th className="py-1.5 pr-3">跃迁族</th>
                    <th className="py-1.5 pr-3">谱线数</th>
                    <th className="py-1.5 pr-3">波段范围 / nm</th>
                    <th className="py-1.5 pr-3">族积分辐亮度 / W m⁻² sr⁻¹</th>
                    <th className="py-1.5">总辐亮度占比</th>
                  </tr>
                </thead>
                <tbody>
                  {result.families.map((fam) => (
                    <tr key={fam.family} className="border-b border-slate-100">
                      <td className="py-1.5 pr-3 font-mono font-medium text-slate-900">
                        {fam.family}
                      </td>
                      <td className="py-1.5 pr-3">{fam.line_count}</td>
                      <td className="py-1.5 pr-3 font-mono">
                        {fam.wavelength_min_nm.toFixed(2)}–{fam.wavelength_max_nm.toFixed(2)}
                      </td>
                      <td className="py-1.5 pr-3 font-mono">
                        {fam.integrated_radiance_W_m2_sr.toExponential(3)}
                      </td>
                      <td className="py-1.5 font-mono">
                        {(fam.radiance_fraction * 100).toFixed(2)}%
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          {/* Line Ledger Table */}
          <div className="rounded border border-slate-200 bg-white p-4">
            <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
              <h3 className="text-sm font-semibold text-slate-900">
                Ar I / Ar II 谱线账本（按薄极限辐亮度降序，共 {filteredLines.length} 条）
              </h3>
              <div className="flex flex-wrap items-center gap-2 text-xs">
                <select
                  value={speciesFilter}
                  onChange={(e) => setSpeciesFilter(e.target.value)}
                  className="rounded border border-slate-300 px-2 py-1"
                >
                  <option value="ALL">全部物种 ({result.lines.length})</option>
                  <option value="Ar I">Ar I ({result.ar_i_line_count})</option>
                  {(result.ar_ii_line_count ?? 0) > 0 && (
                    <option value="Ar II">Ar II ({result.ar_ii_line_count})</option>
                  )}
                </select>
                <select
                  value={familyFilter}
                  onChange={(e) => setFamilyFilter(e.target.value)}
                  className="rounded border border-slate-300 px-2 py-1"
                >
                  <option value="ALL">全部跃迁族 ({result.lines.length})</option>
                  {result.families.map((f) => (
                    <option key={f.family} value={f.family}>
                      {f.family} ({f.line_count})
                    </option>
                  ))}
                </select>
                <select
                  value={lineLimit}
                  onChange={(e) => setLineLimit(Number(e.target.value))}
                  className="rounded border border-slate-300 px-2 py-1"
                >
                  <option value={20}>前 20 条</option>
                  <option value={50}>前 50 条</option>
                  <option value={100}>前 100 条</option>
                  <option value={700}>全部显示</option>
                </select>
              </div>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full border-collapse text-left text-xs">
                <thead>
                  <tr className="border-b border-slate-200 text-slate-500">
                    <th className="py-1.5 pr-2">物种</th>
                    <th className="py-1.5 pr-2">波长 / nm</th>
                    <th className="py-1.5 pr-2">族</th>
                    <th className="py-1.5 pr-2">上能级 → 下能级</th>
                    <th className="py-1.5 pr-2">σ / pm</th>
                    <th className="py-1.5 pr-2">γ / pm</th>
                    <th className="py-1.5 pr-2">τ₀</th>
                    <th className="py-1.5 pr-2">辐亮度 / W m⁻² sr⁻¹</th>
                    <th className="py-1.5">占比</th>
                  </tr>
                </thead>
                <tbody>
                  {shownLines.map((row) => (
                    <tr key={row.transition_id} className="border-b border-slate-100">
                      <td className="py-1.5 pr-2">
                        <span
                          className={`rounded px-1.5 py-0.5 text-[11px] font-medium ${
                            row.species === 'Ar II'
                              ? 'bg-indigo-50 text-indigo-700'
                              : 'bg-sky-50 text-sky-700'
                          }`}
                        >
                          {row.species}
                        </span>
                      </td>
                      <td className="py-1.5 pr-2 font-mono font-medium text-slate-900">
                        {row.wavelength_nm.toFixed(4)}
                      </td>
                      <td className="py-1.5 pr-2 font-mono">{row.family}</td>
                      <td className="py-1.5 pr-2 font-mono text-[11px] text-slate-700">
                        {row.upper_term}(J={row.upper_j}) → {row.lower_term}(J={row.lower_j})
                      </td>
                      <td className="py-1.5 pr-2 font-mono">{row.gaussian_sigma_pm.toFixed(3)}</td>
                      <td className="py-1.5 pr-2 font-mono">{row.lorentz_hwhm_pm.toExponential(2)}</td>
                      <td className="py-1.5 pr-2 font-mono">
                        {row.line_center_optical_depth === 0 ? '0' : row.line_center_optical_depth?.toFixed(3) ?? '—'}
                      </td>
                      <td className="py-1.5 pr-2 font-mono">
                        {row.integrated_radiance_W_m2_sr.toExponential(3)}
                      </td>
                      <td className="py-1.5 font-mono">
                        {(row.radiance_fraction * 100).toFixed(2)}%
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          {/* Traceable Artifact Downloads & Boundaries */}
          <div className="space-y-3 rounded border border-slate-200 bg-white p-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="text-sm font-semibold text-slate-900">
                可追溯产物下载（run_id: <span className="font-mono">{result.run_id}</span>）
              </h3>
              <span className="font-mono text-xs text-slate-500">
                manifest: {result.manifest_sha256.slice(0, 16)}…
              </span>
            </div>
            <div className="flex flex-wrap gap-2">
              {result.artifacts.map((name) => (
                <a
                  key={name}
                  href={artifactUrl(result.run_id, name)}
                  download={name}
                  className="rounded border border-slate-300 bg-slate-50 px-2.5 py-1 font-mono text-xs text-slate-800 hover:bg-slate-100"
                >
                  {name}
                </a>
              ))}
            </div>
            <ul className="list-disc space-y-1 border-t border-slate-100 pt-2 pl-5 text-xs text-slate-600">
              {result.scientific_boundaries.map((note) => (
                <li key={note}>{note}</li>
              ))}
            </ul>
          </div>
        </div>
      )}
    </div>
  )
}
