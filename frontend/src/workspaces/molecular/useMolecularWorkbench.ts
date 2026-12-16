import { useEffect, useState } from 'react'
import { requestJson } from '../../api/client'
import { N2SPSRequestDefaults, type ApiSchemas } from '../../types/api.generated'

type WorkbenchStatus = ApiSchemas['WorkbenchV07StatusResponse']
type N2SPSResult = ApiSchemas['N2SPSResponse']
type ArN2MixedResult = ApiSchemas['ArN2MixedResponse']
type TransientHiPIMSResult = ApiSchemas['TransientHiPIMSResponse']
type SubView = 'n2' | 'mixed' | 'transient'

export function useMolecularWorkbench() {
  const [status, setStatus] = useState<WorkbenchStatus | null>(null)
  const [subView, setSubView] = useState<SubView>('n2')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  // N2 SPS controls
  const [n2Trot, setN2Trot] = useState<number>(N2SPSRequestDefaults.rotational_temperature_K)
  const [n2Fwhm, setN2Fwhm] = useState<number>(N2SPSRequestDefaults.ilsf_fwhm_nm)
  const [n2Medium, setN2Medium] = useState<'air' | 'vacuum'>(N2SPSRequestDefaults.wavelength_medium)
  const [n2Triplet, setN2Triplet] = useState<boolean>(N2SPSRequestDefaults.compare_triplet_reference)
  const [n2Diag, setN2Diag] = useState<boolean>(N2SPSRequestDefaults.run_trot_diagnostic)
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
    const controller = new AbortController()
    requestJson('GET /api/workbench-v07/status', { signal: controller.signal })
      .then(setStatus)
      .catch((cause: unknown) => {
        if (!controller.signal.aborted) setError(cause instanceof Error ? cause.message : String(cause))
      })
    return () => controller.abort()
  }, [])

  const runN2 = async () => {
    setBusy(true)
    setError(null)
    try {
      const body = await requestJson('POST /api/workbench-v07/n2-sps', {
        body: {
          rotational_temperature_K: n2Trot,
          ilsf_fwhm_nm: n2Fwhm,
          wavelength_medium: n2Medium,
          band_ids: ['n2-sps-0-0', 'n2-sps-0-1', 'n2-sps-0-2'],
          compare_triplet_reference: n2Triplet,
          run_trot_diagnostic: n2Diag,
        },
      })
      setN2Result(body)
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : String(cause))
    } finally {
      setBusy(false)
    }
  }

  const runMixed = async () => {
    setBusy(true)
    setError(null)
    try {
      const body = await requestJson('POST /api/workbench-v07/ar-n2-mixed', {
        body: {
          n2_rotational_temperature_K: mixTrot,
          ilsf_fwhm_nm: mixFwhm,
          wavelength_medium: 'air',
          n2_use_triplet_reference: mixUseTriplet,
        },
      })
      setMixResult(body)
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : String(cause))
    } finally {
      setBusy(false)
    }
  }

  const runTransient = async () => {
    setBusy(true)
    setError(null)
    try {
      const body = await requestJson('POST /api/workbench-v07/transient-hipims', {
        body: {
          kinetics_model: kineticsModel,
          method: odeMethod,
          pulse_width_us: pulseWidthUs,
          peak_te_eV: peakTe,
          gate_width_us: gateWidthUs,
          bin_count: binCount,
          trigger_jitter_std_us: jitterUs,
        },
      })
      setTrResult(body)
      setSelectedLineIdx(0)
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : String(cause))
    } finally {
      setBusy(false)
    }
  }


  return {
    status, error, subView, setSubView, setError,
    n2: {
      busy, n2Trot, setN2Trot, n2Fwhm, setN2Fwhm, n2Medium,
      setN2Medium, n2Triplet, setN2Triplet, n2Diag, setN2Diag, n2Result,
      runN2,
    },
    mixed: {
      busy, mixTrot, setMixTrot, mixFwhm, setMixFwhm, mixUseTriplet,
      setMixUseTriplet, mixResult, runMixed,
    },
    transient: {
      busy, kineticsModel, setKineticsModel, odeMethod, setOdeMethod, pulseWidthUs,
      setPulseWidthUs, peakTe, setPeakTe, gateWidthUs, setGateWidthUs, binCount,
      setBinCount, jitterUs, setJitterUs, selectedLineIdx, setSelectedLineIdx, trResult,
      runTransient,
    },
  }
}

export type MolecularWorkbenchState = ReturnType<typeof useMolecularWorkbench>
