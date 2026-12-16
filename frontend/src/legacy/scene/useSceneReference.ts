import { useEffect, useState, type FormEvent } from 'react'
import { requestJson } from '../../api/client'
import type { ApiSchemas } from '../../types/api.generated'
type LabPlasma = ApiSchemas['LabPlasma']

type LabStatus = ApiSchemas['SceneLabStatus']
type RunResult = ApiSchemas['SceneLabResult']

export function useSceneReference() {
  const [status, setStatus] = useState<LabStatus | null>(null)
  const [population, setPopulation] = useState<LabPlasma['population_mode']>('boltzmann_neutral_gas')
  const [instrument, setInstrument] = useState<'array' | 'sr430'>('array')
  const [presetId, setPresetId] = useState('array-standard')
  const [broadening, setBroadening] = useState<LabPlasma['broadening_mode']>('doppler_gas_temperature')
  const [species, setSpecies] = useState('neutral')
  const [sample, setSample] = useState(false)
  const [pending, setPending] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [result, setResult] = useState<RunResult | null>(null)

  const presets = (status?.instrument_presets ?? []).filter((item) => item.kind === instrument)
  const activePreset = presets.find((item) => item.preset_id === presetId) ?? presets[0] ?? null
  const pNum = (key: string, fallback: number) => {
    const raw = activePreset?.parameters[key]
    return typeof raw === 'number' ? raw : fallback
  }
  const pStr = (key: string, fallback: string) => {
    const raw = activePreset?.parameters[key]
    return typeof raw === 'string' ? raw : fallback
  }

  function switchInstrument(next: 'array' | 'sr430') {
    setInstrument(next)
    const first = (status?.instrument_presets ?? []).find((item) => item.kind === next)
    setPresetId(first ? first.preset_id : next === 'array' ? 'array-standard' : 'sr430-standard')
  }

  useEffect(() => {
    const controller = new AbortController()
    requestJson('GET /api/scene-lab/status', { signal: controller.signal }).then(setStatus)
      .catch((cause: unknown) => {
        if (!controller.signal.aborted) setError(cause instanceof Error ? cause.message : '无法读取场景数据')
      })
    return () => controller.abort()
  }, [])

  async function execute(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const num = (name: string) => Number(form.get(name))
    const band = (prefix: string) => ({ min_nm: num(prefix + 'Min'), max_nm: num(prefix + 'Max') })
    const seed = form.has('sample') ? num('seed') : null
    const str = (name: string, fallback: string) => {
      const value = form.get(name)
      return typeof value === 'string' && value.trim().length > 0 ? value.trim() : fallback
    }
    const observation: ApiSchemas['SceneLabRequest']['instrument'] = instrument === 'array'
      ? {
          kind: instrument,
          ...band('det'),
          random_seed: seed,
          instrument_label: str('instrumentLabel', 'scene-lab-vacuum-synthetic-array/1'),
          exposure_s: num('exposure'),
          fwhm_nm: num('resolution'),
          fwhm_end_nm: num('fwhmEnd'),
          ilsf_lorentz_fraction: num('lorentzFraction'),
          pixels: num('pixels'),
          response_start: num('responseStart'),
          response_end: num('responseEnd'),
          conversion_counts_m2_sr_per_joule: num('conversion'),
          dark_rate_counts_s: num('darkRate'),
          read_noise_std_counts: num('readNoise'),
          full_well_counts: num('fullWell'),
          adc_bits: num('adcBits'),
          nonlinearity_curvature: num('nonlinearity'),
        }
      : {
          kind: instrument,
          ...band('det'),
          random_seed: seed,
          instrument_label: str('instrumentLabel', 'scene-lab-synthetic-sr430/1'),
          grating: num('grating') as ApiSchemas['LabScan']['grating'],
          entrance_slit_um: num('entranceSlit'),
          exit_slit_um: num('exitSlit'),
          passband_nm: num('resolution'),
          setpoints: num('points'),
          bin_width_s: num('binWidth'),
          bin_count: num('bins'),
          time_zero_s: num('timeZero'),
          windows: num('windows'),
          quantum_efficiency_start: num('qeStart'),
          quantum_efficiency_end: num('qeEnd'),
          collection_etendue_m2_sr: num('etendue'),
          monochromator_transmission: num('transmission'),
          wavelength_offset_pm: num('wavelengthOffset'),
          dark_rate_counts_s: num('darkRate'),
          maximum_linear_rate_counts_s: num('maxLinearRate'),
          synthetic_test_only: true,
        }
    const plasma: LabPlasma = {
      population_mode: population,
      excitation_temperature_eV: num('temperature'),
      ...(population === 'boltzmann_neutral_gas'
        ? { neutral_argon_density_m3: num('density'), line_of_sight_m: num('path') }
        : { total_upper_column_density_m2: num('column') }),
      gas_temperature_K: num('gasTemperature'),
      broadening_mode: broadening,
      ...(broadening === 'manual' ? { intrinsic_gaussian_sigma_pm: num('sigma'),
        intrinsic_lorentz_hwhm_pm: num('gamma') } : {}),
      self_absorption_mode: form.has('slab') ? 'boltzmann_lower_levels' : 'none',
      include_ar_ii: species === 'mixed',
      ...(species === 'mixed' ? { ar_ii_ion_fraction: num('ionFraction'),
        ar_ii_excitation_temperature_eV: num('ionTemperature') } : {}),
      wavelength_min_nm: num('lineMin'),
      wavelength_max_nm: num('lineMax'),
    }
    setPending(true)
    setError(null)
    setResult(null)
    try {
      setResult(await requestJson('POST /api/scene-lab/run', {
        body: {
          wavelength_medium: 'vacuum', plasma,
          source_domain: band('source'), source_sampling_fwhm_nm: num('sampling'),
          instrument: observation,
        },
      }))
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : '场景计算失败')
    } finally {
      setPending(false)
    }
  }

  return { status, error, result, form: {
  status, population, setPopulation, instrument, setPresetId, broadening,
  setBroadening, species, setSpecies, sample, setSample, pending,
  presets, activePreset, pNum, pStr, switchInstrument, execute,
  } }
}

export type SceneFormState = ReturnType<typeof useSceneReference>['form']
