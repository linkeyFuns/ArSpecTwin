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

export function hasWavelengthDependentIlsf(config: VirtualInstrumentConfig): boolean {
  const start = config.ilsf_fwhm_nm?.value
  const end = config.ilsf_fwhm_end_nm?.value
  return start != null && end != null && end !== start
}

export function physicalIlsfDomain(config: VirtualInstrumentConfig): [number, number] {
  const offset = config.wavelength_offset_nm?.value ?? 0
  return [config.band_min_nm + offset, config.band_max_nm + offset]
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
  let next: VirtualInstrumentConfig = { ...config, ...patch }
  const touchesWindowOrWidth =
    patch.band_min_nm !== undefined ||
    patch.band_max_nm !== undefined ||
    patch.wavelength_offset_nm !== undefined ||
    patch.ilsf_fwhm_nm !== undefined ||
    patch.ilsf_fwhm_end_nm !== undefined
  const widthsEdited = patch.ilsf_fwhm_nm !== undefined || patch.ilsf_fwhm_end_nm !== undefined
  // A declared domain is only valid alongside a numeric start width and a varying
  // width curve; width invalidation or a switch to a fixed width retires it.
  if (
    patch.ilsf_fwhm_domain_nm === undefined &&
    next.ilsf_fwhm_domain_nm != null &&
    (next.ilsf_fwhm_nm?.value == null || (widthsEdited && !hasWavelengthDependentIlsf(next)))
  ) {
    next = { ...next, ilsf_fwhm_domain_nm: null }
  }
  // Moving the observation window or offset must not rebind a varying-width ILSF
  // to different wavelengths: record the pre-edit physical coordinates while the
  // result stays wavelength-dependent, or anchor a newly introduced varying-width
  // ramp to the current window. Values and evidence are never rewritten.
  if (
    touchesWindowOrWidth &&
    patch.ilsf_fwhm_domain_nm === undefined &&
    next.ilsf_fwhm_domain_nm == null &&
    hasWavelengthDependentIlsf(next)
  ) {
    const domain = hasWavelengthDependentIlsf(config)
      ? physicalIlsfDomain(config)
      : physicalIlsfDomain(next)
    if (domain[1] > domain[0]) next = { ...next, ilsf_fwhm_domain_nm: domain }
  }
  return {
    ...next,
    mode: config.mode === 'calibrated' ? 'parametric' : config.mode,
  }
}

export const WORKBENCH_OPTICS_SOURCE = 'workbench_source_window_grating'
export const INSTRUMENT_MEDIUM_MISMATCH = '仪器保留原波长介质。请选用同介质仪器或调整源谱介质。'

export function instrumentMediumMismatch(
  config: VirtualInstrumentConfig, window: ScientificModelSpec['spectral_representation'],
): boolean {
  return config.kind !== 'ideal_spectrum' &&
    (config.wavelength_medium ?? 'vacuum') !== (window.wavelength_medium ?? 'vacuum')
}

function hasWavelengthEvidence(field: unknown): boolean {
  return field !== null && typeof field === 'object' && 'source' in field && (
    ('valid_wavelength_nm' in field && field.valid_wavelength_nm != null) ||
    ('reviewed' in field && field.reviewed === true) ||
    field.source === 'measured' || field.source === 'calibrated'
  )
}

export function synchronizeNominalInstrument(
  config: VirtualInstrumentConfig, window: ScientificModelSpec['spectral_representation'],
): VirtualInstrumentConfig {
  if (!instrumentMediumMismatch(config, window)) return config
  // A flat, unreviewed preset declares a constant simulation assumption in the chosen medium.
  // A varying response or evidence with a wavelength domain has physical coordinates to preserve.
  const hasBoundCurve = [config.relative_response, config.quantum_efficiency].some((curve) =>
    curve && (curve.source !== 'preset' || curve.reviewed || curve.is_assumption === false ||
      curve.values.some((value) => value !== curve.values[0])),
  )
  const hasBoundEvidence = Object.values(config).some((field: unknown) =>
    hasWavelengthEvidence(field) || (field !== null && typeof field === 'object' &&
      'previous_evidence' in field && hasWavelengthEvidence(field.previous_evidence)),
  )
  const hasVariableWidth = config.ilsf_fwhm_end_nm?.value != null &&
    config.ilsf_fwhm_end_nm.value !== config.ilsf_fwhm_nm?.value
  if (config.mode === 'calibrated' || hasBoundCurve || hasVariableWidth || hasBoundEvidence || config.valid_wavelength_nm ||
    config.optics_geometry || (config.wavelength_offset_nm?.value ?? 0) !== 0) return config
  return editInstrument(config, { wavelength_medium: window.wavelength_medium ?? 'vacuum' })
}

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
  const mediumMismatch = window !== undefined && instrumentMediumMismatch(config, window)
  const optics = config.optics_geometry
  const windowDerived = optics?.source_ref === WORKBENCH_OPTICS_SOURCE ||
    config.ilsf_fwhm_nm?.source_ref === WORKBENCH_OPTICS_SOURCE
  const unreferenced = hasUnreferencedBandpass(config)
  const stale = unreferenced || (windowDerived && !mediumMismatch && (!window || !optics ||
    optics.reference_wavelength_nm !== (window.source_min_nm + window.source_max_nm) / 2))
  const active = stale ? (invalidateDerivedBandpass(config) ?? config) : config
  return {
    config: active,
    opticsGeometry: opticsGeometryInput(config),
    notice: [mediumMismatch ? INSTRUMENT_MEDIUM_MISMATCH : '', unreferenced
      ? '旧仪器配置的推导带宽缺少来源和参考波长，请重新推导。'
      : stale ? '光学推导与当前源谱不匹配，请重新推导。' : ''].filter(Boolean).join(' '),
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
