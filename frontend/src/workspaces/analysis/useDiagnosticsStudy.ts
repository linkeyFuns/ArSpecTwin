import { useEffect, useState } from 'react'
import { requestJson } from '../../api/client.ts'
import { SyntheticDiagnosticStudyRequestDefaults } from '../../api/generated/api.generated.ts'
import type { DiagnosticsStatus, LineIdentificationResult, SyntheticStudyResult } from '../../types/diagnostics.ts'

export type DiagnosticsTask = 'analysis' | 'design'

const defaults = SyntheticDiagnosticStudyRequestDefaults

const parseFiniteNumber = (raw: string, label: string): number => {
  const trimmed = raw.trim()
  if (trimmed.length === 0) throw new Error(`${label} 不能为空`)
  const parsed = Number(trimmed)
  if (!Number.isFinite(parsed)) throw new Error(`${label} 必须是有限数值（支持科学计数法如 5e12）`)
  return parsed
}

export function useDiagnosticsStudy(task: DiagnosticsTask) {
  const [status, setStatus] = useState<DiagnosticsStatus | null>(null)
  const [statusError, setStatusError] = useState<string | null>(null)
  const [running, setRunning] = useState(false)
  const [runError, setRunError] = useState<string | null>(null)
  const [result, setResult] = useState<SyntheticStudyResult | null>(null)
  const [identifying, setIdentifying] = useState(false)
  const [identifyError, setIdentifyError] = useState<string | null>(null)
  const [lineIdResult, setLineIdResult] = useState<LineIdentificationResult | null>(null)

  const [wlMin, setWlMin] = useState(String(defaults.wavelength_min_nm))
  const [wlMax, setWlMax] = useState(String(defaults.wavelength_max_nm))
  const [pixels, setPixels] = useState(String(defaults.pixel_count))
  const [ilsfFwhm, setIlsfFwhm] = useState(String(defaults.ilsf_fwhm_nm))
  const [trueTexc, setTrueTexc] = useState(String(defaults.true_excitation_temperature_eV))
  const [trueCol, setTrueCol] = useState(String(defaults.true_upper_column_density_m2))
  const [trueSigma, setTrueSigma] = useState(String(defaults.true_intrinsic_gaussian_sigma_pm))
  const [initTexc, setInitTexc] = useState(String(defaults.initial_excitation_temperature_eV))
  const [initCol, setInitCol] = useState(String(defaults.initial_upper_column_density_m2))
  const [initSigma, setInitSigma] = useState(String(defaults.initial_intrinsic_gaussian_sigma_pm))
  const [includeNoise, setIncludeNoise] = useState<boolean>(defaults.include_noise)
  const [seed, setSeed] = useState(String(defaults.random_seed))
  const [includeDesign, setIncludeDesign] = useState<boolean>(task === 'design' || defaults.include_experiment_design)

  useEffect(() => {
    const controller = new AbortController()
    requestJson('GET /api/diagnostics/status', { signal: controller.signal })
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
        pixel_count: parseFiniteNumber(pixels, '像素数'),
        ilsf_fwhm_nm: parseFiniteNumber(ilsfFwhm, 'ILSF FWHM'),
        true_excitation_temperature_eV: parseFiniteNumber(trueTexc, '真值 T_exc'),
        true_upper_column_density_m2: parseFiniteNumber(trueCol, '真值 N_upper'),
        true_intrinsic_gaussian_sigma_pm: parseFiniteNumber(trueSigma, '真值 σ_int'),
        initial_excitation_temperature_eV: parseFiniteNumber(initTexc, '初值 T_exc'),
        initial_upper_column_density_m2: parseFiniteNumber(initCol, '初值 N_upper'),
        initial_intrinsic_gaussian_sigma_pm: parseFiniteNumber(initSigma, '初值 σ_int'),
        include_noise: includeNoise,
        random_seed: parseFiniteNumber(seed, '随机种子'),
        include_experiment_design: includeDesign,
      }
      const data = await requestJson('POST /api/diagnostics/synthetic-study', { body: payload })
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
      const data = await requestJson('POST /api/diagnostics/identify-lines', {
        body: {
          wavelength_nm: result.wavelength_nm,
          intensity: result.observed_counts,
          wavelength_medium: 'vacuum',
          min_prominence: 25.0,
          match_tolerance_policy: 'resolution_scaled',
          instrument_fwhm_nm: fwhm,
        },
      })
      setLineIdResult(data)
    } catch (err: unknown) {
      setIdentifyError(err instanceof Error ? err.message : '谱线识别失败')
    } finally {
      setIdentifying(false)
    }
  }

  return {
    status, statusError, result, lineIdResult,
    form: {
      status, running, runError, result, identifying, identifyError, wlMin, setWlMin, wlMax,
      setWlMax, pixels, setPixels, ilsfFwhm, setIlsfFwhm, trueTexc, setTrueTexc, trueCol,
      setTrueCol, trueSigma, setTrueSigma, initTexc, setInitTexc, initCol, setInitCol,
      initSigma, setInitSigma, includeNoise, setIncludeNoise, seed, setSeed, includeDesign,
      setIncludeDesign, runStudy, runLineIdentification,
    },
  }
}

export type DiagnosticsFormState = ReturnType<typeof useDiagnosticsStudy>['form']
