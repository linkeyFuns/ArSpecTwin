import assert from 'node:assert/strict'
import { test } from 'node:test'

import {
  activateInstrumentForSource,
  editInstrument,
  instrumentParameterEvidence,
  invalidateDerivedBandpass,
  synchronizeNominalInstrument,
  withPreviousEvidence,
  withTrackedValue,
} from '../src/utils/instrumentEvidence.ts'
import type { TrackedParameter, VirtualInstrumentConfig } from '../src/types/instrument.ts'

const calibrated: TrackedParameter = {
  value: 0.12,
  unit: 'nm',
  source: 'calibrated',
  source_ref: 'software-fixture',
  uncertainty: 0.001,
  valid_wavelength_nm: [400, 420],
  is_assumption: false,
  reviewed: true,
}
const config: VirtualInstrumentConfig = {
  config_id: 'provenance-fixture',
  label: '合成测试配置',
  mode: 'calibrated',
  kind: 'array_spectrometer',
  band_min_nm: 400,
  band_max_nm: 420,
  n_channels: 128,
  ilsf_fwhm_nm: calibrated,
}

test('manual override clears active calibration and keeps the original evidence once', () => {
  assert.equal(withTrackedValue(calibrated, 0.12, 'nm'), calibrated)
  const manual = withTrackedValue(calibrated, 0.3, 'nm')
  assert.deepEqual(manual, {
    value: 0.3,
    unit: 'nm',
    source: 'user_defined',
    is_assumption: true,
    reviewed: false,
    previous_evidence: calibrated,
  })
  const edited = editInstrument(config, { ilsf_fwhm_nm: manual })
  assert.equal(edited.mode, 'parametric')
  assert.equal(config.mode, 'calibrated')
  assert.equal(instrumentParameterEvidence(manual), '用户输入 · 原标定已失效')
  assert.deepEqual(withTrackedValue(manual, 0.4, 'nm').previous_evidence, calibrated)
  assert.equal(editInstrument(config, { ilsf_fwhm_nm: calibrated }), config)
})

test('derived evidence and loaded originals keep their own source and validity', () => {
  const estimated: TrackedParameter = {
    value: 0.246813579,
    unit: 'nm',
    source: 'physics_estimated',
    source_ref: 'grating_equation_path_b',
    reviewed: false,
    is_assumption: true,
  }
  const derived = withPreviousEvidence(calibrated, estimated)
  assert.deepEqual(derived, { ...estimated, previous_evidence: calibrated })
  const restored = structuredClone(config)
  assert.equal(restored.ilsf_fwhm_nm?.reviewed, true)
  assert.equal(restored.ilsf_fwhm_nm?.previous_evidence, undefined)
  const preset = { ...estimated, source: 'preset' as const, source_ref: 'published-preset' }
  assert.equal(instrumentParameterEvidence(preset), '预设默认')
  assert.equal(instrumentParameterEvidence({ ...preset, source: 'literature' }), '文献')
})

test('overriding a freshly calibrated result records that calibration instead of its prior preset', () => {
  const recalibrated = {
    ...calibrated,
    value: 0.25,
    previous_evidence: { value: 0.2, unit: 'nm', source: 'preset' as const },
  }
  const edited = withTrackedValue(recalibrated, 0.3, 'nm')
  assert.equal(edited.previous_evidence?.value, 0.25)
  assert.equal(instrumentParameterEvidence(edited), '用户输入 · 原标定已失效')
})

test('saved and calibrated wavelength coordinates survive a source medium change', () => {
  const air = { wavelength_medium: 'air', source_min_nm: 400, source_max_nm: 420 } as const
  const withCurve: VirtualInstrumentConfig = {
    ...config,
    wavelength_medium: 'vacuum',
    relative_response: {
      wavelength_nm: [400, 410, 420], values: [0.1, 0.9, 0.1],
      source: 'calibrated', source_ref: 'software-fixture', reviewed: true, is_assumption: false,
    },
  }
  const active = activateInstrumentForSource(withCurve, air)
  assert.equal(active.config, withCurve)
  assert.match(active.notice, /保留原波长介质/)
  assert.equal(synchronizeNominalInstrument(withCurve, air), withCurve)

  const nominal: VirtualInstrumentConfig = {
    ...config, mode: 'parametric', wavelength_medium: 'vacuum',
    ilsf_fwhm_nm: { value: 0.12, unit: 'nm', source: 'preset' },
  }
  assert.equal(synchronizeNominalInstrument(nominal, air).wavelength_medium, 'air')
  assert.equal(activateInstrumentForSource(nominal, air).config, nominal)

  const varyingBandwidth: VirtualInstrumentConfig = {
    ...nominal,
    ilsf_fwhm_end_nm: { value: 0.31, unit: 'nm', source: 'user_defined', is_assumption: true },
  }
  assert.equal(synchronizeNominalInstrument(varyingBandwidth, air), varyingBandwidth)

  const previousCalibration = editInstrument({ ...config, wavelength_medium: 'vacuum' }, {
    ilsf_fwhm_nm: withTrackedValue(calibrated, 0.30, 'nm'),
  })
  assert.equal(previousCalibration.mode, 'parametric')
  assert.equal(synchronizeNominalInstrument(previousCalibration, air), previousCalibration)
})

test('varying-width ILSF keeps its physical coordinates when the observation window changes', () => {
  const varying: VirtualInstrumentConfig = {
    ...config,
    ilsf_fwhm_end_nm: {
      value: 0.31, unit: 'nm', source: 'calibrated', source_ref: 'software-fixture',
      is_assumption: false, reviewed: true,
    },
  }
  const shrunk = editInstrument(varying, { band_min_nm: 405 })
  assert.equal(shrunk.mode, 'parametric')
  assert.deepEqual(shrunk.ilsf_fwhm_domain_nm, [400, 420])
  assert.equal(shrunk.ilsf_fwhm_nm, varying.ilsf_fwhm_nm)
  assert.equal(shrunk.ilsf_fwhm_end_nm, varying.ilsf_fwhm_end_nm)

  const expanded = editInstrument(varying, { band_max_nm: 440 })
  assert.deepEqual(expanded.ilsf_fwhm_domain_nm, [400, 420])
  const second = editInstrument(shrunk, { band_max_nm: 410 })
  assert.deepEqual(second.ilsf_fwhm_domain_nm, [400, 420])

  const offsetEdit = editInstrument(varying, {
    wavelength_offset_nm: { value: 1.5, unit: 'nm', source: 'user_defined', is_assumption: true },
  })
  assert.deepEqual(offsetEdit.ilsf_fwhm_domain_nm, [400, 420])
  assert.equal(offsetEdit.ilsf_fwhm_end_nm?.source, 'calibrated')

  const userVarying = editInstrument(
    {
      ...varying,
      mode: 'parametric',
      ilsf_fwhm_nm: { value: 0.12, unit: 'nm', source: 'user_defined', is_assumption: true },
    },
    { band_min_nm: 405 },
  )
  assert.deepEqual(userVarying.ilsf_fwhm_domain_nm, [400, 420])
  assert.equal(userVarying.ilsf_fwhm_nm?.source, 'user_defined')
  assert.equal(userVarying.ilsf_fwhm_nm?.is_assumption, true)

  const fixed: VirtualInstrumentConfig = { ...config, mode: 'parametric' }
  assert.equal(editInstrument(fixed, { band_min_nm: 405 }).ilsf_fwhm_domain_nm, undefined)
  const introduced = editInstrument(fixed, { ilsf_fwhm_end_nm: varying.ilsf_fwhm_end_nm })
  assert.deepEqual(introduced.ilsf_fwhm_domain_nm, [400, 420])

  const explicit: VirtualInstrumentConfig = {
    ...varying, ilsf_fwhm_domain_nm: [398, 424],
  }
  assert.deepEqual(editInstrument(explicit, { band_min_nm: 405 }).ilsf_fwhm_domain_nm, [398, 424])
  assert.equal(
    editInstrument(explicit, { ilsf_fwhm_end_nm: null }).ilsf_fwhm_domain_nm,
    null,
  )
  assert.equal(
    editInstrument(explicit, { band_min_nm: 405, ilsf_fwhm_domain_nm: null }).ilsf_fwhm_domain_nm,
    null,
  )
  const conflictingPatch = editInstrument(explicit, {
    ilsf_fwhm_nm: { unit: 'nm', source: 'unknown' },
    ilsf_fwhm_domain_nm: [390, 430],
  })
  assert.equal(conflictingPatch.ilsf_fwhm_domain_nm, null)
  assert.equal(
    editInstrument(fixed, { ilsf_fwhm_domain_nm: [390, 430] }).ilsf_fwhm_domain_nm,
    null,
  )

  const derivedWithDomain: VirtualInstrumentConfig = {
    ...fixed,
    wavelength_medium: 'vacuum',
    ilsf_fwhm_domain_nm: [400, 420],
    ilsf_fwhm_nm: {
      value: 0.15, unit: 'nm', source: 'physics_estimated',
      source_ref: 'workbench_source_window_grating', is_assumption: true,
    },
  }
  const invalidated = invalidateDerivedBandpass(derivedWithDomain)
  assert.equal(invalidated?.ilsf_fwhm_nm?.source, 'unknown')
  assert.equal(invalidated?.ilsf_fwhm_domain_nm, null)
})
