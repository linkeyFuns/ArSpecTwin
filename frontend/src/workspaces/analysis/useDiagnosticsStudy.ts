import { useEffect, useRef, useState } from 'react'
import { SyntheticDiagnosticStudyRequestDefaults } from '../../api/generated/api.generated.ts'
import { useWorkbench } from '../../hooks/useWorkbench.ts'
import type { LineIdentificationResult, SyntheticStudyResult } from '../../types/diagnostics.ts'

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
  const { state: { analysis }, controller } = useWorkbench()
  const { status, statusError } = analysis
  const [inputError, setInputError] = useState<string | null>(null)
  const [identification, setIdentification] = useState<{
    source: SyntheticStudyResult; pending: boolean;
    result: LineIdentificationResult | null; error: string | null;
  } | null>(null)
  const identificationSeq = useRef(0)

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
    void controller.refreshDiagnosticsStatus()
  }, [controller])

  const readDraft = () => {
    try {
      return {
        request: {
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
        },
        error: null,
      }
    } catch (err: unknown) {
      return { request: null, error: err instanceof Error ? err.message : String(err) }
    }
  }

  const draft = readDraft()
  const study = analysis.study?.scope === task && draft.request &&
    JSON.stringify(draft.request) === JSON.stringify(analysis.study.request) ? analysis.study : null
  const result = study?.result ?? null
  const running = study?.pending ?? false
  const runError = study?.error ?? (draft.error ? inputError : null)
  const lineId = result && identification?.source === result ? identification : null
  const lineIdResult = lineId?.result ?? null
  const identifyError = lineId?.error ?? null
  const identifying = lineId?.pending ?? false

  const runStudy = async () => {
    setInputError(draft.error)
    if (!draft.request) return
    identificationSeq.current += 1
    setIdentification(null)
    await controller.runSyntheticStudy(draft.request, task)
  }

  const runLineIdentification = async () => {
    if (!result || !study) return
    const sequence = ++identificationSeq.current
    const current = { source: result, pending: true, result: null, error: null }
    setIdentification(current)
    try {
      const data = await controller.identifyStudyLines({
        wavelength_nm: result.wavelength_nm,
        intensity: result.observed_counts,
        wavelength_medium: 'vacuum',
        min_prominence: 25.0,
        match_tolerance_policy: 'resolution_scaled',
        instrument_fwhm_nm: study.request.ilsf_fwhm_nm,
      })
      if (sequence === identificationSeq.current) {
        setIdentification({ ...current, pending: false, result: data })
      }
    } catch (err: unknown) {
      if (sequence === identificationSeq.current) {
        setIdentification({
          ...current, pending: false, error: err instanceof Error ? err.message : '谱线识别失败',
        })
      }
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
