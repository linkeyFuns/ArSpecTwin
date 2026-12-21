import assert from 'node:assert/strict'
import { describe, it } from 'node:test'
import { WORKSPACES } from '../src/app/navigation/workspaces.ts'
import {
  createInitialWorkbenchState,
  createWorkbenchController,
  workbenchReducer,
  type WorkbenchState,
} from '../src/hooks/workbenchState.ts'

interface RecordedCall {
  method: string
  url: string
  body: unknown
}

type MockResponse = { status?: number; json: unknown }

function makeHarness(
  responder: (method: string, url: string, body: unknown) => MockResponse | Promise<MockResponse>,
) {
  let state: WorkbenchState = createInitialWorkbenchState()
  const calls: RecordedCall[] = []
  const fetchImpl = (async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input)
    const method = init?.method ?? 'GET'
    const body = typeof init?.body === 'string' ? JSON.parse(init.body) : undefined
    calls.push({ method, url, body })
    const res = await responder(method, url, body)
    const status = res.status ?? 200
    return new Response(JSON.stringify(res.json), {
      status,
      headers: { 'Content-Type': 'application/json' },
    })
  }) as typeof fetch

  const controller = createWorkbenchController(
    () => state,
    (action) => {
      state = workbenchReducer(state, action)
    },
    { fetchImpl },
  )
  return { getState: () => state, controller, calls }
}

const SAMPLE_AR_I_SPEC = {
  preset_id: 'ar_i',
  temporal_regime: 'steady_state',
  species_composition: { species: ['Ar I'], coupling_regime: 'single_species' },
  population_model: {
    kind: 'boltzmann_upper_column',
    excitation_temperature_eV: 1.0,
    total_upper_column_density_m2: 1e15,
  },
  radiation_structure: {
    broadening_mode: 'doppler_gas_temperature',
    gas_temperature_K: 600,
    lorentz_hwhm_m: 0,
    include_continuum: false,
    photon_energy_convention: 'level_energy_difference',
  },
  transfer_model: { mode: 'optically_thin', self_absorption_mode: 'optically_thin' },
  spectral_representation: {
    wavelength_medium: 'vacuum',
    source_min_nm: 740,
    source_max_nm: 820,
    source_sampling_fwhm_nm: 0.05,
  },
}

const SAMPLE_DCMS_SPEC = {
  ...SAMPLE_AR_I_SPEC,
  preset_id: 'ar_i_ar_ii',
  species_composition: { species: ['Ar I', 'Ar II'], coupling_regime: 'independent_superposition' },
  spectral_representation: {
    wavelength_medium: 'air',
    source_min_nm: 200,
    source_max_nm: 1100,
    source_sampling_fwhm_nm: 0.2,
  },
}

const SAMPLE_ARRAY_PRESET = {
  config_id: 'array-standard-v08',
  label: '标准阵列光谱仪',
  mode: 'ideal',
  kind: 'array_spectrometer',
  wavelength_medium: 'vacuum',
  band_min_nm: 745,
  band_max_nm: 815,
  n_channels: 256,
}

describe('V09.1 Frontend 5-Workspace Architecture & Behavior', () => {
  it('exposes strictly five authoritative research workspaces with zero legacy stage labels', () => {
    assert.deepEqual(
      WORKSPACES.map((w) => w.id),
      ['simulation', 'analysis', 'virtual-experiments', 'results', 'system'],
    )
    for (const ws of WORKSPACES) {
      assert.doesNotMatch(ws.label, /\b(M1|M2|D5|D6|V0\.7)\b/i)
    }
  })

  it('bootstraps presets/capabilities, switches ScientificModelSpec templates, and invalidates source cache on parameter edit', async () => {
    const h = makeHarness((method, url) => {
      if (url === '/api/scene-lab/virtual/presets') {
        return {
          json: {
            preset_templates: [
              { template_id: 'ar_i', preset_id: 'ar_i', label: 'Ar I', description: '', category: 'atomic_boltzmann', default_instrument_id: 'array-standard-v08', default_instrument_window_nm: [745, 815] },
              { template_id: 'ar_discharge_dcms', preset_id: 'ar_i_ar_ii', label: 'DCMS', description: '', category: 'discharge_broadband', default_instrument_id: 'array-standard-v08', default_instrument_window_nm: [210, 1090] },
            ],
            builtin_presets: [SAMPLE_ARRAY_PRESET],
            saved_configs: [],
          },
        }
      }
      if (url === '/api/scene-lab/virtual/capabilities') {
        return {
          json: {
            capabilities: [
              { capability_id: 'ar_i_boltzmann_broadband', preset_id: 'ar_i', supported_instrument_kinds: ['array_spectrometer'] },
              { capability_id: 'ar_i_ar_ii_boltzmann_broadband', preset_id: 'ar_i_ar_ii', supported_instrument_kinds: ['array_spectrometer'] },
            ],
            physical_quantities: [{ field_name: 'excitation_temperature_eV', symbol: 'T_exc', unit: 'eV', definition_zh: '激发温度' }],
          },
        }
      }
      if (url === '/api/scene-lab/virtual/preset-spec/ar_i') return { json: SAMPLE_AR_I_SPEC }
      if (url === '/api/scene-lab/virtual/preset-spec/ar_discharge_dcms') return { json: SAMPLE_DCMS_SPEC }
      if (method === 'POST' && url === '/api/scene-lab/virtual/spec/synthesize') {
        return {
          json: {
            physics_cache_id: 'a1b2c3d4e5f6',
            species_mode: 'ar_i',
            wavelength_medium: 'vacuum',
            spectrum_sha256: 'sha256:aaa',
            line_counts: { 'Ar I': 42 },
            scientific_scope: 'test',
            spectrum: { wavelength_nm: [745, 750], intrinsic_W_m2_sr_nm: [0, 1], emergent_W_m2_sr_nm: [0, 1], full_point_count: 2 },
          },
        }
      }
      throw new Error(`unexpected ${method} ${url}`)
    })

    await h.controller.bootstrap()
    assert.equal(h.getState().scientificModel.templateId, 'ar_i')
    assert.equal(h.getState().scientificModel.spec?.preset_id, 'ar_i')

    const synth = await h.controller.synthesizeSource()
    assert.equal(synth?.physics_cache_id, 'a1b2c3d4e5f6')
    assert.equal(h.getState().scientificModel.sourceResult?.physics_cache_id, 'a1b2c3d4e5f6')

    // Verify authoritative /spec/synthesize endpoint was called with ScientificModelSpec (never legacy flat endpoint)
    const synthCall = h.calls.find((c) => c.url === '/api/scene-lab/virtual/spec/synthesize')
    assert.ok(synthCall)
    assert.ok(
      typeof synthCall.body === 'object' && synthCall.body !== null && 'scientific_spec' in synthCall.body,
    )
    assert.equal(h.calls.some((c) => c.url === '/api/scene-lab/virtual/synthesize'), false)

    // Mutating scientific parameter MUST invalidate source cache
    h.controller.updateScientificSpec({
      ...h.getState().scientificModel.spec!,
      spectral_representation: {
        ...h.getState().scientificModel.spec!.spectral_representation,
        source_min_nm: 748,
      },
    })
    assert.equal(h.getState().scientificModel.sourceResult, null)
    assert.equal(h.getState().scientificModel.cachedSpecJson, null)

    // Switching to DCMS broadband preset updates medium to AIR cleanly
    h.controller.updateNumericalOptions({ source_grid_points: 501 })
    await h.controller.loadPresetTemplate('ar_discharge_dcms')
    assert.equal(h.getState().scientificModel.spec?.spectral_representation.wavelength_medium, 'air')
    assert.equal(h.getState().instrument.activeConfig?.wavelength_medium, 'air')
    assert.equal(h.getState().scientificModel.numericalOptions.source_grid_points ?? null, null)
  })

  it('reuses cached physical source when switching instrument config without re-running synthesis', async () => {
    const h = makeHarness((method, url) => {
      if (url === '/api/scene-lab/virtual/preset-spec/ar_i') return { json: SAMPLE_AR_I_SPEC }
      if (method === 'POST' && url === '/api/scene-lab/virtual/spec/synthesize') {
        return {
          json: {
            physics_cache_id: 'feedface1234',
            species_mode: 'ar_i',
            wavelength_medium: 'vacuum',
            spectrum_sha256: 'sha256:src1',
            line_counts: { 'Ar I': 10 },
            scientific_scope: 'test',
            spectrum: { wavelength_nm: [745, 755], intrinsic_W_m2_sr_nm: [1, 2], emergent_W_m2_sr_nm: [1, 2], full_point_count: 2 },
          },
        }
      }
      if (method === 'POST' && url === '/api/scene-lab/virtual/spec/observe') {
        return {
          json: {
            physics_cache_id: 'feedface1234',
            kinetics_recomputed: false,
            species_mode: 'ar_i',
            wavelength_medium: 'vacuum',
            spectrum_sha256: 'sha256:src1',
            observation_sha256: 'sha256:obs1',
            instrument_enabled: true,
            config_id: 'array-standard-v08',
            kind: 'array_spectrometer',
            capability_level: 'relative_spectral_shape',
            observation_axis_nm: [748, 752],
            observation_unit: 'relative_counts',
            expected_observation: [10, 20],
            degradation_reasons: [],
            applicability_notes: [],
          },
        }
      }
      throw new Error(`unexpected ${method} ${url}`)
    })

    await h.controller.loadPresetTemplate('ar_i')
    h.controller.updateInstrumentConfig(SAMPLE_ARRAY_PRESET as never)
    await h.controller.synthesizeSource()

    // Changing instrument channels MUST NOT invalidate cached physical source
    h.controller.updateInstrumentConfig({ ...SAMPLE_ARRAY_PRESET, n_channels: 512 } as never)
    assert.equal(h.getState().scientificModel.sourceResult?.physics_cache_id, 'feedface1234')

    const obs = await h.controller.observeWithInstrument()
    assert.equal(obs?.kinetics_recomputed, false)
    const obsCall = h.calls.find((c) => c.url === '/api/scene-lab/virtual/spec/observe')
    assert.ok(obsCall)
    const obsBody = obsCall.body as Record<string, unknown>
    assert.equal(obsBody.physics_cache_id, 'feedface1234')
    assert.equal(obsBody.require_cached, true)
    assert.equal(obsBody.scientific_spec, null)
    // Only ONE synthesis call occurred
    assert.equal(h.calls.filter((c) => c.url.includes('synthesize')).length, 1)
  })

  it('executes sweep, unified analysis (including N2 molecular-study), results replay, historical archives, and error display with zero legacy API calls', async () => {
    const h = makeHarness((method, url) => {
      if (method === 'POST' && url === '/api/scene-lab/virtual/sweep') {
        return { json: { dataset_id: 'ds-1', physical_synthesis_count: 2, instrument_config_count: 1, total_observations: 2, records: [], leakage_audit: { passed: true }, dataset_sha256: 'sha256:ds' } }
      }
      if (method === 'POST' && url === '/api/diagnostics/molecular-study') {
        return { json: { catalog_id: 'n2', catalog_sha256: 'sha256:n2', wavelength_medium: 'air', band_ids: ['n2-sps-0-0'], band_head_wavelengths_nm: {}, rotational_partition_function: 100, tail_population_fraction: 1e-4, wavelength_nm: [336, 337], case_b_radiance_W_m2_sr_m: [1, 2], triplet_radiance_W_m2_sr_m: [1, 2], triplet_relative_l2_diff: 0.01, trot_diagnostic: { source_model: 'exact_3pi_triplet_reference', fitted_model: 'hund_case_b_spin_summed', true_t_rot_K: 650, estimated_t_rot_K: 652, bias_K: 2, relative_bias: 0.003, reduced_statistic: 1, status: 'converged', applicability_warning: 'ok' }, applicability_notes: [] } }
      }
      if (method === 'POST' && url === '/api/diagnostics/fit-line') {
        return { json: { status: 'fitted', reason_code: null, true_center_nm: 751.5, true_sigma_pm: 25, fitted_center_nm: 751.5, fitted_sigma_pm: 25, objective: 0.1, evaluations: 12, attempts: [], wavelength_nm: [751, 752], observed: [1, 2], fitted: [1, 2] } }
      }
      if (url === '/api/run/workbench-index') {
        return { json: { limit: 20, runs: [{ kind: 'source', run_id: '1234567890ab', archived_at: '2026-12-16T00:00:00Z', artifacts: {} }] } }
      }
      if (url === '/api/history/archives') {
        return { json: { available: true, reason: null, root_relative_path: 'reports', total_archives: 1, archives: [{ archive_id: 'm2_radiative_coverage_20261021_v0.1.0', category: 'm2_historical', relative_path: 'reports/m2_radiative_coverage_20261021_v0.1.0', file_count: 3, evidence_note: '只读' }], reader_version: 'v091_readonly_v1', read_only: true } }
      }
      if (url === '/api/history/archives/m2_radiative_coverage_20261021_v0.1.0') {
        return { json: { summary: { archive_id: 'm2_radiative_coverage_20261021_v0.1.0', category: 'm2_historical', relative_path: 'reports/m2_radiative_coverage_20261021_v0.1.0', file_count: 3, evidence_note: '只读' }, files: [], manifest_preview: null, manifest_sha256: null, preview_truncated: false, reader_version: 'v091_readonly_v1', read_only: true } }
      }
      if (method === 'POST' && url === '/api/scene-lab/virtual/runs/badid/replay') {
        return { status: 422, json: { detail: '运行 ID 必须为 12 位十六进制' } }
      }
      throw new Error(`unexpected ${method} ${url}`)
    })

    await h.controller.runParameterSweep({
      scientific_spec: SAMPLE_AR_I_SPEC as never,
      parameter: 'excitation_temperature_eV',
      values: [0.8, 1.2],
      instruments: [SAMPLE_ARRAY_PRESET as never],
      save_artifacts: false,
    })
    assert.equal(h.getState().observation.sweepResult?.leakage_audit.passed, true)

    await h.controller.runMolecularStudy({ rotational_temperature_K: 650 })
    assert.equal(h.getState().analysis.molecularStudy.result?.trot_diagnostic.status, 'converged')

    await h.controller.fitSingleLine({})
    assert.equal(h.getState().analysis.lineFit.result?.status, 'fitted')

    await h.controller.refreshRunsAndHistory()
    assert.equal(h.getState().runs.runIndex?.runs.length, 1)
    assert.equal(h.getState().runs.historicalCatalog?.total_archives, 1)

    await h.controller.inspectArchive('m2_radiative_coverage_20261021_v0.1.0')
    assert.equal(h.getState().runs.selectedArchive?.summary.archive_id, 'm2_radiative_coverage_20261021_v0.1.0')

    // Error state is surfaced cleanly without throwing
    const failedReplay = await h.controller.replayRun('badid', 'spectrum')
    assert.equal(failedReplay, null)
    assert.match(h.getState().runs.error ?? '', /12 位十六进制/)

    // Verify ZERO calls to retired /api/workbench-v07/* or /api/m1/* or /api/m2/*
    for (const c of h.calls) {
      assert.doesNotMatch(c.url, /^\/api\/(workbench-v07|m1|m2|broadband|portals)\//)
    }
  })

  it('discards stale out-of-order synthesis and observation responses (V0.9.2 C03)', async () => {
    const resolvers: Array<() => void> = []
    let state: WorkbenchState = createInitialWorkbenchState()
    const fetchImpl = (async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input)
      const body = typeof init?.body === 'string' ? JSON.parse(init.body) : undefined
      if (url === '/api/scene-lab/virtual/preset-spec/ar_i') {
        return new Response(JSON.stringify(SAMPLE_AR_I_SPEC), { status: 200 })
      }
      if (url === '/api/scene-lab/virtual/spec/synthesize') {
        const tExc = body?.scientific_spec?.population_model?.excitation_temperature_eV
        if (tExc === 0.8) {
          await new Promise<void>((resolve) => {
            resolvers.push(resolve)
          })
          return new Response(
            JSON.stringify({
              physics_cache_id: 'aaaa00000001',
              species_mode: 'ar_i',
              wavelength_medium: 'vacuum',
              spectrum_sha256: 'sha256:stale-a',
              line_counts: { 'Ar I': 10 },
              scientific_scope: 'stale',
              spectrum: { wavelength_nm: [745, 755], intrinsic_W_m2_sr_nm: [1, 1], emergent_W_m2_sr_nm: [1, 1], full_point_count: 2 },
            }),
            { status: 200 },
          )
        }
        return new Response(
          JSON.stringify({
            physics_cache_id: 'bbbb00000002',
            species_mode: 'ar_i',
            wavelength_medium: 'vacuum',
            spectrum_sha256: 'sha256:fresh-b',
            line_counts: { 'Ar I': 12 },
            scientific_scope: 'fresh',
            spectrum: { wavelength_nm: [745, 755], intrinsic_W_m2_sr_nm: [2, 2], emergent_W_m2_sr_nm: [2, 2], full_point_count: 2 },
          }),
          { status: 200 },
        )
      }
      if (url === '/api/scene-lab/virtual/spec/observe') {
        await new Promise<void>((resolve) => {
          resolvers.push(resolve)
        })
        return new Response(
          JSON.stringify({
            physics_cache_id: 'bbbb00000002',
            kinetics_recomputed: false,
            species_mode: 'ar_i',
            wavelength_medium: 'vacuum',
            spectrum_sha256: 'sha256:fresh-b',
            observation_sha256: 'sha256:stale-obs',
            instrument_enabled: true,
            config_id: 'array-standard-v08',
            kind: 'array_spectrometer',
            capability_level: 'relative_spectral_shape',
            observation_axis_nm: [748, 752],
            observation_unit: 'relative_counts',
            expected_observation: [10, 20],
            degradation_reasons: [],
            applicability_notes: [],
          }),
          { status: 200 },
        )
      }
      throw new Error(`unexpected ${url}`)
    }) as typeof fetch

    const controller = createWorkbenchController(
      () => state,
      (action) => {
        state = workbenchReducer(state, action)
      },
      { fetchImpl },
    )

    await controller.loadPresetTemplate('ar_i')
    controller.updateInstrumentConfig(SAMPLE_ARRAY_PRESET as never)

    // Launch slow synthesis A (T_exc = 0.8 eV)
    controller.updateScientificSpec({
      ...state.scientificModel.spec!,
      population_model: {
        ...state.scientificModel.spec!.population_model,
        excitation_temperature_eV: 0.8,
      } as never,
    })
    const slowSynthA = controller.synthesizeSource()

    // While A is in flight, mutate spec to B (T_exc = 1.4 eV) and complete synthesis B
    controller.updateScientificSpec({
      ...state.scientificModel.spec!,
      population_model: {
        ...state.scientificModel.spec!.population_model,
        excitation_temperature_eV: 1.4,
      } as never,
    })
    assert.equal(state.scientificModel.pending, false)
    const fastSynthB = await controller.synthesizeSource()
    assert.equal(fastSynthB?.physics_cache_id, 'bbbb00000002')
    assert.equal(state.scientificModel.sourceResult?.physics_cache_id, 'bbbb00000002')

    // Now resolve stale synthesis A late: MUST be discarded and never overwrite B
    resolvers.shift()?.()
    const lateA = await slowSynthA
    assert.equal(lateA, null)
    assert.equal(state.scientificModel.sourceResult?.physics_cache_id, 'bbbb00000002')
    assert.equal(state.scientificModel.sourceResult?.spectrum_sha256, 'sha256:fresh-b')

    // Launch slow observation on n_channels=256, then edit instrument to n_channels=512 mid-flight
    const slowObs = controller.observeWithInstrument()
    controller.updateInstrumentConfig({ ...SAMPLE_ARRAY_PRESET, n_channels: 512 } as never)
    assert.equal(state.observation.pending, false)
    assert.equal(state.scientificModel.sourceResult?.physics_cache_id, 'bbbb00000002')

    resolvers.shift()?.()
    const lateObs = await slowObs
    assert.equal(lateObs, null)
    assert.equal(state.observation.result, null)
  })

  it('invalidates stale observation on instrument/noise/seed edits while preserving physical source cache (V0.9.2 C03)', async () => {
    const h = makeHarness((method, url) => {
      if (url === '/api/scene-lab/virtual/preset-spec/ar_i') return { json: SAMPLE_AR_I_SPEC }
      if (method === 'POST' && url === '/api/scene-lab/virtual/spec/synthesize') {
        return {
          json: {
            physics_cache_id: 'cafe12345678',
            species_mode: 'ar_i',
            wavelength_medium: 'vacuum',
            spectrum_sha256: 'sha256:src-keep',
            line_counts: { 'Ar I': 10 },
            scientific_scope: 'test',
            spectrum: { wavelength_nm: [745, 755], intrinsic_W_m2_sr_nm: [1, 2], emergent_W_m2_sr_nm: [1, 2], full_point_count: 2 },
          },
        }
      }
      if (method === 'POST' && url === '/api/scene-lab/virtual/spec/observe') {
        return {
          json: {
            physics_cache_id: 'cafe12345678',
            kinetics_recomputed: false,
            species_mode: 'ar_i',
            wavelength_medium: 'vacuum',
            spectrum_sha256: 'sha256:src-keep',
            observation_sha256: 'sha256:obs-v1',
            instrument_enabled: true,
            config_id: 'array-standard-v08',
            kind: 'array_spectrometer',
            capability_level: 'relative_spectral_shape',
            observation_axis_nm: [748, 752],
            observation_unit: 'relative_counts',
            expected_observation: [10, 20],
            degradation_reasons: [],
            applicability_notes: [],
          },
        }
      }
      throw new Error(`unexpected ${method} ${url}`)
    })

    await h.controller.loadPresetTemplate('ar_i')
    h.controller.updateInstrumentConfig(SAMPLE_ARRAY_PRESET as never)
    await h.controller.synthesizeSource()
    await h.controller.observeWithInstrument()
    assert.ok(h.getState().observation.result)

    // Toggling saveArtifacts alone MUST NOT clear observation result
    h.controller.setObserveOptions({ saveArtifacts: true })
    assert.ok(h.getState().observation.result)

    // Editing instrument config MUST clear observation.result while keeping sourceResult intact
    h.controller.updateInstrumentConfig({ ...SAMPLE_ARRAY_PRESET, n_channels: 1024 } as never)
    assert.equal(h.getState().observation.result, null)
    assert.equal(h.getState().scientificModel.sourceResult?.physics_cache_id, 'cafe12345678')

    // Re-observe, then toggle instrument enabled -> clears observation.result, preserves sourceResult
    await h.controller.observeWithInstrument()
    assert.ok(h.getState().observation.result)
    h.controller.setInstrumentEnabled(false)
    assert.equal(h.getState().observation.result, null)
    assert.equal(h.getState().scientificModel.sourceResult?.physics_cache_id, 'cafe12345678')

    // Re-observe, then toggle noise / seed -> clears observation.result, preserves sourceResult
    await h.controller.observeWithInstrument()
    assert.ok(h.getState().observation.result)
    h.controller.setObserveOptions({ sampleNoise: true })
    assert.equal(h.getState().observation.result, null)
    assert.equal(h.getState().scientificModel.sourceResult?.physics_cache_id, 'cafe12345678')

    await h.controller.observeWithInstrument()
    assert.ok(h.getState().observation.result)
    h.controller.setObserveOptions({ randomSeed: 99999 })
    assert.equal(h.getState().observation.result, null)
    assert.equal(h.getState().scientificModel.sourceResult?.physics_cache_id, 'cafe12345678')
  })

  it('auto-syncs instrument wavelength medium, adapts window without clearing physical cache, and saves/loads configs (V0.9.2 C05/C06)', async () => {
    const h = makeHarness((method, url, body) => {
      if (url === '/api/scene-lab/virtual/preset-spec/ar_i') return { json: SAMPLE_AR_I_SPEC }
      if (method === 'POST' && url === '/api/scene-lab/virtual/spec/synthesize') {
        return {
          json: {
            physics_cache_id: 'sync12345678',
            species_mode: 'ar_i',
            wavelength_medium: 'air',
            spectrum_sha256: 'sha256:air-src',
            line_counts: { 'Ar I': 8 },
            scientific_scope: 'test',
            spectrum: { wavelength_nm: [420, 480], intrinsic_W_m2_sr_nm: [1, 2], emergent_W_m2_sr_nm: [1, 2], full_point_count: 2 },
          },
        }
      }
      if (method === 'POST' && url === '/api/scene-lab/virtual/adapt-instrument-window') {
        const req = body as { source_min_nm: number; source_max_nm: number; instrument: Record<string, unknown> }
        return {
          json: {
            ...req.instrument,
            band_min_nm: req.source_min_nm + 2,
            band_max_nm: req.source_max_nm - 2,
          },
        }
      }
      if (method === 'POST' && url === '/api/scene-lab/virtual/configs') {
        const req = body as { config_id: string; config: Record<string, unknown> }
        return {
          json: {
            config_id: req.config_id,
            config_sha256: 'sha256:saved-cfg-01',
            relative_path: `runs/virtual_configs/${req.config_id}.json`,
            config: req.config,
          },
        }
      }
      if (method === 'GET' && url === '/api/scene-lab/virtual/configs/custom-air-cam') {
        return {
          json: {
            config_id: 'custom-air-cam',
            config_sha256: 'sha256:saved-cfg-01',
            relative_path: 'runs/virtual_configs/custom-air-cam.json',
            config: {
              ...SAMPLE_ARRAY_PRESET,
              config_id: 'custom-air-cam',
              band_min_nm: 422,
              band_max_nm: 478,
              wavelength_medium: 'air',
            },
          },
        }
      }
      throw new Error(`unexpected ${method} ${url}`)
    })

    await h.controller.loadPresetTemplate('ar_i')
    h.controller.updateInstrumentConfig(SAMPLE_ARRAY_PRESET as never)
    assert.equal(h.getState().instrument.activeConfig?.wavelength_medium, 'vacuum')

    // Switching spec medium to 'air' and shifting source window MUST auto-sync instrument medium
    const curSpec = h.getState().scientificModel.spec!
    h.controller.updateScientificSpec({
      ...curSpec,
      spectral_representation: {
        ...curSpec.spectral_representation,
        wavelength_medium: 'air',
        source_min_nm: 420,
        source_max_nm: 480,
      },
    })
    assert.equal(h.getState().instrument.activeConfig?.wavelength_medium, 'air')
    assert.ok(h.getState().instrument.syncNotice?.includes('空气 (air)'))

    // Synthesize air source, then adapt instrument window -> sourceResult MUST remain cached
    await h.controller.synthesizeSource()
    assert.equal(h.getState().scientificModel.sourceResult?.physics_cache_id, 'sync12345678')

    const adapted = await h.controller.adaptInstrumentWindowToSource()
    assert.equal(adapted?.band_min_nm, 422)
    assert.equal(adapted?.band_max_nm, 478)
    assert.equal(h.getState().scientificModel.sourceResult?.physics_cache_id, 'sync12345678')

    // Save & reload custom instrument config
    const saved = await h.controller.saveInstrumentConfig('custom-air-cam')
    assert.equal(saved?.config_id, 'custom-air-cam')
    assert.equal(h.getState().instrument.savedConfigs.length, 1)
    const loaded = await h.controller.loadSavedInstrumentConfig('custom-air-cam')
    assert.equal(loaded?.config_id, 'custom-air-cam')
    assert.equal(loaded?.wavelength_medium, 'air')
  })

  it('binds sweep results to the instrument and draft that were submitted', async () => {
    const responses: ReturnType<typeof Promise.withResolvers<MockResponse>>[] = []
    const h = makeHarness((_method, url) => {
      if (url.endsWith('/sweep')) {
        const response = Promise.withResolvers<MockResponse>()
        responses.push(response)
        return response.promise
      }
      throw new Error(`unexpected ${url}`)
    })
    const controller = h.controller
    controller.updateScientificSpec(SAMPLE_AR_I_SPEC as never)
    controller.updateInstrumentConfig(SAMPLE_ARRAY_PRESET as never)
    const startSweep = (values: number[]) => controller.runParameterSweep({
      scientific_spec: SAMPLE_AR_I_SPEC as never,
      parameter: 'excitation_temperature_eV',
      values,
      instruments: [controller.getState().instrument.activeConfig!],
    })
    const obsolete = startSweep([0.8, 1])
    assert.equal(h.getState().observation.sweepRun.status, 'pending')
    controller.updateInstrumentConfig({ ...h.getState().instrument.activeConfig!, n_channels: 128 })
    assert.equal(h.getState().observation.sweepRun.status, 'stale')
    controller.editSweepDraft({ valuesText: '1.0, 1.4' })
    const current = startSweep([1, 1.4])
    responses[1].resolve({ json: { dataset_id: 'current', dataset_sha256: 'sha256:current' } })
    await current
    responses[0].resolve({ status: 422, json: { detail: 'obsolete error' } })
    assert.equal(await obsolete, null)
    assert.equal(h.getState().observation.sweepRun.status, 'valid')
    assert.equal(h.getState().observation.sweepResult?.dataset_id, 'current')
    assert.deepEqual(h.getState().observation.sweepRun.request?.values, [1, 1.4])
    assert.equal(h.getState().observation.sweepRun.request?.instruments[0].n_channels, 128)
    controller.editSweepDraft({ valuesText: '2.0, 2.5' })
    assert.equal(h.getState().observation.sweepResult, null)
    assert.equal(h.getState().observation.sweepRun.status, 'stale')
    const invalid = startSweep([2, 2.5])
    responses[2].resolve({ status: 422, json: { detail: 'invalid instrument' } })
    assert.equal(await invalid, null)
    assert.equal(h.getState().observation.sweepRun.status, 'failed')
    assert.match(h.getState().observation.sweepRun.error ?? '', /invalid instrument/)
  })

  it('keeps source synthesis pending when a separate compatibility request fails', async () => {
    const preflight = Promise.withResolvers<MockResponse>()
    const synthesis = Promise.withResolvers<MockResponse>()
    const h = makeHarness((_method, url) => {
      if (url.endsWith('/spec/check-compatibility')) return preflight.promise
      if (url.endsWith('/spec/synthesize')) return synthesis.promise
      throw new Error(`unexpected ${url}`)
    })
    const controller = h.controller
    controller.updateScientificSpec(SAMPLE_AR_I_SPEC as never)
    const check = controller.checkCompatibility()
    const source = controller.synthesizeSource()
    preflight.resolve({ status: 422, json: { detail: 'incompatible instrument' } })
    await check
    assert.equal(h.getState().scientificModel.pending, true)
    assert.equal(h.getState().scientificModel.sourceStatus, 'pending')
    assert.match(h.getState().scientificModel.compatibilityError ?? '', /incompatible instrument/)
    synthesis.resolve({ json: { physics_cache_id: 'ready' } })
    await source
    assert.equal(h.getState().scientificModel.sourceStatus, 'valid')
  })

  it('invalidates fitting and molecular results independently when their drafts change', async () => {
    const fit = Promise.withResolvers<MockResponse>()
    const molecular = Promise.withResolvers<MockResponse>()
    const h = makeHarness((_method, url) => {
      if (url.endsWith('/fit-line')) return fit.promise
      if (url.endsWith('/molecular-study')) return molecular.promise
      throw new Error(`unexpected ${url}`)
    })
    const controller = h.controller
    controller.editLineFit({ line_center_nm: 755 })
    const firstFit = controller.fitSingleLine()
    const firstMolecular = controller.runMolecularStudy()
    controller.editLineFit({ line_center_nm: 758 })
    molecular.resolve({ json: { trot_diagnostic: { true_t_rot_K: 650 } } })
    await firstMolecular
    assert.equal(h.getState().analysis.molecularStudy.status, 'valid')
    controller.editMolecularStudy({ rotational_temperature_K: 700 })
    fit.resolve({ json: { true_center_nm: 755 } })
    assert.equal(await firstFit, null)
    assert.equal(h.getState().analysis.lineFit.status, 'stale')
    assert.equal(h.getState().analysis.lineFit.draft.line_center_nm, 758)
    assert.equal(h.getState().analysis.lineFit.result, null)
    assert.equal(h.getState().analysis.molecularStudy.status, 'stale')
    assert.equal(h.getState().analysis.molecularStudy.result, null)
  })

  it('uses the edited sampling width after restoring a numerical sampling override', async () => {
    const savedSpec = {
      ...SAMPLE_AR_I_SPEC,
      spectral_representation: {
        ...SAMPLE_AR_I_SPEC.spectral_representation, source_sampling_fwhm_nm: 0.14,
      },
    }
    const h = makeHarness((_method, url) => {
      if (url.endsWith('/configuration')) return { json: {
        run_mode: 'pure_physical_source', scientific_spec: savedSpec,
        numerical_options: { source_sampling_fwhm_nm: 0.14 },
      } }
      if (url.endsWith('/spec/synthesize')) return { json: { physics_cache_id: 'sampling-test' } }
      throw new Error(`unexpected ${url}`)
    })
    const controller = h.controller
    await controller.restoreRunConfiguration('abcdef012345')
    const spec = h.getState().scientificModel.spec!
    assert.equal(spec.spectral_representation.source_sampling_fwhm_nm, 0.14)
    controller.updateScientificSpec({
      ...spec, spectral_representation: { ...spec.spectral_representation, source_sampling_fwhm_nm: 0.2 },
    })
    await controller.synthesizeSource()
    const request = h.getState().scientificModel.sourceRequest
    assert.equal(request?.scientific_spec.spectral_representation.source_sampling_fwhm_nm, 0.2)
    assert.equal(request?.numerical_options?.source_sampling_fwhm_nm, null)
  })

  it('lists a late instrument save without restoring its obsolete active calibration', async () => {
    const writes: { request: { config_id: string; config: unknown }; response: ReturnType<typeof Promise.withResolvers<MockResponse>> }[] = []
    const h = makeHarness((method, url, body) => {
      if (method === 'POST' && url.endsWith('/configs')) {
        const response = Promise.withResolvers<MockResponse>()
        writes.push({ request: body as typeof writes[number]['request'], response })
        return response.promise
      }
      throw new Error(`unexpected ${method} ${url}`)
    })
    const controller = h.controller
    controller.updateInstrumentConfig(SAMPLE_ARRAY_PRESET as never)
    const older = controller.saveInstrumentConfig('older')
    const edited = { ...h.getState().instrument.activeConfig!, n_channels: 128 }
    controller.updateInstrumentConfig(edited)
    const newer = controller.saveInstrumentConfig('newer')
    assert.equal(await controller.saveInstrumentConfig('older'), null)
    const finish = (index: number) => {
      const { request, response } = writes[index]
      response.resolve({ json: {
        ...request, config_sha256: `sha256:${request.config_id}`, relative_path: 'runs/config.json',
      } })
    }
    finish(1)
    await newer
    finish(0)
    await older
    assert.equal(h.getState().instrument.activeConfig?.config_id, 'newer')
    assert.equal(h.getState().instrument.activeConfig?.n_channels, 128)
    assert.deepEqual(h.getState().instrument.savedConfigs.map(({ config_id }) => config_id), ['older', 'newer'])
    assert.equal(h.getState().instrument.pending, false)
  })

  it('applies only current optics and retires estimated bandpass on geometry change', async () => {
    const responses: ReturnType<typeof Promise.withResolvers<MockResponse>>[] = []
    const h = makeHarness((_method, url) => {
      if (url.endsWith('/derive-optics-for-source')) {
        const response = Promise.withResolvers<MockResponse>()
        responses.push(response)
        return response.promise
      }
      throw new Error(`unexpected ${url}`)
    })
    const controller = h.controller
    controller.updateScientificSpec(SAMPLE_AR_I_SPEC as never)
    controller.updateInstrumentConfig(SAMPLE_ARRAY_PRESET as never)
    const obsolete = controller.deriveOptics()
    controller.editOpticsGeometry({ focal_length_m: 1.25 })
    const current = controller.deriveOptics()
    const geometry = h.getState().instrument.opticsGeometry
    const result = {
      evaluated_geometry: { ...geometry, reference_wavelength_nm: 780 },
      slit_bandpass_nm: {
        value: 0.123456789, unit: 'nm', source: 'physics_estimated', source_ref: geometry.source_ref,
        is_assumption: true, reviewed: false,
      },
    }
    responses[1].resolve({ json: result })
    await current
    responses[0].resolve({ status: 422, json: { detail: 'obsolete optics failure' } })
    assert.equal(await obsolete, null)
    assert.equal(h.getState().instrument.opticsRun.status, 'valid')
    assert.equal(h.getState().instrument.activeConfig?.ilsf_fwhm_nm?.value, 0.123456789)
    assert.equal(h.getState().instrument.activeConfig?.optics_geometry?.focal_length_m, 1.25)
    controller.editOpticsGeometry({ focal_length_m: 0.75 })
    assert.equal(h.getState().instrument.opticsRun.status, 'stale')
    assert.equal(h.getState().instrument.derivedOptics, null)
    assert.equal(h.getState().instrument.activeConfig?.ilsf_fwhm_nm?.source, 'unknown')
    assert.equal(h.getState().instrument.activeConfig?.optics_geometry, null)
  })

  it('invalidates generic species recovery on draft edits and ScientificModelSpec changes', async () => {
    const h = makeHarness((method, url) => {
      if (method === 'GET' && url === '/api/scene-lab/virtual/preset-spec/ar_i') {
        return { json: SAMPLE_AR_I_SPEC }
      }
      if (method === 'POST' && url === '/api/diagnostics/species-recovery') {
        return {
          json: {
            status: 'fitted', reason_code: null, blocking_reasons: [], species_id: 'Al I',
            catalog_id: 'synthetic', transfer_mode: 'optically_thin',
            true_excitation_temperature_eV: 0.8, true_total_upper_column_density_m2: 1e15,
            initial_excitation_temperature_eV: 0.65, initial_total_upper_column_density_m2: 5e14,
            temperature_bounds_eV: [0.15, 10], column_bounds_m2: [1e8, 1e24],
            fitted_excitation_temperature_eV: 0.8, fitted_total_upper_column_density_m2: 1e15,
            objective: 0, evaluations: 4, evidence_level: 'E3', synthetic_test_only: true,
            explicit_limitations: ['synthetic_recovery_only_E3'],
          },
        }
      }
      throw new Error(`unexpected ${method} ${url}`)
    })
    await h.controller.loadPresetTemplate('ar_i')
    const result = await h.controller.runSpeciesRecovery()
    assert.notEqual(result, null)
    assert.equal(h.getState().analysis.speciesRecovery.status, 'valid')
    assert.equal(h.getState().analysis.speciesRecovery.result?.evidence_level, 'E3')
    h.controller.editSpeciesRecovery({ initial_excitation_temperature_eV: 0.7 })
    assert.equal(h.getState().analysis.speciesRecovery.status, 'stale')
    assert.equal(h.getState().analysis.speciesRecovery.result, null)
    await h.controller.runSpeciesRecovery()
    assert.equal(h.getState().analysis.speciesRecovery.status, 'valid')
    h.controller.updateScientificSpec({
      ...SAMPLE_AR_I_SPEC,
      population_model: {
        ...SAMPLE_AR_I_SPEC.population_model,
        excitation_temperature_eV: 1.1,
      },
    } as never)
    assert.equal(h.getState().analysis.speciesRecovery.status, 'stale')
    assert.equal(h.getState().analysis.speciesRecovery.result, null)
  })
})
