import type { TrackedParameter, VirtualInstrumentConfig } from '../types/instrument.ts'
import type { ScientificModelSpec } from '../types/scientific-model.ts'

export function withPreviousEvidence(
  previous: TrackedParameter | null | undefined,
  next: TrackedParameter,
): TrackedParameter {
  if (!previous) return next
  const { previous_evidence: earlier, ...activeEvidence } = previous
  const historical = previous.source === 'calibrated' || previous.source === 'measured'
    ? activeEvidence
    : earlier ?? (previous.source !== 'unknown' && previous.source !== 'user_defined'
      ? activeEvidence : null)
  return historical ? { ...next, previous_evidence: historical } : next
}

export function withTrackedValue(
  previous: TrackedParameter | null | undefined,
  value: number,
  unit: string,
): TrackedParameter {
  if (previous && previous.value === value && previous.unit === unit) return previous
  return withPreviousEvidence(previous, {
    value,
    unit,
    source: 'user_defined',
    is_assumption: true,
    reviewed: false,
  })
}

export function editInstrument(
  config: VirtualInstrumentConfig,
  patch: Partial<VirtualInstrumentConfig>,
): VirtualInstrumentConfig {
  const changed = Object.keys(patch).some((field) => {
    const key = field as keyof VirtualInstrumentConfig
    return config[key] !== patch[key]
  })
  if (!changed) return config
  return {
    ...config,
    ...patch,
    mode: config.mode === 'calibrated' ? 'parametric' : config.mode,
  }
}

export const WORKBENCH_OPTICS_SOURCE = 'workbench_source_window_grating'

export function opticsGeometryInput(config: VirtualInstrumentConfig) {
  if (!config.optics_geometry) return undefined
  const { reference_wavelength_nm: _reference, ...geometry } = config.optics_geometry
  return geometry
}

function hasUnreferencedBandpass(config: VirtualInstrumentConfig): boolean {
  const fwhm = config.ilsf_fwhm_nm
  return Boolean(fwhm?.value != null && fwhm.source === 'physics_estimated' &&
    !fwhm.source_ref?.trim() && !config.optics_geometry)
}

export function activateInstrumentForSource(
  config: VirtualInstrumentConfig, window: ScientificModelSpec['spectral_representation'] | undefined,
) {
  const medium = window?.wavelength_medium ?? 'vacuum'
  const optics = config.optics_geometry
  const windowDerived = optics?.source_ref === WORKBENCH_OPTICS_SOURCE ||
    config.ilsf_fwhm_nm?.source_ref === WORKBENCH_OPTICS_SOURCE
  const unreferenced = hasUnreferencedBandpass(config)
  const stale = unreferenced || (windowDerived && (!window || !optics ||
    (config.wavelength_medium ?? 'vacuum') !== medium ||
    optics.reference_wavelength_nm !== (window.source_min_nm + window.source_max_nm) / 2))
  const active = stale ? (invalidateDerivedBandpass(config) ?? config) : config
  return {
    config: window ? editInstrument(active, { wavelength_medium: medium }) : active,
    opticsGeometry: opticsGeometryInput(config),
    notice: unreferenced
      ? '旧仪器配置的推导带宽缺少来源和参考波长，请重新推导。'
      : stale ? '光学推导与当前源谱不匹配，请重新推导。' : '',
  }
}

export function invalidateDerivedBandpass(config: VirtualInstrumentConfig | null): VirtualInstrumentConfig | null {
  if (config && (config.ilsf_fwhm_nm?.source_ref === WORKBENCH_OPTICS_SOURCE ||
    hasUnreferencedBandpass(config))) {
    return editInstrument(config, {
      optics_geometry: null,
      ilsf_fwhm_nm: withPreviousEvidence(config.ilsf_fwhm_nm, { unit: 'nm', source: 'unknown' }),
    })
  }
  return config?.optics_geometry?.source_ref === WORKBENCH_OPTICS_SOURCE
    ? editInstrument(config, { optics_geometry: null })
    : config
}

const SOURCE_LABELS: Record<TrackedParameter['source'], string> = {
  ideal: '理想模型',
  preset: '预设默认',
  user_defined: '用户输入',
  manufacturer_spec: '制造商规格',
  literature: '文献',
  physics_estimated: '物理推导',
  measured: '测量',
  calibrated: '标定',
  unknown: '未知',
}

export function instrumentParameterEvidence(parameter?: TrackedParameter | null): string {
  if (!parameter) return SOURCE_LABELS.unknown
  const current = SOURCE_LABELS[parameter.source]
  const previous = parameter.previous_evidence
  if (previous?.source === 'calibrated') return `${current} · 原标定已失效`
  return previous ? `${current} · 历史来源 ${SOURCE_LABELS[previous.source]}` : current
}
