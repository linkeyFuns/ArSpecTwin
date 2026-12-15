import { useEffect, useState } from 'react'
import { SpectrumChart } from './SpectrumChart'

interface TrackedParameter {
  value: number | null
  unit: string
  source: string
  source_ref?: string
  uncertainty?: number | null
  is_assumption: boolean
  reviewed: boolean
}

interface VirtualInstrumentConfig {
  schema_version: 'virtual-instrument-config/1'
  config_id: string
  label: string
  mode: 'ideal' | 'parametric' | 'calibrated'
  kind:
    | 'ideal_spectrum'
    | 'array_spectrometer'
    | 'scanning_monochromator'
    | 'pmt_mcs_time_resolved'
    | 'gated_intensified_array'
  wavelength_medium: 'vacuum' | 'air'
  requires_transient_source: boolean
  band_min_nm: number
  band_max_nm: number
  n_channels: number
  ilsf_fwhm_nm: TrackedParameter
  ilsf_lorentz_fraction: TrackedParameter
  exposure_s: TrackedParameter
  dark_rate_counts_s: TrackedParameter
  gate_delay_s?: TrackedParameter
  gate_width_s?: TrackedParameter
  bin_width_s?: TrackedParameter
  trigger_jitter_sigma_s?: TrackedParameter
  bin_count?: number | null
  acquired_windows?: number | null
  [key: string]: unknown
}

interface SavedConfigSummary {
  config_id: string
  label: string
  mode: string
  kind: string
  config_sha256: string
  relative_path: string
}

interface PresetsResponse {
  ar_i_available: boolean
  ar_ii_available: boolean
  m2_available: boolean
  m2_eedf_available: boolean
  n2_sps_available: boolean
  hardware_profile_available: boolean
  builtin_presets: VirtualInstrumentConfig[]
  saved_configs: SavedConfigSummary[]
}

interface SpectrumCurves {
  wavelength_nm: number[]
  intrinsic_W_m2_sr_nm: number[]
  emergent_W_m2_sr_nm: number[]
  convolved_W_m2_sr_nm: number[] | null
  full_point_count: number
  species_W_m2_sr_nm: Record<string, number[]>
}

type VirtualPhysicsMode = 'ar_i' | 'ar_i_ar_ii' | 'n2_sps' | 'n2_triplet'
  | 'm2_cr' | 'm2_eedf' | 'ar_n2' | 'transient_ar_i'

function parseJsonObject(text: string): Record<string, unknown> | null {
  try {
    const value: unknown = JSON.parse(text)
    if (value && typeof value === 'object' && !Array.isArray(value)) {
      return value as Record<string, unknown>
    }
  } catch {
    return null
  }
  return null
}

interface TransientSourcePreview {
  trajectory_sha256: string
  method: string
  spectrum_time_s: number
  time_s: number[]
  electron_temperature_eV: number[]
  electron_density_m3: number[]
  population_by_state_m3: Record<string, number[]>
  state_labels: Record<string, string>
}

interface TimeResolvedCounts {
  time_bin_centers_s: number[]
  expected_counts_by_wavelength_and_bin: number[][]
  sampled_counts_by_wavelength_and_bin: number[][] | null
  trigger_delay_s: number
  trigger_jitter_std_s: number
}

interface SynthesizeResponse {
  physics_cache_id: string
  species_mode: VirtualPhysicsMode
  spectrum_sha256: string
  line_counts: Record<string, number>
  scientific_scope: string
  missing_physics: string[]
  transient_source: TransientSourcePreview | null
  n2_coupling_model: string | null
  photon_energy_convention?: string | null
  run_id?: string | null
  artifacts?: Record<string, string>
  spectrum: SpectrumCurves
}

interface ObserveResponse extends SynthesizeResponse {
  kinetics_recomputed: boolean
  instrument_enabled: boolean
  config_id: string
  config_sha256: string
  mode: string
  kind: string
  capability_level: string
  calibrated_absolute_counts: boolean
  simulation_assumption_only: boolean
  experimental_validation: false
  degradation_reasons: string[]
  assumption_parameters: string[]
  provenance_summary: Record<string, string>
  parameter_roles: Record<string, 'operator' | 'identity_only' | 'inactive'>
  applicability_notes: string[]
  time_resolved_counts: TimeResolvedCounts | null
  gate_mean_spectrum: SpectrumCurves | null
  observation_axis_nm: number[]
  observation_unit: string
  sampled_observation_unit: string | null
  expected_observation: number[]
  sampled_observation: number[] | null
  iccd_readout: { expected_full_well_mask: boolean[]; sampled_saturated_mask: boolean[] | null } | null
  run_id: string | null
  artifacts: Record<string, string>
}

interface DerivedOptics {
  incidence_angle_deg: number
  diffraction_angle_deg: number
  reciprocal_linear_dispersion_nm_per_mm: TrackedParameter
  slit_bandpass_nm: TrackedParameter
  diffraction_limit_nm: TrackedParameter
  pixel_dispersion_nm: TrackedParameter | null
  estimated_fwhm_nm: TrackedParameter
  geometric_etendue_m2_sr: TrackedParameter
  approximation_notes: string[]
}

const API = '/api/scene-lab/virtual'
const fieldCls =
  'w-full rounded border border-slate-300 bg-white px-2.5 py-1.5 text-sm text-slate-900'
const cardCls = 'rounded-lg border border-slate-200 bg-white p-4'
const syntheticDrive = JSON.stringify({
  time_s: [0, 10e-6, 18e-6, 35e-6, 80e-6],
  electron_temperature_eV: [1, 1, 3.8, 1, 1],
  electron_density_m3: [1e14, 1e14, 5e17, 5e14, 1e14],
  neutral_argon_density_m3: 1e21,
  line_of_sight_m: 0.05,
}, null, 2)

const transientArrayPreset = 'iccd-gated-v08'
const steadyArrayPreset = 'array-standard-v08'

async function readJson<T>(res: Response): Promise<T> {
  const body = await res.json()
  if (res.ok) return body as T
  if (typeof body.detail === 'string') throw new Error(body.detail)
  if (Array.isArray(body.detail)) {
    throw new Error(
      body.detail
        .map((e: { loc?: unknown[]; msg?: string }) =>
          `${Array.isArray(e.loc) ? e.loc.join('.') + ': ' : ''}${e.msg ?? '无效参数'}`,
        )
        .join('；'),
    )
  }
  throw new Error(`虚拟实验室请求失败（HTTP ${res.status}）`)
}

export function VirtualInstrumentLab() {
  const [presets, setPresets] = useState<PresetsResponse | null>(null)
  const [speciesMode, setSpeciesMode] = useState<VirtualPhysicsMode>('n2_sps')
  const [sourceMinNm, setSourceMinNm] = useState(332.0)
  const [sourceMaxNm, setSourceMaxNm] = useState(383.0)
  const [samplingFwhmNm, setSamplingFwhmNm] = useState(0.05)
  const [texcEv, setTexcEv] = useState(1.0)
  const [tgasK, setTgasK] = useState(600.0)
  const [populationMode, setPopulationMode] = useState<
    'boltzmann_upper_column' | 'boltzmann_neutral_gas'
  >('boltzmann_upper_column')
  const [neutralArDensity, setNeutralArDensity] = useState(1e20)
  const [losM, setLosM] = useState(0.1)
  const [colDensity, setColDensity] = useState(1e15)
  const [arIiTexcEv, setArIiTexcEv] = useState(1.8)
  type ArIIAbundance = { kind: 'density_ratio' | 'ionization_fraction'; value: number }
  const [arIiAbundance, setArIiAbundance] = useState<ArIIAbundance>({ kind: 'density_ratio', value: 0.05 })
  const [convertedAbundance, setConvertedAbundance] = useState<ArIIAbundance | null>(null)
  const displayedAbundance = convertedAbundance ?? arIiAbundance
  const [arIiUpperColumnRatio, setArIiUpperColumnRatio] = useState(0.05)
  const [savePhysicsArtifacts, setSavePhysicsArtifacts] = useState(false)
  const [n2TrotK, setN2TrotK] = useState(650.0)
  const [n2ColDensity, setN2ColDensity] = useState(2e14)
  const [arPopulations, setArPopulations] = useState({
    ar_blend_population_m3: 1e14,
    ar_isolated_population_m3: 1.2e14,
  })
  const [mixedTriplet, setMixedTriplet] = useState(false)
  const [driveText, setDriveText] = useState(syntheticDrive)
  const [transientMethod, setTransientMethod] = useState('Radau')
  const isTransient = speciesMode === 'transient_ar_i'
  const isMixed = speciesMode === 'ar_n2'
  const [crConditions, setCrConditions] = useState({
    electron_density_m3: 1e16,
    neutral_argon_density_m3: 1e21,
    beta_1s4: 0.01,
    beta_1s2: 0.1,
  })
  const [electronTemperatureEv, setElectronTemperatureEv] = useState(2.5)
  const [eedfText, setEedfText] = useState('')
  const [energyGapConvention, setEnergyGapConvention] = useState('atomic_gap')
  const isCrSource = speciesMode === 'm2_cr' || speciesMode === 'm2_eedf'

  const [instrumentEnabled, setInstrumentEnabled] = useState(true)
  const [inputTab, setInputTab] = useState<'quick' | 'advanced' | 'json'>('quick')
  const [activeConfig, setActiveConfig] = useState<VirtualInstrumentConfig | null>(null)
  const scanning = activeConfig?.kind === 'scanning_monochromator' ||
    activeConfig?.kind === 'pmt_mcs_time_resolved'
  const matchingPresets = presets?.builtin_presets.filter((preset) => (
    preset.kind === 'ideal_spectrum' || Boolean(preset.requires_transient_source) === isTransient
  )) ?? []
  const [jsonText, setJsonText] = useState('')
  const [saveId, setSaveId] = useState('custom-virtual-01')
  const [sampleSeedEnabled, setSampleSeedEnabled] = useState(false)
  const [saveArtifacts, setSaveArtifacts] = useState(false)
  const [randomSeed, setRandomSeed] = useState(20261214)

  // Path B optics inputs
  const [groovesMm, setGroovesMm] = useState(1200)
  const [orderM, setOrderM] = useState(1)
  const [focalM, setFocalM] = useState(0.4965)
  const [fNumber, setFNumber] = useState(6.5)
  const [entSlitUm, setEntSlitUm] = useState(50.0)
  const [exitSlitUm, setExitSlitUm] = useState('')
  const [derivedOptics, setDerivedOptics] = useState<DerivedOptics | null>(null)

  const [physicsResult, setPhysicsResult] = useState<SynthesizeResponse | null>(null)
  const [cachedPhysicsPayload, setCachedPhysicsPayload] = useState<string | null>(null)
  const [observeResult, setObserveResult] = useState<ObserveResponse | null>(null)
  const [pending, setPending] = useState(false)
  const [message, setMessage] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  const reloadPresets = async () => {
    const res = await fetch(`${API}/presets`)
    const data = await readJson<PresetsResponse>(res)
    setPresets(data)
  }

  useEffect(() => {
    let active = true
    fetch(`${API}/presets`)
      .then((res) => readJson<PresetsResponse>(res))
      .then((data) => {
        if (!active) return
        setPresets(data)
        if (data.builtin_presets.length > 0) {
          const def =
            data.builtin_presets.find((p) => p.config_id === steadyArrayPreset) ??
            data.builtin_presets[0]
          const adapted: VirtualInstrumentConfig = {
            ...def,
            band_min_nm: 334.0,
            band_max_nm: 381.0,
          }
          setActiveConfig(adapted)
          setJsonText(JSON.stringify(adapted, null, 2))
        }
      })
      .catch((e: unknown) => {
        if (active) setError(e instanceof Error ? e.message : String(e))
      })
    return () => {
      active = false
    }
  }, [])

  const onSpeciesChange = (next: VirtualPhysicsMode) => {
    setSpeciesMode(next)
    setPhysicsResult(null)
    setObserveResult(null)
    const transient = next === 'transient_ar_i'
    const uv = next === 'n2_sps' || next === 'n2_triplet' || next === 'ar_n2'
    const arIon = next === 'ar_i_ar_ii'
    const [lo, hi] = transient
      ? [744.0, 756.0]
      : uv
        ? [332.0, 383.0]
        : arIon
          ? [400.0, 500.0]
          : [740.0, 820.0]
    setSourceMinNm(lo)
    setSourceMaxNm(hi)
    const defaultId = transient ? transientArrayPreset : steadyArrayPreset
    if (transient !== isTransient) {
      const preset = presets?.builtin_presets.find((entry) => entry.config_id === defaultId)
      if (preset) {
        setInputTab('quick')
        setInstrumentEnabled(true)
        updateConfig(
          uv
            ? { ...preset, band_min_nm: 334.0, band_max_nm: 381.0 }
            : arIon
              ? { ...preset, band_min_nm: 405.0, band_max_nm: 495.0 }
              : preset,
        )
      }
    } else if (activeConfig) {
      updateConfig({
        ...activeConfig,
        band_min_nm: uv ? 334.0 : arIon ? 405.0 : 745.0,
        band_max_nm: uv ? 381.0 : arIon ? 495.0 : 815.0,
      })
    }
  }

  const updateConfig = (next: VirtualInstrumentConfig) => {
    setActiveConfig(next)
    setJsonText(JSON.stringify(next, null, 2))
  }

  const selectPreset = (presetId: string) => {
    const found = presets?.builtin_presets.find((p) => p.config_id === presetId)
    if (!found) return
    const margin = Math.min(1.0, Math.max(0.05, 0.05 * (sourceMaxNm - sourceMinNm)))
    const lo = Math.max(found.band_min_nm, sourceMinNm + margin)
    const hi = Math.min(found.band_max_nm, sourceMaxNm - margin)
    const bandMin = hi > lo ? lo : sourceMinNm + margin
    const bandMax = hi > lo ? hi : sourceMaxNm - margin
    updateConfig({ ...found, band_min_nm: bandMin, band_max_nm: bandMax })
    setInstrumentEnabled(found.kind !== 'ideal_spectrum')
  }

  const eedfDistribution = speciesMode === 'm2_eedf' ? parseJsonObject(eedfText) : null
  const transientDrive = isTransient ? parseJsonObject(driveText) : null
  const physicsPayload = {
    species_mode: speciesMode,
    population_mode: populationMode,
    source_min_nm: sourceMinNm,
    source_max_nm: sourceMaxNm,
    source_sampling_fwhm_nm: samplingFwhmNm,
    excitation_temperature_eV: texcEv,
    gas_temperature_K: tgasK,
    neutral_argon_density_m3: neutralArDensity,
    line_of_sight_m: losM,
    total_upper_column_density_m2: colDensity,
    ar_ii_excitation_temperature_eV: arIiTexcEv,
    ar_ii_to_ar_i_density_ratio:
      speciesMode === 'ar_i_ar_ii' &&
      populationMode === 'boltzmann_neutral_gas' &&
      arIiAbundance.kind === 'density_ratio'
        ? arIiAbundance.value
        : null,
    single_ionization_fraction:
      speciesMode === 'ar_i_ar_ii' &&
      populationMode === 'boltzmann_neutral_gas' &&
      arIiAbundance.kind === 'ionization_fraction'
        ? arIiAbundance.value
        : null,
    ar_ii_to_ar_i_upper_column_ratio:
      speciesMode === 'ar_i_ar_ii' && populationMode === 'boltzmann_upper_column'
        ? arIiUpperColumnRatio
        : null,
    n2_rotational_temperature_K: n2TrotK,
    n2_upper_v0_column_density_m2: n2ColDensity,
    maxwellian: speciesMode === 'm2_cr'
      ? { ...crConditions, electron_temperature_eV: electronTemperatureEv }
      : null,
    eedf: eedfDistribution
      ? { ...eedfDistribution, ...crConditions, energy_gap_convention: energyGapConvention }
      : null,
    ar_n2: isMixed ? {
      ...arPopulations,
      n2_rotational_temperature_K: n2TrotK,
      n2_upper_v0_column_density_m2: n2ColDensity,
      n2_use_triplet_reference: mixedTriplet,
    } : null,
    transient: transientDrive ? { drive: transientDrive, method: transientMethod } : null,
  }
  const physicsPayloadJson = JSON.stringify(physicsPayload)
  const physicsIsCurrent = physicsResult !== null && cachedPhysicsPayload === physicsPayloadJson

  const changeAbundanceKind = async (kind: ArIIAbundance['kind']) => {
    setError(null)
    if (kind === arIiAbundance.kind) {
      setConvertedAbundance(null)
      return
    }
    setPending(true)
    try {
      const res = await fetch(`${API}/convert-ar-ii-abundance`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(arIiAbundance),
      })
      setConvertedAbundance(await readJson<ArIIAbundance>(res))
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      setPending(false)
    }
  }

  const runSynthesizeOnly = async () => {
    setPending(true)
    setError(null)
    setMessage(null)
    try {
      if (speciesMode === 'm2_eedf' && !eedfDistribution) {
        throw new Error('请粘贴有效的 EEDF JSON 对象。')
      }
      if (isTransient && !transientDrive) throw new Error('请输入有效的瞬态驱动 JSON 对象。')
      const res = await fetch(`${API}/synthesize`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ ...physicsPayload, save_artifacts: savePhysicsArtifacts }),
      })
      const data = await readJson<SynthesizeResponse>(res)
      setPhysicsResult(data)
      setCachedPhysicsPayload(physicsPayloadJson)
      setObserveResult(null)
      setMessage(
        data.run_id
          ? `已完成无仪器物理源谱计算并独立归档（run_id: ${data.run_id}，缓存 ID: ${data.physics_cache_id}）。`
          : `已完成无仪器物理源谱计算（缓存 ID: ${data.physics_cache_id}）。`,
      )
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      setPending(false)
    }
  }

  const runObserve = async (reuseCache: boolean) => {
    if (reuseCache && !physicsIsCurrent) {
      setError('物理参数已修改，请重新合成源谱。')
      return
    }
    setPending(true)
    setError(null)
    setMessage(null)
    try {
      if (speciesMode === 'm2_eedf' && !eedfDistribution) {
        throw new Error('请粘贴有效的 EEDF JSON 对象。')
      }
      if (isTransient && !transientDrive) throw new Error('请输入有效的瞬态驱动 JSON 对象。')
      let cfgToUse = activeConfig
      if (inputTab === 'json' && instrumentEnabled) {
        cfgToUse = JSON.parse(jsonText) as VirtualInstrumentConfig
        setActiveConfig(cfgToUse)
      }
      const payload = {
        physics_cache_id: reuseCache && physicsResult ? physicsResult.physics_cache_id : null,
        physics: physicsPayload,
        require_cached: reuseCache,
        instrument_enabled: instrumentEnabled,
        instrument: instrumentEnabled ? cfgToUse : null,
        random_seed: sampleSeedEnabled ? randomSeed : null,
        save_artifacts: saveArtifacts,
      }
      const res = await fetch(`${API}/observe`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      })
      const data = await readJson<ObserveResponse>(res)
      setObserveResult(data)
      setCachedPhysicsPayload(physicsPayloadJson)
      if (!physicsResult || data.physics_cache_id !== physicsResult.physics_cache_id) {
        setPhysicsResult({ ...data, run_id: null, artifacts: {} })
      }
      setMessage(
        data.kinetics_recomputed
          ? `已计算物理源谱并完成虚拟观测（能力等级：${data.capability_level}）。`
          : `已复用物理源谱（未重算动力学，spectrum_sha256 不变），观测能力：${data.capability_level}。`,
      )
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      setPending(false)
    }
  }

  const runDeriveOptics = async () => {
    setPending(true)
    setError(null)
    try {
      const refWl = 0.5 * (sourceMinNm + sourceMaxNm)
      const body = {
        groove_density_lines_per_mm: groovesMm,
        diffraction_order: orderM,
        focal_length_m: focalM,
        f_number: fNumber,
        reference_wavelength_nm: refWl,
        entrance_slit_um: entSlitUm,
        exit_slit_um: exitSlitUm.trim() ? Number(exitSlitUm) : null,
      }
      const res = await fetch(`${API}/derive-optics`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      })
      const data = await readJson<DerivedOptics>(res)
      setDerivedOptics(data)
      const width = scanning ? data.slit_bandpass_nm : data.estimated_fwhm_nm
      if (activeConfig && activeConfig.kind !== 'ideal_spectrum' && width.value !== null) {
        updateConfig({
          ...activeConfig,
          ilsf_fwhm_nm: width,
        })
        setMessage(
          `已写入估算${scanning ? '矩形通带宽度' : '仪器线型 FWHM'} ${width.value.toFixed(4)} nm（physics_estimated）。`,
        )
      }
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      setPending(false)
    }
  }

  const saveCustomConfig = async () => {
    setPending(true)
    setError(null)
    try {
      const parsed = JSON.parse(jsonText) as VirtualInstrumentConfig
      const res = await fetch(`${API}/configs`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ config_id: saveId, config: parsed }),
      })
      const saved = await readJson<{ config_id: string; relative_path: string }>(res)
      await reloadPresets()
      setMessage(`已保存配置 ${saved.config_id} 至 ${saved.relative_path}`)
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      setPending(false)
    }
  }

  const loadSavedConfig = async (configId: string) => {
    if (!configId) return
    setPending(true)
    setError(null)
    try {
      const res = await fetch(`${API}/configs/${encodeURIComponent(configId)}`)
      const loaded = await readJson<{ config: VirtualInstrumentConfig }>(res)
      updateConfig(loaded.config)
      setInstrumentEnabled(loaded.config.kind !== 'ideal_spectrum')
      setMessage(`已加载用户保存的仪器配置：${configId}`)
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      setPending(false)
    }
  }

  const curves = observeResult?.spectrum ?? physicsResult?.spectrum ?? null
  const transientResult = physicsResult?.transient_source ?? null
  const timeResolved = observeResult?.time_resolved_counts ?? null
  const gateMean = observeResult?.gate_mean_spectrum ?? null
  const iccdReadout = observeResult?.iccd_readout ?? null
  const mixedModel = physicsResult?.n2_coupling_model

  return (
    <div className="grid gap-4">
      <section className={cardCls}>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-base font-semibold text-slate-900">
              V0.8 参数化虚拟仪器孪生（理论与实验分离）
            </h2>
            <p className="text-xs text-slate-600">
              流程：物种 → 物理模型 → 独立源谱（可关闭仪器） → 可选参数化虚拟仪器（快速 / 光栅推导路径 B / JSON 导入保存） → 分层观测与参数溯源。
            </p>
          </div>
          {presets && (
            <div className="flex flex-wrap gap-1.5 text-xs">
              <span className="rounded bg-emerald-50 px-2 py-0.5 text-emerald-700">
                N₂ SPS: {presets.n2_sps_available ? '可用' : '缺失'}
              </span>
              <span className="rounded bg-slate-100 px-2 py-0.5 text-slate-700">
                Ar I 真空库: {presets.ar_i_available ? '可用' : '本地未就绪'}
              </span>
              <span className="rounded bg-blue-50 px-2 py-0.5 text-blue-700">
                SR-500i 档案模板: {presets.hardware_profile_available ? '可选已就绪' : '未就绪'}
              </span>
            </div>
          )}
        </div>
      </section>

      <div className="grid gap-4 lg:grid-cols-2">
        {/* Step 1: Instrument-free physics */}
        <section className={cardCls}>
          <h3 className="mb-3 text-sm font-semibold text-slate-900">
            1. 等离子体物理源谱（仪器无关）
          </h3>
          <div className="grid gap-3 sm:grid-cols-2">
            <label className="grid gap-1 text-xs text-slate-700 sm:col-span-2">
              物种与物理模型
              <select
                aria-label="物种与物理模型"
                className={fieldCls}
                value={speciesMode}
                onChange={(e) => onSpeciesChange(e.target.value as VirtualPhysicsMode)}
              >
                <option value="n2_sps">N₂ SPS (v&apos;=0) 光学薄分子带（内置常数，零外部依赖）</option>
                <option value="n2_triplet" disabled={!presets?.n2_sps_available}>
                  N₂ SPS 三重态精细结构参考谱
                </option>
                <option value="ar_i" disabled={!presets?.ar_i_available}>
                  Ar I 全真空玻尔兹曼源谱
                </option>
                <option value="ar_i_ar_ii" disabled={!presets?.ar_i_available || !presets?.ar_ii_available}>
                  Ar I + Ar II 全真空混合源谱
                </option>
                <option value="m2_cr" disabled={!presets?.m2_available}>Ar I 15 态 Maxwellian CR</option>
                <option value="m2_eedf" disabled={!presets?.m2_eedf_available}>
                  Ar I 15 态非 Maxwellian EEDF（未审查）
                </option>
                <option value="ar_n2" disabled={!presets?.n2_sps_available}>
                  Ar I + N₂ SPS 独立布居（合成 Ar 线）
                </option>
                <option value="transient_ar_i" disabled={!presets?.m2_available}>
                  瞬态 Ar I 15 态 Maxwellian CR
                </option>
              </select>
            </label>
            <label className="grid gap-1 text-xs text-slate-700">
              源谱起始波长 / nm
              <input
                type="number"
                step="any"
                className={fieldCls}
                value={sourceMinNm}
                onChange={(e) => setSourceMinNm(Number(e.target.value))}
              />
            </label>
            <label className="grid gap-1 text-xs text-slate-700">
              源谱终止波长 / nm
              <input
                type="number"
                step="any"
                className={fieldCls}
                value={sourceMaxNm}
                onChange={(e) => setSourceMaxNm(Number(e.target.value))}
              />
            </label>
            {speciesMode === 'n2_sps' || speciesMode === 'n2_triplet' || isMixed ? (
              <>
                <label className="grid gap-1 text-xs text-slate-700">
                  转动温度 T_rot / K
                  <input
                    type="number"
                    step="any"
                    className={fieldCls}
                    value={n2TrotK}
                    onChange={(e) => setN2TrotK(Number(e.target.value))}
                  />
                </label>
                <label className="grid gap-1 text-xs text-slate-700">
                  上态柱密度 N_v0 / m⁻²
                  <input
                    type="number"
                    step="any"
                    className={fieldCls}
                    value={n2ColDensity}
                    onChange={(e) => setN2ColDensity(Number(e.target.value))}
                  />
                </label>
                {isMixed && (
                  <>
                    {([
                      ['ar_blend_population_m3', 'Ar I 混叠线的上态密度 / m⁻³'],
                      ['ar_isolated_population_m3', 'Ar I 孤立线的上态密度 / m⁻³'],
                    ] as const).map(([key, label]) => (
                      <label key={key} className="grid gap-1 text-xs text-slate-700">
                        {label}
                        <input type="number" step="any" className={fieldCls} value={arPopulations[key]}
                          onChange={(e) => setArPopulations({ ...arPopulations, [key]: Number(e.target.value) })} />
                      </label>
                    ))}
                    <label className="grid gap-1 text-xs text-slate-700">
                      光程 L / m
                      <input type="number" step="any" className={fieldCls} value={losM}
                        onChange={(e) => setLosM(Number(e.target.value))} />
                    </label>
                    <label className="flex items-center gap-2 text-xs text-slate-700">
                      <input type="checkbox" checked={mixedTriplet}
                        onChange={(e) => setMixedTriplet(e.target.checked)} />
                      对 N₂ 使用三重态精细结构参考谱
                    </label>
                  </>
                )}
              </>
            ) : isTransient ? (
              <>
                <label className="grid gap-1 text-xs text-slate-700">
                  刚性 ODE 求解方法
                  <select className={fieldCls} value={transientMethod}
                    onChange={(e) => setTransientMethod(e.target.value)}>
                    <option value="Radau">Radau</option>
                    <option value="BDF">BDF</option>
                  </select>
                </label>
                <label className="grid gap-1 text-xs text-slate-700 sm:col-span-2">
                  瞬态驱动 JSON（节点时间以 s 为单位，节点间线性插值）
                  <textarea className={`${fieldCls} font-mono`} rows={8} value={driveText}
                    onChange={(e) => setDriveText(e.target.value)} />
                </label>
              </>
            ) : isCrSource ? (
              <>
                {([
                  ['electron_density_m3', '电子密度 / m⁻³'],
                  ['neutral_argon_density_m3', '中性氩密度 / m⁻³'],
                  ['beta_1s4', '1s4 逃逸因子'],
                  ['beta_1s2', '1s2 逃逸因子'],
                ] as const).map(([key, label]) => (
                  <label key={key} className="grid gap-1 text-xs text-slate-700">
                    {label}
                    <input type="number" step="any" className={fieldCls} value={crConditions[key]}
                      onChange={(e) => setCrConditions({ ...crConditions, [key]: Number(e.target.value) })} />
                  </label>
                ))}
                <label className="grid gap-1 text-xs text-slate-700">
                  光程 L / m
                  <input type="number" step="any" className={fieldCls} value={losM}
                    onChange={(e) => setLosM(Number(e.target.value))} />
                </label>
                {speciesMode === 'm2_cr' ? (
                  <label className="grid gap-1 text-xs text-slate-700">
                    电子温度 / eV
                    <input type="number" step="any" className={fieldCls} value={electronTemperatureEv}
                      onChange={(e) => setElectronTemperatureEv(Number(e.target.value))} />
                  </label>
                ) : (
                  <>
                    <label className="grid gap-1 text-xs text-slate-700">
                      逆向速率能隙约定
                      <select className={fieldCls} value={energyGapConvention}
                        onChange={(e) => setEnergyGapConvention(e.target.value)}>
                        <option value="atomic_gap">原子能级差</option>
                        <option value="nominal_threshold">截面表名义阈值</option>
                      </select>
                    </label>
                    <label className="grid gap-1 text-xs text-slate-700 sm:col-span-2">
                      电子能量概率密度 JSON（energy_eV、probability_per_eV、omitted_probability、description）
                      <textarea className={fieldCls} rows={4} value={eedfText}
                        onChange={(e) => setEedfText(e.target.value)} />
                    </label>
                  </>
                )}
              </>
            ) : (
              <>
                <label className="grid gap-1 text-xs text-slate-700 sm:col-span-2">
                  Ar 玻尔兹曼布居归一化模式（D-R1-01 显式区分）
                  <select
                    className={fieldCls}
                    value={populationMode}
                    onChange={(e) =>
                      setPopulationMode(
                        e.target.value as 'boltzmann_upper_column' | 'boltzmann_neutral_gas',
                      )
                    }
                  >
                    <option value="boltzmann_upper_column">
                      给定上态总柱密度（消费 N_upper，不含隐式 n_Ar）
                    </option>
                    <option value="boltzmann_neutral_gas">
                      中性气体截断玻尔兹曼（消费 n_Ar 与光程 L）
                    </option>
                  </select>
                </label>
                <label className="grid gap-1 text-xs text-slate-700">
                  激发温度 T_exc / eV
                  <input
                    type="number"
                    step="any"
                    className={fieldCls}
                    value={texcEv}
                    onChange={(e) => setTexcEv(Number(e.target.value))}
                  />
                </label>
                <label className="grid gap-1 text-xs text-slate-700">
                  气体温度 T_g / K
                  <input
                    type="number"
                    step="any"
                    className={fieldCls}
                    value={tgasK}
                    onChange={(e) => setTgasK(Number(e.target.value))}
                  />
                </label>
                {populationMode === 'boltzmann_upper_column' ? (
                  <label className="grid gap-1 text-xs text-slate-700">
                    Ar I 上态总柱密度 N_upper / m⁻²
                    <input
                      type="number"
                      step="any"
                      className={fieldCls}
                      value={colDensity}
                      onChange={(e) => setColDensity(Number(e.target.value))}
                    />
                  </label>
                ) : (
                  <>
                    <label className="grid gap-1 text-xs text-slate-700">
                      中性氩体密度 n_Ar / m⁻³
                      <input
                        type="number"
                        step="any"
                        className={fieldCls}
                        value={neutralArDensity}
                        onChange={(e) => setNeutralArDensity(Number(e.target.value))}
                      />
                    </label>
                    <label className="grid gap-1 text-xs text-slate-700">
                      光程 L / m
                      <input
                        type="number"
                        step="any"
                        className={fieldCls}
                        value={losM}
                        onChange={(e) => setLosM(Number(e.target.value))}
                      />
                    </label>
                  </>
                )}
                {speciesMode === 'ar_i_ar_ii' && (
                  <>
                    <label className="grid gap-1 text-xs text-slate-700">
                      Ar II 激发温度 T_exc,II / eV
                      <input
                        type="number"
                        step="any"
                        className={fieldCls}
                        value={arIiTexcEv}
                        onChange={(e) => setArIiTexcEv(Number(e.target.value))}
                      />
                    </label>
                    {populationMode === 'boltzmann_neutral_gas' && (
                      <label className="grid gap-1 text-xs text-slate-700">
                        Ar II 含量物理量口径（D-R1-02）
                        <select
                          className={fieldCls}
                          disabled={pending}
                          value={displayedAbundance.kind}
                          onChange={(e) => void changeAbundanceKind(e.target.value as ArIIAbundance['kind'])}
                        >
                          <option value="density_ratio">离子/中性密度比 r = n_Ar+ / n_Ar</option>
                          <option value="ionization_fraction">
                            单电离比例 x = n_Ar+ / (n_Ar + n_Ar+)
                          </option>
                        </select>
                      </label>
                    )}
                    <label className="grid gap-1 text-xs text-slate-700">
                      {populationMode === 'boltzmann_upper_column'
                        ? 'Ar II / Ar I 上态柱密度比（0 关闭 Ar II）'
                        : displayedAbundance.kind === 'density_ratio'
                          ? '离子/中性密度比 r（0 关闭 Ar II）'
                          : '单电离比例 x ∈ [0, 1)（0 关闭 Ar II）'}
                      <input
                        type="number"
                        step="any"
                        min={0}
                        className={fieldCls}
                        disabled={pending}
                        value={populationMode === 'boltzmann_upper_column' ? arIiUpperColumnRatio : displayedAbundance.value}
                        onChange={(e) => {
                          const value = Number(e.target.value)
                          if (populationMode === 'boltzmann_upper_column') {
                            setArIiUpperColumnRatio(value)
                          } else if (value !== displayedAbundance.value) {
                            setArIiAbundance({ kind: displayedAbundance.kind, value })
                            setConvertedAbundance(null)
                          }
                        }}
                      />
                    </label>
                  </>
                )}
              </>
            )}
            <label className="grid gap-1 text-xs text-slate-700 sm:col-span-2">
              源谱数值分辨率基准 FWHM / nm
              <input
                type="number"
                step="any"
                className={fieldCls}
                value={samplingFwhmNm}
                onChange={(e) => setSamplingFwhmNm(Number(e.target.value))}
              />
            </label>
          </div>
          <div className="mt-3 flex flex-wrap items-center gap-3">
            <button
              type="button"
              disabled={pending}
              onClick={runSynthesizeOnly}
              className="rounded bg-slate-900 px-3 py-1.5 text-xs font-medium text-white hover:bg-slate-800 disabled:opacity-50"
            >
              仅计算物理源谱（关闭仪器）
            </button>
            <label className="flex items-center gap-1.5 text-xs text-slate-700">
              <input
                type="checkbox"
                checked={savePhysicsArtifacts}
                onChange={(e) => setSavePhysicsArtifacts(e.target.checked)}
              />
              纯物理独立归档（含清单/凭据与冷重放）
            </label>
            {physicsIsCurrent && physicsResult && (
              <span className="self-center text-xs text-emerald-700">
                缓存已就绪：{physicsResult.physics_cache_id}
                {physicsResult.photon_energy_convention
                  ? ` · 光子能量：${physicsResult.photon_energy_convention}`
                  : ''}
              </span>
            )}
            {physicsResult?.artifacts && Object.keys(physicsResult.artifacts).length > 0 && (
              <span className="flex flex-wrap gap-2 text-xs">
                {Object.entries(physicsResult.artifacts).map(([name, uri]) => (
                  <a
                    key={name}
                    href={uri}
                    download={name}
                    className="text-blue-700 underline hover:text-blue-900"
                  >
                    下载 {name}
                  </a>
                ))}
              </span>
            )}
            {physicsResult && !physicsIsCurrent && (
              <span className="self-center text-xs text-amber-800">
                物理参数已修改，旧结果对应上次输入。请重新合成源谱。
              </span>
            )}
          </div>
        </section>

        {/* Step 2: Optional Virtual Instrument */}
        <section className={cardCls}>
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-sm font-semibold text-slate-900">
              2. 可选参数化虚拟仪器配置
            </h3>
            <label className="flex items-center gap-1.5 text-xs font-medium text-slate-700">
              <input
                type="checkbox"
                checked={instrumentEnabled}
                onChange={(e) => setInstrumentEnabled(e.target.checked)}
              />
              启用虚拟仪器观测（关闭则直出物理谱）
            </label>
          </div>

          <div className="mb-3 flex gap-1 border-b border-slate-200 pb-2 text-xs">
            {(
              [
                ['quick', '快速参数'],
                ['advanced', '高级光栅推导（路径 B）'],
                ['json', 'JSON 配置导入/保存'],
              ] as const
            ).map(([k, lbl]) => (
              <button
                key={k}
                type="button"
                onClick={() => setInputTab(k)}
                className={`rounded px-2.5 py-1 ${
                  inputTab === k
                    ? 'bg-blue-600 font-medium text-white'
                    : 'bg-slate-100 text-slate-700 hover:bg-slate-200'
                }`}
              >
                {lbl}
              </button>
            ))}
          </div>

          {inputTab === 'quick' && activeConfig && (
            <div className="grid gap-2.5 sm:grid-cols-2">
              <label className="grid gap-1 text-xs text-slate-700 sm:col-span-2">
                内置/硬件档案预设模板
                <select
                  aria-label="虚拟仪器预设模板"
                  className={fieldCls}
                  value={activeConfig.config_id}
                  onChange={(e) => selectPreset(e.target.value)}
                >
                  {matchingPresets.map((p) => (
                    <option key={p.config_id} value={p.config_id}>
                      {p.label} [{p.kind}]
                    </option>
                  ))}
                  {!matchingPresets.some(
                    (p) => p.config_id === activeConfig.config_id,
                  ) && (
                    <option value={activeConfig.config_id}>
                      {activeConfig.label}（已加载自定义） [{activeConfig.kind}]
                    </option>
                  )}
                </select>
              </label>
              <label className="grid gap-1 text-xs text-slate-700">
                观测起波 / nm
                <input
                  type="number"
                  step="any"
                  className={fieldCls}
                  value={activeConfig.band_min_nm}
                  onChange={(e) =>
                    updateConfig({ ...activeConfig, band_min_nm: Number(e.target.value) })
                  }
                />
              </label>
              <label className="grid gap-1 text-xs text-slate-700">
                观测止波 / nm
                <input
                  type="number"
                  step="any"
                  className={fieldCls}
                  value={activeConfig.band_max_nm}
                  onChange={(e) =>
                    updateConfig({ ...activeConfig, band_max_nm: Number(e.target.value) })
                  }
                />
              </label>
              <label className="grid gap-1 text-xs text-slate-700">
                {scanning ? '矩形通带全宽' : '仪器线型 FWHM'} / nm（来源：{activeConfig.ilsf_fwhm_nm.source}）
                <input
                  type="number"
                  step="any"
                  disabled={activeConfig.kind === 'ideal_spectrum'}
                  placeholder={activeConfig.ilsf_fwhm_nm.value === null ? 'unknown / 无仪器' : ''}
                  className={fieldCls}
                  value={activeConfig.ilsf_fwhm_nm.value ?? ''}
                  onChange={(e) => {
                    if (!e.target.value.trim()) return
                    updateConfig({
                      ...activeConfig,
                      ilsf_fwhm_nm: {
                        ...activeConfig.ilsf_fwhm_nm,
                        value: Number(e.target.value),
                        source: 'user_defined',
                        is_assumption: true,
                        reviewed: false,
                      },
                    })
                  }}
                />
              </label>
              <label className="grid gap-1 text-xs text-slate-700">
                采样通道/像素数
                <input
                  type="number"
                  className={fieldCls}
                  value={activeConfig.n_channels}
                  onChange={(e) =>
                    updateConfig({ ...activeConfig, n_channels: Number(e.target.value) })
                  }
                />
              </label>
              {activeConfig.requires_transient_source && (
                <>
                  {(activeConfig.kind === 'gated_intensified_array'
                    ? [['gate_delay_s', '门起点'], ['gate_width_s', '门宽']] as const
                    : [['gate_delay_s', '触发延迟'], ['bin_width_s', '时间箱宽'],
                      ['trigger_jitter_sigma_s', '触发抖动标准差']] as const
                  ).map(([key, label]) => (
                    <label key={key} className="grid gap-1 text-xs text-slate-700">
                      {label} / µs
                      <input type="number" min="0" step="any" className={fieldCls}
                        value={(activeConfig[key]?.value ?? 0) * 1e6}
                        onChange={(e) => updateConfig({
                          ...activeConfig,
                          [key]: { value: Number(e.target.value) * 1e-6, unit: 's',
                            source: 'user_defined', is_assumption: true, reviewed: false },
                        })} />
                    </label>
                  ))}
                  {activeConfig.kind === 'pmt_mcs_time_resolved' && (
                    ([['bin_count', '每窗时间箱数'], ['acquired_windows', '采集窗数']] as const).map(([key, label]) => (
                      <label key={key} className="grid gap-1 text-xs text-slate-700">
                        {label}
                        <input type="number" min="1" step="1" className={fieldCls}
                          value={activeConfig[key] ?? ''}
                          onChange={(e) => updateConfig({ ...activeConfig, [key]: Number(e.target.value) })} />
                      </label>
                    ))
                  )}
                </>
              )}
              <label className="flex items-center gap-2 text-xs text-slate-700 sm:col-span-2">
                <input
                  type="checkbox"
                  checked={sampleSeedEnabled}
                  onChange={(e) => setSampleSeedEnabled(e.target.checked)}
                />
                生成随机噪声采样（种子）
                {sampleSeedEnabled && (
                  <input
                    type="number"
                    className="w-28 rounded border border-slate-300 px-2 py-0.5 text-xs"
                    value={randomSeed}
                    onChange={(e) => setRandomSeed(Number(e.target.value))}
                  />
                )}
              </label>
            </div>
          )}

          {inputTab === 'advanced' && (
            <div className="grid gap-2.5 sm:grid-cols-2">
              <label className="grid gap-1 text-xs text-slate-700">
                光栅刻线密度 / (lines/mm)
                <input
                  type="number"
                  className={fieldCls}
                  value={groovesMm}
                  onChange={(e) => setGroovesMm(Number(e.target.value))}
                />
              </label>
              <label className="grid gap-1 text-xs text-slate-700">
                衍射级次 m
                <input
                  type="number"
                  className={fieldCls}
                  value={orderM}
                  onChange={(e) => setOrderM(Number(e.target.value))}
                />
              </label>
              <label className="grid gap-1 text-xs text-slate-700">
                焦距 f / m
                <input
                  type="number"
                  step="any"
                  className={fieldCls}
                  value={focalM}
                  onChange={(e) => setFocalM(Number(e.target.value))}
                />
              </label>
              <label className="grid gap-1 text-xs text-slate-700">
                光学 F 数
                <input
                  type="number"
                  step="any"
                  className={fieldCls}
                  value={fNumber}
                  onChange={(e) => setFNumber(Number(e.target.value))}
                />
              </label>
              <label className="grid gap-1 text-xs text-slate-700">
                入射狭缝 / µm
                <input
                  type="number"
                  step="any"
                  className={fieldCls}
                  value={entSlitUm}
                  onChange={(e) => setEntSlitUm(Number(e.target.value))}
                />
              </label>
              <label className="grid gap-1 text-xs text-slate-700">
                出射狭缝 / µm（可留空不编造）
                <input
                  type="text"
                  placeholder="留空=unknown"
                  className={fieldCls}
                  value={exitSlitUm}
                  onChange={(e) => setExitSlitUm(e.target.value)}
                />
              </label>
              <div className="sm:col-span-2">
                <button
                  type="button"
                  disabled={pending}
                  onClick={runDeriveOptics}
                  className="rounded bg-indigo-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-indigo-700 disabled:opacity-50"
                >
                  估算仪器通带与分辨率
                </button>
              </div>
              {derivedOptics && (
                <div className="rounded bg-indigo-50 p-2.5 text-xs text-indigo-900 sm:col-span-2">
                  <div>
                    倒线色散：
                    {derivedOptics.reciprocal_linear_dispersion_nm_per_mm.value?.toFixed(3)} nm/mm ·
                    狭缝通带：{derivedOptics.slit_bandpass_nm.value?.toFixed(4)} nm · 衍射极限：
                    {derivedOptics.diffraction_limit_nm.value?.toFixed(4)} nm ·{' '}
                    <strong>
                      估算 FWHM：{derivedOptics.estimated_fwhm_nm.value?.toFixed(4)} nm
                    </strong>
                  </div>
                  <div className="mt-1 text-[11px] text-indigo-700">
                    {derivedOptics.approximation_notes.join('；')}
                  </div>
                </div>
              )}
            </div>
          )}

          {inputTab === 'json' && (
            <div className="grid gap-2">
              <div className="flex flex-wrap items-center gap-2">
                <input
                  type="text"
                  aria-label="保存配置ID"
                  className="w-44 rounded border border-slate-300 px-2 py-1 text-xs"
                  value={saveId}
                  onChange={(e) => setSaveId(e.target.value)}
                />
                <button
                  type="button"
                  disabled={pending}
                  onClick={saveCustomConfig}
                  className="rounded bg-slate-800 px-2.5 py-1 text-xs text-white hover:bg-slate-700"
                >
                  保存配置到工作区
                </button>
                {(presets?.saved_configs.length ?? 0) > 0 && (
                  <select
                    aria-label="加载已存配置"
                    className="rounded border border-slate-300 px-2 py-1 text-xs"
                    defaultValue=""
                    onChange={(e) => loadSavedConfig(e.target.value)}
                  >
                    <option value="">加载已存配置…</option>
                    {presets?.saved_configs.map((c) => (
                      <option key={c.config_id} value={c.config_id}>
                        {c.config_id} ({c.kind})
                      </option>
                    ))}
                  </select>
                )}
              </div>
              <textarea
                aria-label="虚拟仪器配置JSON"
                rows={8}
                className="w-full rounded border border-slate-300 font-mono text-xs p-2"
                value={jsonText}
                onChange={(e) => setJsonText(e.target.value)}
              />
            </div>
          )}

          <label className="mt-3 flex items-center gap-2 text-xs text-slate-700">
            <input type="checkbox" checked={saveArtifacts}
              onChange={(e) => setSaveArtifacts(e.target.checked)} />
            保存完整科研产物
          </label>
          <div className="mt-3 flex flex-wrap gap-2">
            <button
              type="button"
              disabled={pending}
              onClick={() => runObserve(false)}
              className="rounded bg-blue-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-blue-700 disabled:opacity-50"
            >
              重新求解物理并运行观测
            </button>
            <button
              type="button"
              disabled={pending || !physicsIsCurrent}
              onClick={() => runObserve(true)}
              className="rounded bg-emerald-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-emerald-700 disabled:opacity-50"
            >
              仅切换/重算仪器观测（复用物理源谱）
            </button>
          </div>
        </section>
      </div>

      {error && (
        <div className="rounded border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
          {error}
        </div>
      )}
      {message && (
        <div className="rounded border border-emerald-200 bg-emerald-50 px-3 py-2 text-xs text-emerald-800">
          {message}
        </div>
      )}

      {observeResult && (
        <section className={cardCls}>
          <div className="mb-2 flex flex-wrap items-center gap-2 text-xs">
            <span className="rounded bg-slate-900 px-2 py-0.5 font-medium text-white">
              能力等级：{observeResult.capability_level}
            </span>
            <span
              className={`rounded px-2 py-0.5 font-medium ${
                observeResult.kinetics_recomputed
                  ? 'bg-amber-100 text-amber-800'
                  : 'bg-emerald-100 text-emerald-800'
              }`}
            >
              {observeResult.kinetics_recomputed ? '已重算物理源谱' : '复用已有物理源谱（未重算动力学）'}
            </span>
            <span className="rounded bg-slate-100 px-2 py-0.5 text-slate-700">
              calibrated_absolute_counts={String(observeResult.calibrated_absolute_counts)}
            </span>
            <span className="rounded bg-slate-100 px-2 py-0.5 font-mono text-[11px] text-slate-600">
              spectrum={observeResult.spectrum_sha256.slice(0, 19)}…
            </span>
          </div>
          <p className="text-xs text-slate-600">{observeResult.scientific_scope}</p>
          {!physicsIsCurrent && (
            <p className="text-xs text-amber-800">下方观测对应上次物理输入。</p>
          )}
          {observeResult.applicability_notes.map((message) => (
            <p key={message} className="text-xs text-amber-800">{message}</p>
          ))}
          {observeResult.degradation_reasons.length > 0 && (
            <div className="mt-2 rounded bg-amber-50 px-2.5 py-1.5 text-xs text-amber-900">
              参数缺失/降级说明：{observeResult.degradation_reasons.join('；')}
            </div>
          )}
        </section>
      )}

      {curves && (
        <section className={cardCls}>
          <h3 className="mb-2 text-sm font-semibold text-slate-900">
            {transientResult ? `源谱快照，t = ${(transientResult.spectrum_time_s * 1e6).toPrecision(4)} µs` : '物理本征谱与出射谱'}
            {' '}（W m⁻² sr⁻¹ nm⁻¹，完整点数 {curves.full_point_count}）
          </h3>
          {mixedModel && (
            <p className="mb-2 text-xs text-slate-700">
              独立布居叠加 · {mixedModel === 'exact_3pi_intermediate_coupling_matrix'
                ? 'N₂ 三重态精细结构参考谱' : 'N₂ Hund case (b) 自旋求和'}
            </p>
          )}
          <SpectrumChart
            x={curves.wavelength_nm}
            physicalXAxis
            showLegend
            series={[
              { name: '本征谱', data: curves.intrinsic_W_m2_sr_nm, color: '#94a3b8' },
              { name: '出射谱', data: curves.emergent_W_m2_sr_nm, color: '#2563eb' },
              ...Object.entries(curves.species_W_m2_sr_nm).map(([name, data], i) => ({
                name, data, color: i === 0 ? '#A75425' : '#275D7F', dash: i === 0 ? '6 3' : '2 3',
              })),
              ...(curves.convolved_W_m2_sr_nm
                ? [{ name: '仪器线型作用后', data: curves.convolved_W_m2_sr_nm, color: '#dc2626' }]
                : []),
            ]}
          />
        </section>
      )}

      {transientResult && <TransientPopulationView source={transientResult} />}

      {gateMean && (
        <section className={cardCls}>
          <h3 className="mb-2 text-sm font-semibold text-slate-900">ICCD 门内平均谱（W m⁻² sr⁻¹ nm⁻¹）</h3>
          <SpectrumChart x={gateMean.wavelength_nm} physicalXAxis showLegend series={[
            { name: '门内平均出射谱', data: gateMean.emergent_W_m2_sr_nm, color: '#2563eb' },
            ...(gateMean.convolved_W_m2_sr_nm
              ? [{ name: '仪器线型作用后', data: gateMean.convolved_W_m2_sr_nm, color: '#A75425', dash: '6 3' }]
              : []),
          ]} />
        </section>
      )}

      {observeResult && timeResolved && (
        <TimeBinView key={observeResult.config_sha256} axis={observeResult.observation_axis_nm}
          totals={observeResult.expected_observation} counts={timeResolved} />
      )}

      {physicsResult?.missing_physics.length ? (
        <details className={cardCls}>
          <summary className="text-sm font-medium text-slate-900">模型未覆盖的物理过程</summary>
          <ul className="mt-2 list-disc pl-5 text-xs text-slate-700">
            {physicsResult.missing_physics.map((name) => <li key={name}>{name}</li>)}
          </ul>
        </details>
      ) : null}

      {observeResult && (
        <div className="grid gap-4 lg:grid-cols-2">
          <section className={cardCls}>
            <h3 className="mb-2 text-sm font-semibold text-slate-900">
              {iccdReadout ? 'ICCD 增益后线性期望（计数）' : `虚拟观测输出（${observeResult.observation_unit}）`}
            </h3>
            <SpectrumChart
              x={observeResult.observation_axis_nm}
              physicalXAxis
              series={[
                { name: '期望观测', data: observeResult.expected_observation, color: '#0f766e' },
                ...(!iccdReadout && observeResult.sampled_observation
                  ? [
                      {
                        name: '随机噪声采样',
                        data: observeResult.sampled_observation,
                        color: '#ea580c',
                      },
                    ]
                  : []),
              ]}
            />
            {iccdReadout && (
              <div className="mt-4 space-y-2">
                <p className="text-xs text-slate-700">
                  达到满阱的期望通道数 {iccdReadout.expected_full_well_mask.filter(Boolean).length}
                  {iccdReadout.sampled_saturated_mask && (
                    <>，抽样饱和通道数 {iccdReadout.sampled_saturated_mask.filter(Boolean).length}</>
                  )}
                </p>
                {observeResult.sampled_observation && (
                  <>
                    <h4 className="text-sm font-semibold text-slate-900">ICCD ADC 量化读数（按满阱标尺换算为计数）</h4>
                    <SpectrumChart x={observeResult.observation_axis_nm} physicalXAxis series={[
                      { name: 'ADC 读数', data: observeResult.sampled_observation, color: '#A75425' },
                    ]} />
                  </>
                )}
              </div>
            )}
          </section>

          <section className={cardCls}>
            <h3 className="mb-2 text-sm font-semibold text-slate-900">参数来源与溯源审计</h3>
            <div className="max-h-80 overflow-y-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-slate-200 text-slate-500">
                    <th className="py-1 pr-2">参数</th>
                    <th className="py-1">来源类型</th>
                    <th className="py-1">本次用途</th>
                  </tr>
                </thead>
                <tbody>
                  {Object.entries(observeResult.provenance_summary).map(([key, src]) => (
                    <tr key={key} className="border-b border-slate-100">
                      <td className="py-1 pr-2 font-mono text-slate-800">{key}</td>
                      <td className="py-1">
                        <span
                          className={`rounded px-1.5 py-0.5 text-[11px] ${
                            src === 'unknown'
                              ? 'bg-amber-100 text-amber-800'
                              : src === 'physics_estimated'
                                ? 'bg-indigo-100 text-indigo-800'
                                : src === 'measured' || src === 'calibrated'
                                  ? 'bg-emerald-100 text-emerald-800'
                                  : 'bg-slate-100 text-slate-700'
                          }`}
                        >
                          {src}
                        </span>
                      </td>
                      <td className="py-1">{{
                        operator: '参与计算', identity_only: '配置身份', inactive: '本次未使用',
                      }[observeResult.parameter_roles[key]] ?? '—'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        </div>
      )}
      {observeResult?.run_id && (
        <section className={cardCls}>
          <h3 className="text-sm font-semibold text-slate-900">科研产物 · {observeResult.run_id}</h3>
          <ul className="mt-2 flex flex-wrap gap-4 text-sm">
            {Object.entries(observeResult.artifacts).map(([name, url]) => (
              <li key={name}><a href={url} className="text-blue-800 underline" download>{name}</a></li>
            ))}
          </ul>
        </section>
      )}
    </div>
  )
}

function TransientPopulationView({ source }: { source: TransientSourcePreview }) {
  const states = Object.keys(source.population_by_state_m3)
  const [selected, setSelected] = useState(states.find((name) => name !== 'ar-i-ground') ?? states[0])
  const state = source.population_by_state_m3[selected] ? selected : states[0]
  return (
    <section className={cardCls}>
      <h3 className="mb-2 text-sm font-semibold text-slate-900">瞬态 Ar I 能级布居（m⁻³，{source.method}）</h3>
      <label className="mb-2 block max-w-sm text-xs text-slate-700">
        能级
        <select className={fieldCls} value={state} onChange={(e) => setSelected(e.target.value)}>
          {states.map((name) => <option key={name} value={name}>{source.state_labels[name] ?? name}</option>)}
        </select>
      </label>
      <SpectrumChart x={source.time_s.map((value) => value * 1e6)} xLabel="时间 / µs"
        physicalXAxis series={[{ name: source.state_labels[state] ?? state,
          data: source.population_by_state_m3[state], color: '#275D7F' }]} />
    </section>
  )
}

function TimeBinView({ axis, totals, counts }: { axis: number[]; totals: number[]; counts: TimeResolvedCounts }) {
  const [index, setIndex] = useState(() => totals.reduce((best, value, i) => value > totals[best] ? i : best, 0))
  const sampled = counts.sampled_counts_by_wavelength_and_bin?.[index]
  return (
    <section className={cardCls}>
      <h3 className="mb-2 text-sm font-semibold text-slate-900">PMT/MCS 原生时间箱计数</h3>
      <label className="mb-2 block max-w-sm text-xs text-slate-700">
        扫描设定波长 / nm
        <select className={fieldCls} value={index} onChange={(e) => setIndex(Number(e.target.value))}>
          {axis.map((value, i) => <option key={value} value={i}>{value.toPrecision(8)}</option>)}
        </select>
      </label>
      <p className="mb-2 text-xs text-slate-600">
        触发延迟 {(counts.trigger_delay_s * 1e6).toPrecision(4)} µs，抖动标准差 {(counts.trigger_jitter_std_s * 1e6).toPrecision(4)} µs
      </p>
      <SpectrumChart x={counts.time_bin_centers_s.map((value) => value * 1e6)} xLabel="时间箱中心 / µs"
        physicalXAxis showLegend series={[
          { name: '期望计数', data: counts.expected_counts_by_wavelength_and_bin[index], color: '#275D7F' },
          ...(sampled ? [{ name: '随机采样计数', data: sampled, color: '#A75425', dash: '6 3' }] : []),
        ]} />
    </section>
  )
}
