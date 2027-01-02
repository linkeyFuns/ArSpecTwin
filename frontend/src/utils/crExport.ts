import type { CRResearchResult, CRSavedRun } from '../types/crResearch.ts'
import { slabTransfer } from './crResearch.ts'

export function saveFile(name: string, content: string, type: string): void {
  const url = URL.createObjectURL(new Blob([content], { type }))
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = name
  anchor.click()
  window.setTimeout(() => URL.revokeObjectURL(url), 1000)
}

export function saveCsvForResult(
  result: CRResearchResult,
  table: string,
  columns: string[],
  rows: Array<Array<string | number | null | undefined>>,
): void {
  const csv = [columns, ...rows].map((row) => row.map((value) => {
    if (value === null || value === undefined) return ''
    if (typeof value === 'number') return String(value)
    const text = /^[=+\-@\t\r\n]/.test(value) ? "'" + value : value
    return '"' + text.replaceAll('"', '""') + '"'
  }).join(',')).join('\r\n')
  saveFile(`${result.model_id}-${result.observation_identity.slice(0, 12)}-${table}.csv`, csv, 'text/csv;charset=utf-8')
}

export function downloadCRJson(result: CRResearchResult): void {
  saveFile(
    `${result.model_id}-${result.observation_identity.slice(0, 12)}.json`,
    JSON.stringify(result, null, 2),
    'application/json',
  )
}

export function downloadSavedCRSummary(run: CRSavedRun): void {
  const { result: _result, ...summary } = run
  saveFile(
    `${run.model_id}-${run.id}-summary.json`,
    JSON.stringify(summary, null, 2),
    'application/json',
  )
}

export function downloadCRPopulationsCsv(result: CRResearchResult): void {
  saveCsvForResult(
    result,
    'populations',
    ['level_id', 'population_m3'],
    Object.entries(result.populations_m3),
  )
}

export function downloadCRLinesCsv(result: CRResearchResult): void {
  const slab = slabTransfer(result)
  const radiance = slab === 'uniform_slab_isolated_v1' ? 'emergent_isolated_radiance_W_m2_sr'
    : slab === 'uniform_slab_grid_v1' ? 'optically_thin_radiance_W_m2_sr' : 'radiance_W_m2_sr'
  const emission = slab === 'uniform_slab_isolated_v1' && !result.forward?.emissivity_basis
    ? 'emergent_radiance_per_path_W_m3_sr' : 'emission_W_m3_sr'
  saveCsvForResult(
    result,
    'lines',
    ['transition_id', 'upper_level_id', 'lower_level_id', 'wavelength_nm', 'wavelength_medium',
      'einstein_a_s', radiance, emission, 'vacuum_center_in_window_nm', 'species'],
    (result.lines ?? []).map((line) => [
      line.transition_id,
      line.upper_level_id,
      line.lower_level_id,
      line.wavelength_nm,
      line.wavelength_medium,
      line.einstein_a_s,
      line.radiance_W_m2_sr,
      line.emission_W_m3_sr,
      line.vacuum_center_nm,
      line.species,
    ]),
  )
}

export function downloadCRSourceCsv(result: CRResearchResult): void {
  const slab = slabTransfer(result)
  const legacySlab = slab !== null && !result.forward?.emissivity_basis
  const radiance = slab ? 'emergent_radiance_W_m2_sr_nm' : 'radiance_W_m2_sr_nm'
  const emission = legacySlab ? 'emergent_radiance_per_path_W_m3_sr_nm' : 'emissivity_W_m3_sr_nm'
  const components = Object.entries(result.forward?.species_radiance_W_m2_sr_nm ?? {})
  const continuum = result.optical_diagnostics?.continuum
  const emComponents = Object.entries(result.forward?.species_emissivity_W_m3_sr_nm ?? {})
  saveCsvForResult(
    result,
    'source',
    ['vacuum_wavelength_nm', radiance, emission, 'relative_to_total_peak',
      ...components.map(([species]) => `${species}_W_m2_sr_nm`),
      ...emComponents.map(([species]) => `${species}${legacySlab ? '_emergent_radiance_per_path' : ''}_W_m3_sr_nm`),
      ...(continuum ? ['free_free_W_m2_sr_nm', 'approximate_free_bound_W_m2_sr_nm'] : [])],
    result.theory_wavelength_nm.map((nm, index) => [
      nm, result.theory_radiance_W_m2_sr_nm[index],
      result.forward?.emissivity_W_m3_sr_nm?.[index],
      result.forward?.relative_to_total_peak?.[index],
      ...components.map(([, values]) => values[index]),
      ...emComponents.map(([, values]) => values[index]),
      ...(continuum ? [continuum.free_free_W_m2_sr_nm[index], continuum.approximate_free_bound_W_m2_sr_nm[index]] : []),
    ]),
  )
}

export function downloadCRInstrumentCsv(result: CRResearchResult): void {
  const speciesCounts = Object.entries(result.forward?.species_instrument_expected_counts ?? {})
  saveCsvForResult(
    result,
    'instrument',
    [
      'vacuum_pixel_center_nm',
      'expected_uncalibrated_count',
      ...speciesCounts.map(([species]) => `${species}_expected_uncalibrated_count`),
    ],
    result.instrument_pixel_nm.map((nm, index) => [
      nm,
      result.instrument_expected_counts[index],
      ...speciesCounts.map(([, values]) => values[index]),
    ]),
  )
}


export function downloadCROpticalDepthCsv(result: CRResearchResult): void {
  const depth = result.optical_diagnostics?.line_depth
  if (!depth) return
  saveCsvForResult(result, 'line-depth', ['transition_id', 'vacuum_center_nm', 'signed_optical_depth'],
    depth.transition_ids.map((id, index) => [id, depth.vacuum_centers_nm[index], depth.signed_line_center_depth[index]]))
}
