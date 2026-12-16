import { useEffect, useState } from 'react'
import { requestJson } from '../../api/client'
import {
  ArN2SourceConditionsDefaults,
  M2MaxwellianSourceConditionsDefaults,
  VirtualLabPresetsResponseDefaults,
  VirtualObserveRequestDefaults,
  VirtualPhysicsRequestDefaults,
  VirtualTransientConditionsDefaults,
  type ApiSchemas,
} from '../../types/api.generated'
import type {
  ArIIAbundance, ModelCapability, SourceRequest, SourceResult, SourceMode,
  TabulatedEEDF, TransientDrive,
} from '../../types/simulation'
import type {
  DerivedOptics, ObservationResult, VirtualInstrumentConfig, VirtualPresets,
} from '../../types/instrument'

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

const syntheticDrive = JSON.stringify({
  time_s: [0, 10e-6, 18e-6, 35e-6, 80e-6],
  electron_temperature_eV: [1, 1, 3.8, 1, 1],
  electron_density_m3: [1e14, 1e14, 5e17, 5e14, 1e14],
  neutral_argon_density_m3: 1e21,
  line_of_sight_m: 0.05,
}, null, 2)

const sourceDefaults = VirtualPhysicsRequestDefaults
const initialPreset = VirtualLabPresetsResponseDefaults.default_source_preset_id
const crDefaults = M2MaxwellianSourceConditionsDefaults

export function useVirtualLab() {
  const [presets, setPresets] = useState<VirtualPresets | null>(null)
  const [capabilities, setCapabilities] = useState<ModelCapability[]>([])
  const [quantities, setQuantities] = useState<NonNullable<ApiSchemas['VirtualCapabilitiesResponse']['physical_quantities']>>([])
  const [speciesMode, setSpeciesMode] = useState<SourceMode>(initialPreset)
  const [sourceMinNm, setSourceMinNm] = useState<number>(sourceDefaults.source_min_nm)
  const [sourceMaxNm, setSourceMaxNm] = useState<number>(sourceDefaults.source_max_nm)
  const [samplingFwhmNm, setSamplingFwhmNm] = useState<number>(sourceDefaults.source_sampling_fwhm_nm)
  const [texcEv, setTexcEv] = useState<number>(sourceDefaults.excitation_temperature_eV)
  const [tgasK, setTgasK] = useState<number>(sourceDefaults.gas_temperature_K)
  const [populationMode, setPopulationMode] = useState<
    'boltzmann_upper_column' | 'boltzmann_neutral_gas'
  >(sourceDefaults.population_mode)
  const [neutralArDensity, setNeutralArDensity] = useState<number>(sourceDefaults.neutral_argon_density_m3)
  const [losM, setLosM] = useState<number>(sourceDefaults.line_of_sight_m)
  const [colDensity, setColDensity] = useState<number>(sourceDefaults.total_upper_column_density_m2)
  const [arIiTexcEv, setArIiTexcEv] = useState<number>(sourceDefaults.ar_ii_excitation_temperature_eV)
  const [arIiAbundance, setArIiAbundance] = useState<ArIIAbundance>({ kind: 'density_ratio', value: sourceDefaults.ar_ii_ion_fraction })
  const [convertedAbundance, setConvertedAbundance] = useState<ArIIAbundance | null>(null)
  const displayedAbundance = convertedAbundance ?? arIiAbundance
  const [arIiUpperColumnRatio, setArIiUpperColumnRatio] = useState<number>(sourceDefaults.ar_ii_ion_fraction)
  const [savePhysicsArtifacts, setSavePhysicsArtifacts] = useState(false)
  const [n2TrotK, setN2TrotK] = useState<number>(sourceDefaults.n2_rotational_temperature_K)
  const [n2ColDensity, setN2ColDensity] = useState<number>(sourceDefaults.n2_upper_v0_column_density_m2)
  const [arPopulations, setArPopulations] = useState({
    ar_blend_population_m3: Number(ArN2SourceConditionsDefaults.ar_blend_population_m3),
    ar_isolated_population_m3: Number(ArN2SourceConditionsDefaults.ar_isolated_population_m3),
  })
  const [mixedTriplet, setMixedTriplet] = useState(false)
  const [driveText, setDriveText] = useState(syntheticDrive)
  const [transientMethod, setTransientMethod] = useState<'Radau' | 'BDF'>(VirtualTransientConditionsDefaults.method)
  const isTransient = speciesMode === 'transient_ar_i'
  const isMixed = speciesMode === 'ar_n2'
  const [crConditions, setCrConditions] = useState({
    electron_density_m3: Number(crDefaults.electron_density_m3),
    neutral_argon_density_m3: Number(crDefaults.neutral_argon_density_m3),
    beta_1s4: Number(crDefaults.beta_1s4),
    beta_1s2: Number(crDefaults.beta_1s2),
  })
  const [electronTemperatureEv, setElectronTemperatureEv] = useState<number>(crDefaults.electron_temperature_eV)
  const [eedfText, setEedfText] = useState('')
  const [energyGapConvention, setEnergyGapConvention] = useState<TabulatedEEDF['energy_gap_convention']>('atomic_gap')
  const isCrSource = speciesMode === 'm2_cr' || speciesMode === 'm2_eedf'

  const [instrumentEnabled, setInstrumentEnabled] = useState<boolean>(VirtualObserveRequestDefaults.instrument_enabled)
  const [inputTab, setInputTab] = useState<'quick' | 'advanced' | 'json'>('quick')
  const [activeConfig, setActiveConfig] = useState<VirtualInstrumentConfig | null>(null)
  const scanning = activeConfig?.kind === 'scanning_monochromator' ||
    activeConfig?.kind === 'pmt_mcs_time_resolved'
  const capability = capabilities.find((entry) => entry.preset_id === speciesMode)
  const matchingPresets = presets?.builtin_presets.filter((preset) => (
    capability?.supported_instrument_kinds.includes(preset.kind)
  )) ?? []
  const [jsonText, setJsonText] = useState('')
  const [saveId, setSaveId] = useState('custom-virtual-01')
  const [sampleSeedEnabled, setSampleSeedEnabled] = useState(false)
  const [saveArtifacts, setSaveArtifacts] = useState(false)
  const [randomSeed, setRandomSeed] = useState(20261214)

  // Path B optics inputs
  const opticsDefaults = VirtualLabPresetsResponseDefaults.grating_defaults
  const [groovesMm, setGroovesMm] = useState<number>(opticsDefaults.groove_density_lines_per_mm)
  const [orderM, setOrderM] = useState<number>(opticsDefaults.diffraction_order)
  const [focalM, setFocalM] = useState<number>(opticsDefaults.focal_length_m)
  const [fNumber, setFNumber] = useState<number>(opticsDefaults.f_number)
  const [entSlitUm, setEntSlitUm] = useState<number>(opticsDefaults.entrance_slit_um)
  const [exitSlitUm, setExitSlitUm] = useState('')
  const [derivedOptics, setDerivedOptics] = useState<DerivedOptics | null>(null)

  const [physicsResult, setPhysicsResult] = useState<SourceResult | null>(null)
  const [cachedPhysicsPayload, setCachedPhysicsPayload] = useState<string | null>(null)
  const [observeResult, setObserveResult] = useState<ObservationResult | null>(null)
  const [pending, setPending] = useState(false)
  const [message, setMessage] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  const reloadPresets = async () => {
    const data = await requestJson('GET /api/scene-lab/virtual/presets')
    setPresets(data)
  }

  useEffect(() => {
    let active = true
    Promise.all([
      requestJson('GET /api/scene-lab/virtual/presets'),
      requestJson('GET /api/scene-lab/virtual/capabilities'),
    ]).then(([data, registry]) => {
      if (!active) return
      setPresets(data)
      setCapabilities(registry.capabilities ?? [])
      setQuantities(registry.physical_quantities ?? [])
      const preset = data.workbench_presets?.find((item) => item.preset_id === data.default_source_preset_id)
      const config = data.builtin_presets.find((item) => item.config_id === preset?.default_instrument_id)
      if (!preset || !config) return
      setSpeciesMode(preset.preset_id)
      setSourceMinNm(preset.source_window_nm[0])
      setSourceMaxNm(preset.source_window_nm[1])
      const adapted = {
        ...config,
        band_min_nm: preset.instrument_window_nm[0],
        band_max_nm: preset.instrument_window_nm[1],
      }
      setActiveConfig(adapted)
      setJsonText(JSON.stringify(adapted, null, 2))
    }).catch((e: unknown) => {
      if (active) setError(e instanceof Error ? e.message : String(e))
    })
    return () => {
      active = false
    }
  }, [])

  const onSpeciesChange = (next: SourceMode) => {
    const preset = presets?.workbench_presets?.find((item) => item.preset_id === next)
    const nextCapability = capabilities.find((entry) => entry.preset_id === next)
    if (!preset || !nextCapability) return
    setSpeciesMode(next)
    setPhysicsResult(null)
    setObserveResult(null)
    setSourceMinNm(preset.source_window_nm[0])
    setSourceMaxNm(preset.source_window_nm[1])
    const changedRegime = capability?.temporal_regime !== nextCapability.temporal_regime
    const keepConfig = !changedRegime && activeConfig &&
      nextCapability.supported_instrument_kinds.includes(activeConfig.kind)
    const config = keepConfig
      ? activeConfig
      : presets?.builtin_presets.find((item) => item.config_id === preset.default_instrument_id)
    if (config) {
      updateConfig({
        ...config,
        band_min_nm: preset.instrument_window_nm[0],
        band_max_nm: preset.instrument_window_nm[1],
      })
      if (!keepConfig) {
        setInputTab('quick')
        if (changedRegime) setInstrumentEnabled(VirtualObserveRequestDefaults.instrument_enabled)
      }
    }
  }

  const updateConfig = (next: VirtualInstrumentConfig) => {
    setActiveConfig(next)
    setJsonText(JSON.stringify(next, null, 2))
  }

  const selectPreset = async (presetId: string) => {
    const found = presets?.builtin_presets.find((p) => p.config_id === presetId)
    if (!found) return
    setPending(true)
    setError(null)
    try {
      const config = await requestJson('POST /api/scene-lab/virtual/adapt-instrument-window', {
        body: { source_min_nm: sourceMinNm, source_max_nm: sourceMaxNm, instrument: found },
      })
      updateConfig(config)
      setInstrumentEnabled(found.kind !== 'ideal_spectrum')
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setPending(false)
    }
  }

  const eedfDistribution = speciesMode === 'm2_eedf' ? parseJsonObject(eedfText) : null
  const transientDrive = isTransient ? parseJsonObject(driveText) : null
  const physicsPayload: SourceRequest = {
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
      ? { ...eedfDistribution, ...crConditions, energy_gap_convention: energyGapConvention } as TabulatedEEDF
      : null,
    ar_n2: isMixed ? {
      ...arPopulations,
      n2_rotational_temperature_K: n2TrotK,
      n2_upper_v0_column_density_m2: n2ColDensity,
      n2_use_triplet_reference: mixedTriplet,
    } : null,
    transient: transientDrive ? { drive: transientDrive as TransientDrive, method: transientMethod } : null,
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
      const data = await requestJson('POST /api/scene-lab/virtual/convert-ar-ii-abundance', { body: arIiAbundance })
      setConvertedAbundance(data)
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
      const data = await requestJson('POST /api/scene-lab/virtual/synthesize', { body: { ...physicsPayload, save_artifacts: savePhysicsArtifacts } })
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
      const data = await requestJson('POST /api/scene-lab/virtual/observe', { body: payload })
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
      const geometry = {
        groove_density_lines_per_mm: groovesMm,
        diffraction_order: orderM,
        focal_length_m: focalM,
        f_number: fNumber,
        entrance_slit_um: entSlitUm,
        exit_slit_um: exitSlitUm.trim() ? Number(exitSlitUm) : null,
      }
      const data = await requestJson('POST /api/scene-lab/virtual/derive-optics-for-source', {
        body: { source_min_nm: sourceMinNm, source_max_nm: sourceMaxNm, geometry },
      })
      setDerivedOptics(data)
      const width = scanning ? data.slit_bandpass_nm : data.estimated_fwhm_nm
      if (activeConfig && activeConfig.kind !== 'ideal_spectrum' && width.value != null) {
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
      const saved = await requestJson('POST /api/scene-lab/virtual/configs', { body: { config_id: saveId, config: parsed } })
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
      const loaded = await requestJson('GET /api/scene-lab/virtual/configs/{config_id}', {
        params: { config_id: configId },
      })
      updateConfig(loaded.config)
      setInstrumentEnabled(loaded.config.kind !== 'ideal_spectrum')
      setMessage(`已加载用户保存的仪器配置：${configId}`)
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      setPending(false)
    }
  }

  return {
    source: {
      speciesMode, sourceMinNm, setSourceMinNm, sourceMaxNm, setSourceMaxNm, samplingFwhmNm,
      setSamplingFwhmNm, texcEv, setTexcEv, tgasK, setTgasK, populationMode, setPopulationMode,
      neutralArDensity, setNeutralArDensity, losM, setLosM, colDensity, setColDensity,
      arIiTexcEv, setArIiTexcEv, setArIiAbundance, setConvertedAbundance, displayedAbundance,
      arIiUpperColumnRatio, setArIiUpperColumnRatio, savePhysicsArtifacts,
      setSavePhysicsArtifacts, n2TrotK, setN2TrotK, n2ColDensity, setN2ColDensity,
      arPopulations, setArPopulations, mixedTriplet, setMixedTriplet, driveText, setDriveText,
      transientMethod, setTransientMethod, isTransient, isMixed, crConditions, setCrConditions,
      electronTemperatureEv, setElectronTemperatureEv, eedfText, setEedfText,
      energyGapConvention, setEnergyGapConvention, isCrSource, physicsResult, pending,
      physicsIsCurrent, changeAbundanceKind, runSynthesizeOnly,
    },
    instrument: {
      presets, instrumentEnabled, setInstrumentEnabled, inputTab, setInputTab, activeConfig,
      scanning, matchingPresets, jsonText, setJsonText, saveId, setSaveId, sampleSeedEnabled,
      setSampleSeedEnabled, saveArtifacts, setSaveArtifacts, randomSeed, setRandomSeed,
      groovesMm, setGroovesMm, orderM, setOrderM, focalM, setFocalM, fNumber, setFNumber,
      entSlitUm, setEntSlitUm, exitSlitUm, setExitSlitUm, derivedOptics, observeResult,
      pending, updateConfig, selectPreset, physicsIsCurrent, runObserve, runDeriveOptics,
      saveCustomConfig, loadSavedConfig,
    },
    page: {
      presets, speciesMode, capability, onSpeciesChange, physicsResult, observeResult,
      physicsIsCurrent, error, message,
    },
    sweep: {
      physics: physicsPayload,
      candidates: matchingPresets,
      parameter: presets?.workbench_presets?.find((entry) => entry.preset_id === speciesMode)?.sweep_parameter,
      quantities,
    },
  }
}

export type VirtualLabState = ReturnType<typeof useVirtualLab>
