import assert from 'node:assert/strict'
import { createHash } from 'node:crypto'
import { describe, it } from 'node:test'
import {
  createInitialWorkbenchState,
  createWorkbenchController,
  workbenchReducer,
  type WorkbenchState,
} from '../src/hooks/workbenchState.ts'
import type { CRModelCatalog, CRNormalizedRequest, CRResearchRequest, CRResearchResult } from '../src/types/crResearch.ts'
import {
  CR_DEFAULT_DRAFT,
  draftFromRequest,
  draftMatchesRequest,
  gridIntervalsFor,
  groupCRModels,
  initialCRModelId,
  modelById,
  numberToInput,
  recommendedCRModelId,
  requestEquals,
  normalizeRequest,
  savedResultKey,
  validateCRDraft,
} from '../src/utils/crResearch.ts'
import {
  buildComparisonPlan,
  buildComparisonRecord,
  buildScanRecord,
  resultPlanIssues,
  sharedConditionsFromRequest,
  sharedConditionsMatch,
} from '../src/utils/crWorkflow.ts'

const MODELS_URL = '/api/scene-lab/virtual/coupled-cr/models'
const RESEARCH_URL = '/api/scene-lab/virtual/coupled-cr/research'
const RUNS_URL = '/api/scene-lab/virtual/coupled-cr/research/runs'
const MC45 = 'crv13_mcelroy45_explicit_560'
const MC250 = 'crv13_mcelroy250_internal_ar2'
const MCELROY_NODES = Array.from({ length: 15 }, (_, index) => Number((1 + 0.25 * index).toFixed(2)))

function modelEntry(overrides: Record<string, unknown>) {
  const modelId = String(overrides.model_id)
  return {
    model_id: modelId,
    version_label: String(overrides.version_label ?? modelId),
    role: String(overrides.role ?? 'historical_reference'),
    scientific_meaning: 'unit-test model',
    dataset_sha256: createHash('sha256').update(modelId).digest('hex'),
    level_count: 10,
    process_count: 20,
    ar1_level_count: 5,
    research_only: true,
    production_admission: false,
    asset_id: null,
    availability: 'available',
    availability_detail: 'test asset available',
    resolution_mode: 'packaged',
    license_access: 'test license',
    source_summary: null,
    evidence_summary: null,
    evidence_status: 'test evidence status',
    temperature_domain_eV: [1.0, 3.0],
    temperature_bounds_eV: [1.0, 4.5],
    temperature_nodes_eV: null,
    supported_modes: ['fixed_ne', 'quasineutral'],
    scientific_warnings: [],
    applicability_basis: 'test basis',
    model_scope: 'full_coupled_cr',
    derived_from_model_id: null,
    ...overrides,
  }
}

function catalogFixture(): CRModelCatalog {
  return {
    default_model_id: 'crv12_306state',
    research_only: true,
    production_admission: false,
    models: [
      modelEntry({ model_id: 'crv12_306state', version_label: 'CR v1.2 306-state', role: 'current_research_candidate' }),
      modelEntry({
        model_id: MC45,
        version_label: 'McElroy 2024 Ar II single-factor explicit 560',
        role: 'explicit_research_candidate',
        temperature_nodes_eV: MCELROY_NODES,
        level_count: 560,
        process_count: 260089,
      }),
      modelEntry({
        model_id: MC250,
        version_label: 'McElroy 2024 Ar II 250-state internal comparison',
        role: 'internal_comparison_only',
        supported_modes: ['fixed_ne'],
        temperature_nodes_eV: MCELROY_NODES,
        model_scope: 'internal_ar2_fixed_density_comparison',
        level_count: 250,
      }),
      modelEntry({ model_id: 'crv12_sensitivity_300', version_label: 'Sensitivity 300', role: 'sensitivity_variant' }),
      modelEntry({
        model_id: 'crv1_53state_baseline',
        version_label: 'Historical baseline 53',
        role: 'historical_reference',
        availability: 'missing',
        availability_detail: 'dataset missing',
        supported_modes: ['fixed_ne'],
      }),
    ],
  } as CRModelCatalog
}

function sha(value: unknown): string {
  return createHash('sha256').update(JSON.stringify(value)).digest('hex')
}

function resultFor(request: CRResearchRequest, observationSalt = ''): CRResearchResult {
  const input = structuredClone(request) as CRNormalizedRequest
  const conditionPayload = {
    model_id: input.model_id,
    mode: input.mode ?? 'fixed_ne', te_eV: input.te_eV, ne_m3: input.ne_m3 ?? null, total_ar_m3: input.total_ar_m3,
    los_m: input.los_m, min_nm: input.min_nm, max_nm: input.max_nm, gaussian_sigma_nm: input.gaussian_sigma_nm,
    instrument_fwhm_nm: input.instrument_fwhm_nm, exposure_s: input.exposure_s,
    conversion_counts_m2_sr_per_joule: input.conversion_counts_m2_sr_per_joule, pixel_count: input.pixel_count,
    include_lines: input.include_lines,
  }
  const conditionIdentity = sha(conditionPayload)
  const observationIdentity = sha({ model_id: input.model_id, conditionIdentity, observationSalt })
  const internal = input.model_id === MC250
  const derivedNe = input.mode === 'quasineutral'
    ? Number(((input.te_eV ?? 1) * 1e17).toPrecision(12))
    : Number(input.ne_m3)
  return {
    input,
    model_id: input.model_id,
    model_version: `test-${input.model_id}`,
    model_scope: internal ? 'internal_ar2_fixed_density_comparison' : 'full_coupled_cr',
    dataset_sha256: createHash('sha256').update(input.model_id).digest('hex'),
    dataset_schema_version: 'test-v1',
    asset_resolution_mode: 'packaged',
    snapshot_id: 'snap-test',
    condition_identity: conditionIdentity,
    observation_identity: observationIdentity,
    applicability_status: 'SCANNED_RESTRICTED_WITH_EXPLICIT_ERROR_BOUNDS',
    applicability_basis: 'unit-test restricted basis',
    temperature_evaluation: input.model_id.startsWith('crv13_mcelroy') ? 'mcelroy-tabulated-nodes/1' : 'legacy_rate_tables',
    fractions: internal ? { ArII: 1 } : { ArI: 0.1, ArII: 0.9, ArIII: 0 },
    line_count: 2,
    key_lines: [{ name: 'Ar II 480.74 nm', transition_id: 't-480', wavelength_nm: 480.74, radiance_W_m2_sr: input.te_eV === 1.5 ? 1.0 : 2.0, status: 'defined' }],
    main_lines: [{ transition_id: 't-480', upper_level_id: 'u1', lower_level_id: 'l1', wavelength_nm: 480.74, wavelength_medium: 'vacuum', radiance_W_m2_sr: 1.0 }],
    lines: input.include_lines === false ? null : [],
    populations_m3: { 'ArI:1': 1e16, 'ArII:1': 1e15 },
    theory_wavelength_nm: [300, 900],
    theory_radiance_W_m2_sr_nm: [0, 1],
    instrument_pixel_nm: [300, 900],
    instrument_expected_counts: [0, 1],
    instrument_saturated_pixels: 0,
    full_line_radiance_W_m2_sr: 1,
    visible_line_radiance_W_m2_sr: 1,
    ne_m3: derivedNe,
    solver_acceptance: {
      full_matrix_residual_ok: true,
      nonnegative_ok: true,
      particle_number_conservation_ok: true,
      charge_neutrality_ok: input.mode === 'quasineutral' ? true : null,
    },
    full_matrix_normalized_residual: 1e-9,
    total_density_relative_error: 1e-10,
    failed_criteria: [],
    truncation_passed: null,
    adjacent_update_passed: null,
    observed_truncation_differences: null,
    observed_net_flux_abs_differences_m3_s: null,
    warnings: ['Restricted exploratory test warning'],
    source_versions: { 'nist-vacuum': 'test-1' },
    timings_s: { solve: 0.01 },
  } as CRResearchResult
}

interface MockArchiveRecord {
  runId: string
  archivedAt: string
  summary: Record<string, unknown>
  result: CRResearchResult
}

function makeHarness(options: {
  observationSalt?: () => string
  archive?: Map<string, MockArchiveRecord>
  verify?: (record: MockArchiveRecord) => Record<string, unknown>
  research?: (body: CRResearchRequest) => Promise<{ status?: number; json: unknown }> | { status?: number; json: unknown }
  saveDelay?: (result: CRResearchResult) => Promise<void> | void
  detailDelay?: (runId: string) => Promise<void> | void
} = {}) {
  let state: WorkbenchState = createInitialWorkbenchState()
  const calls: Array<{ method: string; url: string; body: unknown }> = []
  const archive = options.archive ?? new Map<string, MockArchiveRecord>()
  let runCounter = 0
  const fetchImpl = (async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input)
    const method = init?.method ?? 'GET'
    const body = typeof init?.body === 'string' ? JSON.parse(init.body) : undefined
    calls.push({ method, url, body })
    let status = 200
    let payload: unknown
    if (method === 'GET' && url === MODELS_URL) payload = catalogFixture()
    else if (method === 'POST' && url === RESEARCH_URL) {
      const response = options.research
        ? await options.research(body as CRResearchRequest)
        : { json: resultFor(body as CRResearchRequest, options.observationSalt?.() ?? '') }
      status = response.status ?? 200
      payload = response.json
    } else if (method === 'POST' && url === RUNS_URL) {
      const result = (body as { result: CRResearchResult }).result
      if (options.saveDelay) await options.saveDelay(result)
      const existing = [...archive.values()].find((item) => item.result.observation_identity === result.observation_identity)
      if (existing) {
        payload = existing.summary
      } else {
        runCounter += 1
        const runId = runCounter.toString(16).padStart(12, '0')
        const archivedAt = new Date(Date.UTC(2026, 11, 28, 12, 0, runCounter)).toISOString()
        const summary = {
          schema_version: 'cr-research-archive/1.0.0',
          run_id: runId,
          archived_at: archivedAt,
          status: 'research_result_only',
          research_only: true,
          production_admission: false,
          experimental_validation: false,
          model_id: result.model_id,
          model_version: result.model_version,
          dataset_sha256: result.dataset_sha256,
          dataset_schema_version: result.dataset_schema_version,
          snapshot_id: result.snapshot_id,
          source_versions: result.source_versions,
          asset_resolution_mode: result.asset_resolution_mode,
          condition_identity: result.condition_identity,
          observation_identity: result.observation_identity,
          input: result.input,
          applicability_status: result.applicability_status,
          applicability_basis: result.applicability_basis,
          temperature_evaluation: result.temperature_evaluation,
          truncation_passed: result.truncation_passed,
          adjacent_update_passed: result.adjacent_update_passed,
          failed_criteria: result.failed_criteria,
          warnings: result.warnings,
          ne_m3: result.ne_m3,
          solver_acceptance: result.solver_acceptance,
          fractions: result.fractions,
          line_count: result.line_count,
          key_lines: result.key_lines,
          request_sha256: sha(result.input),
          result_content_sha256: sha({ ...result, timings_s: undefined }),
          result_stored_sha256: sha(result),
          run_relative_path: `runs/cr_research/${runId}`,
        }
        archive.set(runId, { runId, archivedAt, summary, result })
        payload = summary
      }
    } else if (method === 'GET' && url === RUNS_URL) {
      payload = {
        runs: [...archive.values()].map((item) => item.summary),
        total_runs: archive.size,
        root_relative_path: 'runs/cr_research',
        archive_available: true,
      }
    } else if (method === 'GET' && url.startsWith(`${RUNS_URL}/`)) {
      const runId = url.slice(`${RUNS_URL}/`.length)
      if (options.detailDelay) await options.detailDelay(runId)
      const record = archive.get(runId)
      if (!record) { status = 404; payload = { detail: 'not found' } }
      else payload = { summary: record.summary, manifest: { run_id: runId }, result: record.result }
    } else if (method === 'POST' && /\/research\/runs\/[^/]+\/verify$/.test(url)) {
      const runId = url.split('/').at(-2)!
      const record = archive.get(runId)
      if (!record) { status = 404; payload = { detail: 'not found' } }
      else if (options.verify) payload = options.verify(record)
      else {
        payload = {
          run_id: runId, verified: true, identity_matched: true, numerical_matched: true,
          quality_matched: true, provenance_matched: true, identity_mismatches: [],
          numerical_mismatches: [], quality_mismatches: [], provenance_mismatches: [],
          archived_identity: { model_id: record.result.model_id, model_version: record.result.model_version,
            dataset_sha256: record.result.dataset_sha256, dataset_schema_version: record.result.dataset_schema_version,
            snapshot_id: record.result.snapshot_id, condition_identity: record.result.condition_identity,
            observation_identity: record.result.observation_identity, input: record.result.input,
            model_scope: record.result.model_scope, temperature_evaluation: record.result.temperature_evaluation,
            asset_resolution_mode: record.result.asset_resolution_mode },
          recomputed_identity: { model_id: record.result.model_id, model_version: record.result.model_version,
            dataset_sha256: record.result.dataset_sha256, dataset_schema_version: record.result.dataset_schema_version,
            snapshot_id: record.result.snapshot_id, condition_identity: record.result.condition_identity,
            observation_identity: record.result.observation_identity, input: record.result.input,
            model_scope: record.result.model_scope, temperature_evaluation: record.result.temperature_evaluation,
            asset_resolution_mode: record.result.asset_resolution_mode },
          archived_result_content_sha256: 'archived-content',
          recomputed_result_content_sha256: 'archived-content',
          archived_asset_resolution_mode: record.result.asset_resolution_mode,
          recomputed_asset_resolution_mode: record.result.asset_resolution_mode,
        }
      }
    } else if (method === 'POST' && url === '/api/diagnostics/identify-lines') {
      payload = {
        peak_count: 1, registered_source_rows: 10, computable_transitions: 5,
        identification_only_rows: 5, wavelength_medium: 'vacuum',
        peaks: [{ peak_index: 0, wavelength_nm: 600, peak_height: 1, prominence: 1, integrated_area: 1,
          fwhm_nm: 0.1, assignment_status: 'unique', blended: false, resolution_adequacy: 'resolved',
          nearest_candidate_separation_nm: 0.01, uncertainty_note: 'fixture',
          candidates: [{ species: 'Ar II', catalog_wavelength_nm: 600, catalog_medium: 'vacuum',
            delta_wavelength_nm: 0, transition_id: 't1', einstein_a_s: 1e7, source_row: 1,
            wavelength_kind: 'vacuum', computable_line_strength: true, missing_fields: [] }],
          nearby_blend_candidates: [] }],
      }
    } else if (method === 'DELETE' && url.startsWith(`${RUNS_URL}/`)) {
      const runId = url.slice(`${RUNS_URL}/`.length)
      if (!archive.delete(runId)) { status = 404; payload = { detail: 'not found' } }
      else payload = { run_id: runId, deleted: true, message: 'deleted' }
    } else {
      throw new Error(`unexpected ${method} ${url}`)
    }
    return new Response(JSON.stringify(payload), { status, headers: { 'Content-Type': 'application/json' } })
  }) as typeof fetch
  const controller = createWorkbenchController(
    () => state,
    (action) => { state = workbenchReducer(state, action) },
    { fetchImpl },
  )
  return { getState: () => state, controller, calls, archive }
}

describe('R3.1.1 CR workflow reliability and scientific contracts', () => {
  it('follows backend default model strictly, groups roles, and recommends explicit candidate without auto-switching', async () => {
    const h = makeHarness()
    const catalog = await h.controller.loadCRCatalog()
    assert.ok(catalog)
    const groups = groupCRModels(catalog!.models)
    assert.deepEqual(groups.map((group) => group.id), ['primary', 'research', 'internal', 'sensitivity', 'historical'])
    assert.equal(initialCRModelId(catalog), 'crv12_306state')
    assert.equal(recommendedCRModelId(catalog), MC45)
    assert.equal(h.getState().crResearch.selected_model_id, 'crv12_306state')
    assert.equal(h.getState().crResearch.draft.model_id, 'crv12_306state')
  })

  it('validates frozen nodes, hard bounds, internal density scope and backend grid interval limit', async () => {
    const h = makeHarness()
    await h.controller.loadCRCatalog()
    const catalog = h.getState().crResearch.catalog
    const mc45 = modelById(catalog, MC45)!
    const mc250 = modelById(catalog, MC250)!
    h.controller.selectCRModel(MC45)
    const base = { ...h.getState().crResearch.draft }
    assert.equal(validateCRDraft(base, mc45).valid, true)
    assert.equal(validateCRDraft({ ...base, te_eV: '1.3' }, mc45).valid, false)
    assert.equal(validateCRDraft({ ...base, te_eV: '2.5' }, mc45).valid, true)
    assert.equal(validateCRDraft({ ...base, model_id: MC250, mode: 'quasineutral' }, mc250).valid, false)
    assert.equal(validateCRDraft({ ...base, model_id: MC250, total_ar_m3: '3e17' }, mc250).valid, true)
    const tooFine = validateCRDraft({ ...base, model_id: 'crv12_306state', gaussian_sigma_nm: '0.01', instrument_fwhm_nm: '0.02', min_nm: '200', max_nm: '1100' }, modelById(catalog, 'crv12_306state'))
    assert.equal(tooFine.valid, false)
    assert.match(tooFine.issues.map((issue) => issue.message).join(' '), /300,000/)
    assert.ok(gridIntervalsFor(0.012, 0.024, 200, 1100) <= 300_000)
  })

  it('validates R4.2 continuous Te, pressure EOS, and physical_voigt_v1 options', async () => {
    const h = makeHarness()
    await h.controller.loadCRCatalog()
    const mc45 = modelById(h.getState().crResearch.catalog, MC45)!
    const base = { ...CR_DEFAULT_DRAFT, model_id: MC45, te_eV: '1.35', ne_m3: '1e17' }
    assert.equal(validateCRDraft(base, mc45).valid, false)
    const cont = validateCRDraft({ ...base, temperature_policy: 'continuous_upsilon_logte_v1' }, mc45)
    assert.equal(cont.valid, true)
    assert.equal(cont.request?.temperature_policy, 'continuous_upsilon_logte_v1')

    const noGasT = validateCRDraft({ ...base, temperature_policy: 'continuous_upsilon_logte_v1', density_input_mode: 'pressure', gas_temperature_K: '' }, mc45)
    assert.equal(noGasT.valid, false)
    const withPressure = validateCRDraft({
      ...base,
      temperature_policy: 'continuous_upsilon_logte_v1',
      density_input_mode: 'pressure',
      pressure_Pa: '10',
      gas_temperature_K: '600',
      pressure_eos: 'two_temperature_ideal_gas',
      line_policy: 'physical_voigt_v1',
      include_natural: true,
      include_van_der_waals: false,
      include_stark: true,
      min_nm: '750',
      max_nm: '752',
    }, mc45)
    assert.equal(withPressure.valid, true)
    assert.equal(withPressure.request?.pressure_Pa, 10)
    assert.equal(withPressure.request?.gas_temperature_K, 600)
    assert.equal(withPressure.request?.pressure_eos, 'two_temperature_ideal_gas')
    assert.equal(withPressure.request?.forward?.policy, 'physical_voigt_v1')
    assert.equal(withPressure.request?.forward?.include_van_der_waals, false)
    assert.equal(withPressure.request?.forward?.include_stark, true)
    const normalized = normalizeRequest(withPressure.request!)
    assert.deepEqual(normalized, withPressure.request)
    assert.equal(requestEquals(normalized, { ...normalized, pressure_Pa: 12 }), false)
    assert.equal(requestEquals(normalized, { ...normalized, temperature_policy: 'continuous_upsilon_te_v1' }), false)
    assert.equal(requestEquals(normalized, { ...normalized, forward: { ...normalized.forward, include_stark: false } }), false)
    const result = { model_id: MC45, input: normalized } as CRResearchResult
    assert.deepEqual(resultPlanIssues(normalized, result), [])
    for (const changed of [
      { ...normalized, pressure_Pa: 12 },
      { ...normalized, temperature_policy: 'continuous_upsilon_te_v1' as const },
      { ...normalized, forward: { ...normalized.forward, extra_lorentz_hwhm_nm: 0.05 } },
    ]) {
      assert.equal(resultPlanIssues(normalized, { ...result, input: changed }).length, 1)
    }
    assert.equal(draftMatchesRequest({
      ...base,
      temperature_policy: 'continuous_upsilon_logte_v1',
      density_input_mode: 'pressure',
      pressure_Pa: '10',
      gas_temperature_K: '600',
      pressure_eos: 'heavy_ideal_gas',
      line_policy: 'physical_voigt_v1',
      include_natural: true,
      include_van_der_waals: false,
      include_stark: true,
      min_nm: '750',
      max_nm: '752',
    }, withPressure.request!), false)
    assert.equal(draftMatchesRequest({
      ...base,
      temperature_policy: 'continuous_upsilon_logte_v1',
      density_input_mode: 'pressure',
      pressure_Pa: '10',
      gas_temperature_K: '600',
      pressure_eos: 'two_temperature_ideal_gas',
      line_policy: 'physical_voigt_v1',
      include_natural: true,
      include_van_der_waals: false,
      include_stark: false,
      min_nm: '750',
      max_nm: '752',
    }, withPressure.request!), false)
  })

  it('preserves exact high-precision parameters without display rounding', () => {
    const values = [1.2345678901234567, 0.30000000000000004, 1e-7, 1e18, 123456789.12345679]
    for (const value of values) {
      const text = numberToInput(value)
      assert.equal(Number(text), value)
      assert.equal(numberToInput(Number(text)), text)
    }
    const draft = { ...CR_DEFAULT_DRAFT, model_id: 'crv12_306state', te_eV: '1.2345678901234567', ne_m3: '123456789.12345679' }
    const validation = validateCRDraft(draft, catalogFixture().models.find((model) => model.model_id === 'crv12_306state')!)
    assert.equal(validation.valid, true)
    assert.equal(validation.request?.te_eV, 1.2345678901234567)
    assert.equal(validation.request?.ne_m3, 123456789.12345679)
    assert.equal(requestEquals(validation.request!, validation.request!), true)
  })

  it('keeps the last successful result while a new run is pending, failed or cancelled, and ignores late responses', async () => {
    let release: ((value: { json: unknown }) => void) | null = null
    let requestCount = 0
    const h = makeHarness({
      research: (body) => {
        requestCount += 1
        if (requestCount === 1) return { json: resultFor(body, 'first') }
        return new Promise((resolve) => { release = resolve }).then((response) => ({ json: resultFor(body, 'late-' + response.json) }))
      },
    })
    await h.controller.loadCRCatalog()
    h.controller.selectCRModel(MC45)
    h.controller.editCRDraft({ te_eV: '1.5', ne_m3: '1e17', total_ar_m3: '1e18' })
    const first = await h.controller.runCRResearch()
    assert.ok(first)
    h.controller.editCRDraft({ ne_m3: '2e17' })
    assert.equal(h.getState().crResearch.result_stale, true)
    assert.equal(h.getState().crResearch.result?.observation_identity, first!.observation_identity)
    // Start a second run and observe that the first result stays visible while pending.
    const secondPromise = h.controller.runCRResearch()
    assert.equal(h.getState().crResearch.status, 'pending')
    assert.equal(h.getState().crResearch.pending_request?.ne_m3, 2e17)
    assert.equal(h.getState().crResearch.result?.observation_identity, first!.observation_identity)
    // Cancel browser wait: result remains; late server completion must not overwrite.
    h.controller.cancelCRResearch()
    assert.equal(h.getState().crResearch.status, 'cancelled')
    assert.match(h.getState().crResearch.error ?? '', /服务器端已开始的求解可能继续/)
    assert.equal(h.getState().crResearch.result?.observation_identity, first!.observation_identity)
    release?.({ json: 'ignored' })
    await secondPromise
    assert.equal(h.getState().crResearch.result?.observation_identity, first!.observation_identity)
    assert.equal(h.getState().crResearch.status, 'cancelled')
  })

  it('retains the previous result on a failed new run and clears pending state explicitly', async () => {
    let count = 0
    const h = makeHarness({
      research: (body) => {
        count += 1
        return count === 1 ? { json: resultFor(body) } : { status: 422, json: { detail: 'new run failed' } }
      },
    })
    await h.controller.loadCRCatalog()
    h.controller.selectCRModel(MC45)
    h.controller.editCRDraft({ te_eV: '1.5', ne_m3: '1e17' })
    const first = await h.controller.runCRResearch()
    assert.ok(first)
    h.controller.editCRDraft({ te_eV: '2' })
    const failed = await h.controller.runCRResearch()
    assert.equal(failed, null)
    assert.equal(h.getState().crResearch.status, 'failed')
    assert.match(h.getState().crResearch.error ?? '', /new run failed/)
    assert.equal(h.getState().crResearch.pending_request, null)
    assert.equal(h.getState().crResearch.result?.observation_identity, first!.observation_identity)
    assert.equal(h.getState().crResearch.result_stale, true)
  })

  it('archives complete results on the backend, restores them after refresh, and verifies without overwriting on mismatch', async () => {
    const sharedArchive = new Map<string, MockArchiveRecord>()
    let verifyMode: 'ok' | 'mismatch' = 'ok'
    const harnessOptions = {
      archive: sharedArchive,
      verify: (record: MockArchiveRecord) => {
        const base = {
          run_id: record.runId,
          archived_identity: {
            model_id: record.result.model_id, model_version: record.result.model_version,
            dataset_sha256: record.result.dataset_sha256, dataset_schema_version: record.result.dataset_schema_version,
            snapshot_id: record.result.snapshot_id, condition_identity: record.result.condition_identity,
            observation_identity: record.result.observation_identity, input: record.result.input,
            model_scope: record.result.model_scope, temperature_evaluation: record.result.temperature_evaluation,
            asset_resolution_mode: record.result.asset_resolution_mode,
          },
          recomputed_identity: {
            model_id: record.result.model_id, model_version: record.result.model_version,
            dataset_sha256: record.result.dataset_sha256, dataset_schema_version: record.result.dataset_schema_version,
            snapshot_id: record.result.snapshot_id, condition_identity: record.result.condition_identity,
            observation_identity: record.result.observation_identity, input: record.result.input,
            model_scope: record.result.model_scope, temperature_evaluation: record.result.temperature_evaluation,
            asset_resolution_mode: record.result.asset_resolution_mode,
          },
          archived_result_content_sha256: 'archived-hash',
          recomputed_result_content_sha256: verifyMode === 'ok' ? 'archived-hash' : 'different-hash',
          archived_asset_resolution_mode: record.result.asset_resolution_mode,
          recomputed_asset_resolution_mode: record.result.asset_resolution_mode,
        }
        if (verifyMode === 'ok') {
          return {
            ...base, verified: true, identity_matched: true, numerical_matched: true,
            quality_matched: true, provenance_matched: true, identity_mismatches: [],
            numerical_mismatches: [], quality_mismatches: [], provenance_mismatches: [],
          }
        }
        return {
          ...base, verified: false, identity_matched: true, numerical_matched: false,
          quality_matched: true, provenance_matched: true, identity_mismatches: [],
          numerical_mismatches: ['fractions', 'theory_radiance_W_m2_sr_nm'],
          quality_mismatches: [], provenance_mismatches: [],
        }
      },
    }
    const h = makeHarness(harnessOptions)
    await h.controller.loadCRCatalog()
    h.controller.selectCRModel(MC45)
    h.controller.editCRDraft({ te_eV: '1.5', ne_m3: '1e17', include_lines: false })
    const result = await h.controller.runCRResearch()
    assert.ok(result)
    const saved = await h.controller.saveCurrentCRRun()
    assert.ok(saved)
    assert.equal(h.getState().crResearch.save_status.status, 'saved')
    assert.equal(h.getState().crResearch.saved_runs.length, 1)
    assert.equal(saved!.id, h.getState().crResearch.saved_runs[0].id)
    // Duplicate save request reuses backend idempotent archive entry.
    const duplicate = await h.controller.saveCurrentCRRun()
    assert.equal(duplicate?.id, saved!.id)
    assert.equal(sharedArchive.size, 1)

    // Simulate a fresh browser/server session: backend archive list restores the summary.
    const fresh = makeHarness(harnessOptions)
    await fresh.controller.loadCRCatalog()
    await fresh.controller.loadCRRuns()
    assert.equal(fresh.getState().crResearch.saved_runs.length, 1)
    assert.equal(fresh.getState().crResearch.saved_runs[0].result, undefined)
    const loaded = await fresh.controller.loadSavedCRRun(saved!.id)
    assert.ok(loaded?.result)
    assert.equal(loaded!.result?.observation_identity, result!.observation_identity)
    assert.equal(fresh.getState().crResearch.result?.observation_identity, result!.observation_identity)

    verifyMode = 'ok'
    const verified = await fresh.controller.reproduceSavedCRRun(saved!.id)
    assert.ok(verified?.verified)
    assert.equal(fresh.getState().crResearch.reproduction.status, 'valid')
    assert.equal(fresh.getState().crResearch.saved_runs[0].reproductionVerified, true)
    assert.equal(fresh.getState().crResearch.saved_runs[0].result?.observation_identity, result!.observation_identity)

    // Numerical mismatch must preserve original saved result, summary, hash and prior status; anomaly kept separately.
    verifyMode = 'mismatch'
    const mismatch = await fresh.controller.reproduceSavedCRRun(saved!.id)
    assert.equal(mismatch, null)
    assert.equal(fresh.getState().crResearch.reproduction.status, 'failed')
    assert.match(fresh.getState().crResearch.reproduction.error ?? '', /数值输出一致性：不一致/)
    assert.match(fresh.getState().crResearch.reproduction.error ?? '', /原保存结果与摘要未被修改/)
    assert.equal(fresh.getState().crResearch.saved_runs[0].reproductionVerified, true)
    assert.equal(fresh.getState().crResearch.saved_runs[0].result?.observation_identity, result!.observation_identity)
    assert.deepEqual(fresh.getState().crResearch.reproduction.anomaly?.verification.numerical_mismatches, ['fractions', 'theory_radiance_W_m2_sr_nm'])
    assert.equal(sharedArchive.get(saved!.id)?.result.observation_identity, result!.observation_identity)

    const deleted = await fresh.controller.deleteSavedCRRun(saved!.id)
    assert.equal(deleted, true)
    assert.equal(fresh.getState().crResearch.saved_runs.length, 0)
    assert.equal(sharedArchive.size, 0)
  })

  it('supports fixed-ne Te/ne scans and quasineutral Te scans using backend-returned ne while rejecting quasineutral ne scans', async () => {
    const h = makeHarness()
    await h.controller.loadCRCatalog()
    h.controller.selectCRModel('crv12_306state')
    // Fixed-ne Te scan with exact high-precision values.
    h.controller.editCRDraft({ mode: 'fixed_ne', te_eV: '1.5', ne_m3: '123456789.12345679' })
    const fixedTe = await h.controller.runCRScan('te_eV', [1.25, 1.734567890123456])
    assert.ok(fixedTe)
    assert.equal(h.getState().crResearch.scan.plan?.axis, 'te_eV')
    const scanBodies = h.calls.filter((call) => call.method === 'POST' && call.url === RESEARCH_URL).slice(-2).map((call) => call.body as Record<string, unknown>)
    assert.equal(scanBodies[0].ne_m3, 123456789.12345679)
    assert.equal(scanBodies[1].te_eV, 1.734567890123456)
    assert.equal(fixedTe![1].result.input.te_eV, 1.734567890123456)
    assert.equal(fixedTe![0].ne_m3, 123456789.12345679)

    // Fixed-ne ne scan.
    const highNe = Number('1.2345678901234567e18')
    const fixedNe = await h.controller.runCRScan('ne_m3', [1e16, highNe])
    assert.ok(fixedNe)
    const neBodies = h.calls.filter((call) => call.method === 'POST' && call.url === RESEARCH_URL).slice(-2).map((call) => call.body as Record<string, unknown>)
    assert.equal(neBodies[1].ne_m3, highNe)
    assert.equal(fixedNe![1].request.ne_m3, highNe)
    assert.equal(fixedNe![1].ne_m3, highNe)
    const plan = validateCRDraft(
      { ...h.getState().crResearch.draft, mode: 'quasineutral' },
      modelById(h.getState().crResearch.catalog, 'crv12_306state'),
    )
    assert.equal(plan.valid, true)
    assert.equal(plan.request?.ne_m3, null)

    // Quasineutral Te scan: no ne required in request; returned ne stored per point.
    h.controller.editCRDraft({ mode: 'quasineutral' })
    const quasiTe = await h.controller.runCRScan('te_eV', [1.2, 1.8])
    assert.ok(quasiTe)
    const quasiBodies = h.calls.filter((call) => call.method === 'POST' && call.url === RESEARCH_URL).slice(-2).map((call) => call.body as Record<string, unknown>)
    assert.equal(quasiBodies[0].mode, 'quasineutral')
    assert.equal(quasiBodies[0].ne_m3, null)
    assert.equal(quasiTe![0].result.input.ne_m3, null)
    assert.equal(quasiTe![0].ne_m3, 1.2e17)
    assert.equal(quasiTe![1].ne_m3, 1.8e17)

    // Quasineutral ne scan is rejected before any request.
    const before = h.calls.filter((call) => call.method === 'POST' && call.url === RESEARCH_URL).length
    const rejected = await h.controller.runCRScan('ne_m3', [1e17, 2e17])
    assert.equal(rejected, null)
    assert.equal(h.calls.filter((call) => call.method === 'POST' && call.url === RESEARCH_URL).length, before)
    assert.match(h.getState().crResearch.scan.error ?? '', /准中性模式不能扫描固定电子密度/)

    // McElroy frozen node scan still rejects off-node values.
    h.controller.selectCRModel(MC45)
    h.controller.editCRDraft({ mode: 'fixed_ne', te_eV: '1.5', ne_m3: '1e17' })
    const offNode = await h.controller.runCRScan('te_eV', [1.3, 1.5])
    assert.equal(offNode, null)
    assert.match(h.getState().crResearch.scan.error ?? '', /冻结温度节点/)
  })

  it('records failed scan points, continues remaining points and exports full request identities', async () => {
    const h = makeHarness({
      research: (body) => {
        if (body.te_eV === 1.75) return { status: 422, json: { detail: 'synthetic point failure' } }
        return { json: resultFor(body) }
      },
    })
    await h.controller.loadCRCatalog()
    h.controller.selectCRModel('crv12_306state')
    h.controller.editCRDraft({ mode: 'fixed_ne', te_eV: '1.5', ne_m3: '1e17' })
    const result = await h.controller.runCRScan('te_eV', [1.5, 1.75, 2.0])
    assert.equal(result, null)
    const scan = h.getState().crResearch.scan
    assert.equal(scan.status, 'failed')
    assert.deepEqual(scan.points.map((point) => point.value), [1.5, 2.0])
    assert.deepEqual(scan.failures.map((failure) => failure.value), [1.75])
    assert.match(scan.error ?? '', /1\.75/)
    const record = buildScanRecord(scan)
    assert.ok(record)
    assert.equal(record!.points.length, 3)
    assert.equal(record!.points[1].status, 'failed')
    assert.equal(record!.points[0].status, 'completed')
    assert.equal(record!.requests.length, 3)
    assert.equal(record!.points[0].condition_identity, scan.points[0].result.condition_identity)
  })

  it('treats exposure, conversion and include_lines changes as comparison draft staleness', () => {
    const model = catalogFixture().models.find((item) => item.model_id === 'crv12_306state')!
    const draft = { ...CR_DEFAULT_DRAFT, model_id: model.model_id, forward_mode: 'observe' as const }
    const base = validateCRDraft(draft, model).request!
    const reference = sharedConditionsFromRequest(base)
    assert.equal(sharedConditionsMatch(reference, sharedConditionsFromRequest(base)), true)
    for (const patch of [{ exposure_s: '0.02' }, { conversion_counts_m2_sr_per_joule: '2000' }, { include_lines: false }]) {
      const changed = sharedConditionsFromRequest(validateCRDraft(
        { ...draft, ...patch }, model,
      ).request!)
      assert.equal(sharedConditionsMatch(reference, changed), false)
    }
    const source = { ...draft, forward_mode: 'source' as const }
    assert.deepEqual(validateCRDraft(source, model).request,
      validateCRDraft({ ...source, exposure_s: '', instrument_fwhm_nm: '' }, model).request)
  })

  it('distinguishes archive payloads that share a physical source identity', () => {
    const source = {
      dataset_sha256: 'dataset', observation_identity: 'source',
      input: { model_id: MC45, forward: { observe: false }, include_lines: true },
    } as CRResearchResult
    const compact = { ...source, input: { ...source.input, include_lines: false } }
    assert.notEqual(savedResultKey(source), savedResultKey(compact))
    assert.equal(savedResultKey(source), savedResultKey(structuredClone(source)))
  })

  it('forbids mixing full coupled and fixed-Ar-II internal scopes in same-condition comparison and keeps independent identities', async () => {
    const h = makeHarness()
    await h.controller.loadCRCatalog()
    h.controller.selectCRModel('crv12_306state')
    h.controller.editCRDraft({ mode: 'fixed_ne', te_eV: '1.5', ne_m3: '1e17', total_ar_m3: '1e18' })

    const mixed = await h.controller.runCRComparison(['crv12_306state', MC250])
    assert.equal(mixed, null)
    assert.match(h.getState().crResearch.comparison.error ?? '', /密度含义不同|禁止标记为同物理工况/)
    assert.equal(h.calls.filter((call) => call.method === 'POST' && call.url === RESEARCH_URL).length, 0)

    // Invalid selection check uses the shared contract.
    const evalPlanned = buildComparisonPlan(h.getState().crResearch.catalog, h.getState().crResearch.draft, ['crv12_306state', MC250])
    assert.equal(evalPlanned.valid, false)

    // Valid same-scope comparison keeps per-model identities and continues after a runtime failure.
    let failMc45 = true
    const h2 = makeHarness({
      research: (body) => {
        if (body.model_id === MC45 && failMc45) {
          failMc45 = false
          return { status: 422, json: { detail: 'runtime failure for one model' } }
        }
        return { json: resultFor(body) }
      },
    })
    await h2.controller.loadCRCatalog()
    h2.controller.selectCRModel('crv12_306state')
    h2.controller.editCRDraft({ mode: 'fixed_ne', te_eV: '1.5', ne_m3: '1e17', total_ar_m3: '1e18' })
    const compared = await h2.controller.runCRComparison(['crv12_306state', MC45])
    assert.equal(compared, null)
    const comparison = h2.getState().crResearch.comparison
    assert.equal(comparison.status, 'failed')
    assert.equal(comparison.results.length, 1)
    assert.equal(comparison.failures.length, 1)
    assert.equal(comparison.failures[0].model_id, MC45)
    const plan = comparison.plan
    assert.ok(plan)
    assert.notEqual(plan!.models[0].request.model_id, plan!.models[1].request.model_id)
    const record = buildComparisonRecord(plan!, comparison.results, comparison.failures)
    assert.equal(record.condition_identity_policy, 'per_model_independent')
    assert.equal('condition_identity' in record, false)
    assert.equal(record.models[0].condition_identity, comparison.results[0].condition_identity)
    assert.equal(record.models[1].status, 'failed')
    assert.equal(record.models[1].condition_identity, null)

    // Internal model retains standalone/own-scope research and is not silently compared with full models.
    h2.controller.selectCRModel(MC250)
    h2.controller.editCRDraft({ mode: 'fixed_ne', te_eV: '1.5', ne_m3: '1e17', total_ar_m3: '3e17' })
    const internal = await h2.controller.runCRResearch()
    assert.ok(internal)
    assert.equal(internal!.model_scope, 'internal_ar2_fixed_density_comparison')
  })

  it('uses the existing identify-lines contract for CR source/instrument views without claiming parameter inversion', async () => {
    const h = makeHarness()
    await h.controller.loadCRCatalog()
    h.controller.selectCRModel('crv12_306state')
    h.controller.editCRDraft({ mode: 'fixed_ne', te_eV: '1.5', ne_m3: '1e17', include_lines: false })
    const result = await h.controller.runCRResearch()
    assert.ok(result)
    const sourceResponse = await h.controller.identifyCRSpectrum('source')
    assert.ok(sourceResponse)
    const sourceCall = h.calls.filter((call) => call.url === '/api/diagnostics/identify-lines').at(-1)
    assert.ok(sourceCall)
    const sourceBody = sourceCall!.body as Record<string, unknown>
    assert.deepEqual(sourceBody.wavelength_nm, result!.theory_wavelength_nm)
    assert.deepEqual(sourceBody.intensity, result!.theory_radiance_W_m2_sr_nm)
    assert.equal(sourceBody.wavelength_medium, 'vacuum')
    assert.equal(h.getState().analysis.crLineId.source_key, `${result!.observation_identity}:source`)
    assert.equal(h.getState().analysis.crLineId.mode, 'source')
    assert.equal(h.getState().analysis.crLineId.result?.peak_count, 1)

    const instrumentResponse = await h.controller.identifyCRSpectrum('instrument')
    assert.ok(instrumentResponse)
    const instrumentBody = h.calls.filter((call) => call.url === '/api/diagnostics/identify-lines').at(-1)!.body as Record<string, unknown>
    assert.deepEqual(instrumentBody.wavelength_nm, result!.instrument_pixel_nm)
    assert.deepEqual(instrumentBody.intensity, result!.instrument_expected_counts)
    assert.equal(h.getState().analysis.crLineId.mode, 'instrument')
    assert.equal(h.getState().analysis.crLineId.source_key, `${result!.observation_identity}:instrument`)
  })

  it('protects concurrent saves: late old-result success/failure never overwrites new result save status and same-result saves deduplicate', async () => {
    const delays = new Map<string, { promise: Promise<void>; resolve: () => void; reject: (error: Error) => void }>()
    const h = makeHarness({
      saveDelay: (result) => {
        const key = result.observation_identity
        let entry = delays.get(key)
        if (!entry) {
          const deferred = Promise.withResolvers<void>()
          entry = { promise: deferred.promise, resolve: deferred.resolve, reject: deferred.reject }
          delays.set(key, entry)
        }
        return entry.promise
      },
    })
    const waitUntil = async (condition: () => boolean) => {
      for (let index = 0; index < 100 && !condition(); index += 1) await new Promise((resolve) => setTimeout(resolve, 0))
      assert.equal(condition(), true)
    }
    const postRuns = () => h.calls.filter((call) => call.method === 'POST' && call.url === RUNS_URL)
    await h.controller.loadCRCatalog()
    h.controller.selectCRModel('crv12_306state')
    h.controller.editCRDraft({ mode: 'fixed_ne', te_eV: '1.5', ne_m3: '1e17' })
    const resultA = await h.controller.runCRResearch()
    assert.ok(resultA)
    const saveA = h.controller.saveCurrentCRRun()
    await waitUntil(() => delays.has(resultA!.observation_identity))
    const saveADuplicate = h.controller.saveCurrentCRRun()
    assert.equal(postRuns().length, 1, 'same-result in-flight save must not issue a duplicate POST')
    assert.equal(h.getState().crResearch.save_status.status, 'saving')
    delays.get(resultA!.observation_identity)!.resolve()
    const savedA = await saveA
    const savedADuplicateResult = await saveADuplicate
    assert.equal(savedADuplicateResult?.id, savedA?.id)
    assert.equal(postRuns().length, 1)
    assert.equal(h.getState().crResearch.save_status.run_id, savedA!.id)

    // Distinct result A2 starts a slow save; then a newer result B starts and finishes first.
    h.controller.editCRDraft({ te_eV: '1.75' })
    const resultA2 = await h.controller.runCRResearch()
    assert.ok(resultA2 && resultA2.observation_identity !== resultA!.observation_identity)
    const slowSaveA2 = h.controller.saveCurrentCRRun()
    await waitUntil(() => delays.has(resultA2!.observation_identity))
    assert.equal(postRuns().length, 2)
    assert.equal(h.getState().crResearch.save_status.status, 'saving')
    const requestB = {
      model_id: 'crv12_306state', mode: 'fixed_ne', te_eV: 2, ne_m3: 1e17, total_ar_m3: 1e18,
      los_m: 0.05, min_nm: 300, max_nm: 900, gaussian_sigma_nm: 0.05, instrument_fwhm_nm: 0.2,
      exposure_s: 0.01, conversion_counts_m2_sr_per_joule: 1000, pixel_count: 2048, include_lines: true,
    } as CRResearchRequest
    const resultB = resultFor(requestB, 'B')
    h.controller.loadCRResult(resultB)
    assert.equal(h.getState().crResearch.save_status.status, 'idle')
    const saveB = h.controller.saveCurrentCRRun()
    await waitUntil(() => delays.has(resultB.observation_identity))
    assert.equal(postRuns().length, 3)
    delays.get(resultB.observation_identity)!.resolve()
    const savedB = await saveB
    assert.ok(savedB)
    assert.equal(h.getState().crResearch.result?.observation_identity, resultB.observation_identity)
    assert.equal(h.getState().crResearch.save_status.run_id, savedB!.id)
    // Late success of A2 must not overwrite B's save status, but its own archive record is retained.
    delays.get(resultA2!.observation_identity)!.resolve()
    const savedA2 = await slowSaveA2
    assert.ok(savedA2)
    assert.equal(h.getState().crResearch.save_status.run_id, savedB!.id)
    assert.equal(h.getState().crResearch.save_status.status, 'saved')
    assert.equal(h.getState().crResearch.result?.observation_identity, resultB.observation_identity)
    assert.equal(postRuns().length, 3)
    assert.equal(h.getState().crResearch.saved_runs.length, 3)
    assert.equal(h.getState().crResearch.saved_runs.some((run) => run.id === savedA!.id), true)
    assert.equal(h.getState().crResearch.saved_runs.some((run) => run.id === savedA2!.id), true)
    assert.equal(h.getState().crResearch.saved_runs.some((run) => run.id === savedB!.id), true)

    // Late failure of another old result must not overwrite current result status or pollute archive errors.
    const resultC = resultFor({ ...requestB, te_eV: 2.25 } as CRResearchRequest, 'C')
    h.controller.loadCRResult(resultC)
    const failedSaveC = h.controller.saveCurrentCRRun()
    await waitUntil(() => delays.has(resultC.observation_identity))
    h.controller.loadCRResult(resultB)
    assert.equal(h.getState().crResearch.save_status.status, 'idle')
    delays.get(resultC.observation_identity)!.reject(new Error('late save failure for old result'))
    assert.equal(await failedSaveC, null)
    assert.equal(h.getState().crResearch.result?.observation_identity, resultB.observation_identity)
    assert.equal(h.getState().crResearch.save_status.status, 'idle')
    assert.equal(h.getState().crResearch.archive_error, null)
  })

  it('aborts an in-flight archive detail load when a newer research result is loaded so late archive data cannot overwrite it', async () => {
    const detailStarted = Promise.withResolvers<void>()
    const detailRelease = Promise.withResolvers<void>()
    let holdDetail = false
    const h = makeHarness({
      detailDelay: async (runId) => {
        if (holdDetail) {
          detailStarted.resolve()
          await detailRelease.promise
        }
        void runId
      },
    })
    await h.controller.loadCRCatalog()
    h.controller.selectCRModel('crv12_306state')
    h.controller.editCRDraft({ mode: 'fixed_ne', te_eV: '1.5', ne_m3: '1e17' })
    const resultA = await h.controller.runCRResearch()
    assert.ok(resultA)
    const saved = await h.controller.saveCurrentCRRun()
    assert.ok(saved)
    holdDetail = true
    const loadPromise = h.controller.loadSavedCRRun(saved!.id)
    await detailStarted.promise
    assert.equal(h.getState().crResearch.archive_action.kind, 'loading')
    const requestB = {
      model_id: 'crv12_306state', mode: 'fixed_ne', te_eV: 2, ne_m3: 1e17, total_ar_m3: 1e18,
      los_m: 0.05, min_nm: 300, max_nm: 900, gaussian_sigma_nm: 0.05, instrument_fwhm_nm: 0.2,
      exposure_s: 0.01, conversion_counts_m2_sr_per_joule: 1000, pixel_count: 2048, include_lines: true,
    } as CRResearchRequest
    const resultB = resultFor(requestB, 'newer-result')
    h.controller.loadCRResult(resultB)
    assert.equal(h.getState().crResearch.result?.observation_identity, resultB.observation_identity)
    assert.equal(h.getState().crResearch.archive_action.kind, null)
    detailRelease.resolve()
    const late = await loadPromise
    assert.equal(late, null)
    assert.equal(h.getState().crResearch.result?.observation_identity, resultB.observation_identity)
  })

  it('loading an archived run aborts an in-flight research wait so a late calculation cannot overwrite the restored archive result', async () => {
    let researchCalls = 0
    const lateStarted = Promise.withResolvers<void>()
    const lateRelease = Promise.withResolvers<void>()
    const h = makeHarness({
      research: async (body) => {
        researchCalls += 1
        if (researchCalls === 1) return { json: resultFor(body) }
        lateStarted.resolve()
        await lateRelease.promise
        return { json: resultFor(body, 'late-after-archive-load') }
      },
    })
    await h.controller.loadCRCatalog()
    h.controller.selectCRModel('crv12_306state')
    h.controller.editCRDraft({ mode: 'fixed_ne', te_eV: '1.5', ne_m3: '1e17' })
    const first = await h.controller.runCRResearch()
    const saved = await h.controller.saveCurrentCRRun()
    assert.ok(first && saved)
    h.controller.editCRDraft({ te_eV: '2' })
    const pending = h.controller.runCRResearch()
    await lateStarted.promise
    assert.equal(h.getState().crResearch.status, 'pending')
    const loaded = await h.controller.loadSavedCRRun(saved!.id)
    assert.ok(loaded?.result)
    assert.equal(h.getState().crResearch.status, 'valid')
    assert.equal(h.getState().crResearch.result?.observation_identity, first!.observation_identity)
    assert.equal(h.getState().crResearch.pending_request, null)
    lateRelease.resolve()
    await pending
    assert.equal(h.getState().crResearch.result?.observation_identity, first!.observation_identity)
    assert.equal(h.getState().crResearch.status, 'valid')
  })

  it('does not overwrite a loaded result with a late response after loading another result and clears stale draft state', async () => {
    let release: ((value: { json: unknown }) => void) | null = null
    let first = true
    const h = makeHarness({
      research: (body) => {
        if (first) {
          first = false
          return new Promise((resolve) => { release = resolve }).then((response) => ({ json: resultFor(body, String(response.json)) }))
        }
        return { json: resultFor(body, 'immediate') }
      },
    })
    await h.controller.loadCRCatalog()
    h.controller.selectCRModel('crv12_306state')
    h.controller.editCRDraft({ mode: 'fixed_ne', te_eV: '1.5', ne_m3: '1e17' })
    const pending = h.controller.runCRResearch()
    const immediateResult = resultFor({ ...h.getState().crResearch.draft, model_id: 'crv12_306state', mode: 'fixed_ne', te_eV: 2, ne_m3: 1e17, total_ar_m3: 1e18, los_m: 0.05, min_nm: 300, max_nm: 900, gaussian_sigma_nm: 0.05, instrument_fwhm_nm: 0.2, exposure_s: 0.01, conversion_counts_m2_sr_per_joule: 1000, pixel_count: 2048, include_lines: true } as CRResearchRequest, 'loaded')
    h.controller.loadCRResult(immediateResult)
    assert.equal(h.getState().crResearch.status, 'valid')
    assert.equal(h.getState().crResearch.result?.observation_identity, immediateResult.observation_identity)
    release?.({ json: 'late' })
    await pending
    assert.equal(h.getState().crResearch.result?.observation_identity, immediateResult.observation_identity)
    assert.equal(h.getState().crResearch.status, 'valid')
  })

  it('validates R4.10 DCMS open-boundary, slab transfer, and bi-Maxwellian draft contracts', () => {
    const catalog = catalogFixture()
    const baseModel = modelById(catalog, 'crv12_306state')!
    const mcModel = modelById(catalog, MC45)!

    // Default draft omits boundary and transfer.
    const defaultVal = validateCRDraft({ ...CR_DEFAULT_DRAFT, model_id: 'crv12_306state' }, baseModel)
    assert.equal(defaultVal.valid, true)
    assert.equal('boundary' in defaultVal.request!, false)
    assert.equal(defaultVal.request!.forward?.transfer, undefined)

    // Happy path: open-boundary + self-consistent trapping + uniform_slab_isolated_v1.
    const openDraft = {
      ...CR_DEFAULT_DRAFT,
      model_id: 'crv12_306state',
      mode: 'fixed_ne' as const,
      te_eV: '2',
      ne_m3: '5e16',
      density_input_mode: 'pressure' as const,
      pressure_Pa: '0.55',
      gas_temperature_K: '400',
      min_nm: '200',
      max_nm: '1100',
      open_boundary_enabled: true,
      ion_loss_mode: 'bohm_unmagnetized_ref_v1' as const,
      effective_loss_length_m: '0.02',
      sheath_edge_factor: '0.5',
      metastable_wall_loss_s: '1000',
      escape_factor_mode: 'voigt_slab_self_consistent_v1' as const,
      transfer_mode: 'uniform_slab_isolated_v1' as const,
    }
    const openVal = validateCRDraft(openDraft, baseModel)
    assert.equal(openVal.valid, true, JSON.stringify(openVal.issues))
    assert.equal(openVal.request!.boundary?.ion_loss_mode, 'bohm_unmagnetized_ref_v1')
    assert.equal(openVal.request!.boundary?.escape_factor_mode, 'voigt_slab_self_consistent_v1')
    assert.equal(openVal.request!.forward?.transfer, 'uniform_slab_isolated_v1')
    assert.equal('hot_electron_fraction' in openVal.request!.boundary!, false)
    assert.equal(draftMatchesRequest(openDraft, openVal.request!), true)
    assert.equal(requestEquals(openVal.request!, { ...openVal.request! }), true)
    // Backend populates default trapping_scope/hot_electron_fraction and may reorder keys.
    const backendEchoBoundary = {
      trapping_scope: 'ar1_ground_and_4s' as const,
      hot_electron_fraction: 0,
      escape_factor_mode: 'voigt_slab_self_consistent_v1' as const,
      metastable_wall_loss_s: 1000,
      sheath_edge_factor: 0.5,
      effective_loss_length_m: 0.02,
      ion_loss_mode: 'bohm_unmagnetized_ref_v1' as const,
      policy: 'dcms_open_boundary_v1' as const,
    }
    const echoedReq = { ...openVal.request!, boundary: backendEchoBoundary }
    assert.equal(requestEquals(openVal.request!, echoedReq), true)
    assert.deepEqual(
      resultPlanIssues(openVal.request!, resultFor(echoedReq), baseModel),
      [],
    )

    // Rejects quasineutral with open boundary.
    const qnVal = validateCRDraft({ ...openDraft, mode: 'quasineutral' }, baseModel)
    assert.equal(qnVal.valid, false)
    assert.ok(qnVal.issues.some((issue) => issue.message.includes('fixed_ne')))

    // Rejects missing Tg for self-consistent trapping in density mode.
    const noTgVal = validateCRDraft(
      { ...openDraft, density_input_mode: 'density', gas_temperature_K: '' },
      baseModel,
    )
    assert.equal(noTgVal.valid, false)
    assert.ok(noTgVal.issues.some((issue) => issue.field === 'gas_temperature_K'))

    // Rejects uniform_slab_grid_v1 without physical_voigt_v1.
    const gridNoVoigt = validateCRDraft(
      { ...openDraft, transfer_mode: 'uniform_slab_grid_v1', line_policy: 'thin_gaussian_v1' },
      baseModel,
    )
    assert.equal(gridNoVoigt.valid, false)
    assert.ok(gridNoVoigt.issues.some((issue) => issue.message.includes('uniform_slab_grid_v1')))

    // Bi-Maxwellian validation & McElroy node enforcement.
    const badHotTe = validateCRDraft(
      { ...openDraft, hot_electron_fraction: '0.05', hot_electron_temperature_eV: '2' },
      baseModel,
    )
    assert.equal(badHotTe.valid, false)
    assert.ok(badHotTe.issues.some((issue) => issue.field === 'hot_electron_temperature_eV'))

    const offNodeHot = validateCRDraft(
      {
        ...openDraft,
        model_id: MC45,
        hot_electron_fraction: '0.05',
        hot_electron_temperature_eV: '3.1',
      },
      mcModel,
    )
    assert.equal(offNodeHot.valid, false)
    assert.ok(offNodeHot.issues.some((issue) => issue.message.includes('冻结节点')))

    const goodBi = validateCRDraft(
      {
        ...openDraft,
        model_id: MC45,
        hot_electron_fraction: '0.05',
        hot_electron_temperature_eV: '4.5',
      },
      mcModel,
    )
    assert.equal(goodBi.valid, true, JSON.stringify(goodBi.issues))
    assert.equal(goodBi.request!.boundary?.hot_electron_fraction, 0.05)
    assert.equal(goodBi.request!.boundary?.hot_electron_temperature_eV, 4.5)
    assert.equal(draftMatchesRequest(
      {
        ...openDraft,
        model_id: MC45,
        hot_electron_fraction: '0.05',
        hot_electron_temperature_eV: '4.5',
      },
      goodBi.request!,
    ), true)

    // sharedConditionsMatch distinguishes boundary and transfer changes.
    assert.equal(
      sharedConditionsMatch(
        sharedConditionsFromRequest(openVal.request!),
        sharedConditionsFromRequest(defaultVal.request!),
      ),
      false,
    )
    assert.equal(
      requestEquals(openVal.request!, { ...openVal.request!, boundary: undefined }),
      false,
    )

    // Minimal boundary omitting metastable_wall_loss_s hydrates to backend default '0'.
    const minimalReq: CRResearchRequest = {
      ...openVal.request!,
      boundary: {
        ion_loss_mode: 'bohm_unmagnetized_ref_v1',
        effective_loss_length_m: 0.02,
        escape_factor_mode: 'voigt_slab_self_consistent_v1',
      },
    }
    const hydrated = draftFromRequest(minimalReq)
    assert.equal(hydrated.metastable_wall_loss_s, '0')
    assert.equal(draftMatchesRequest(hydrated, minimalReq), true)

    // Omitting boundary falls back to default '1000'.
    const noBoundaryHydrated = draftFromRequest({ ...openVal.request!, boundary: undefined })
    assert.equal(noBoundaryHydrated.metastable_wall_loss_s, '1000')
    assert.equal(noBoundaryHydrated.open_boundary_enabled, false)
  })

  it('validates and round-trips specified_state species densities cleanly', () => {
    const baseModel = modelEntry({
      model_id: 'crv12_306state',
      version_label: 'CR 306',
      role: 'current_research_candidate',
      supports_specified_state: true,
    }) as CRModelInfo
    const internalModel = modelEntry({
      model_id: MC250,
      model_scope: 'internal_ar2_fixed_density_comparison',
      supported_modes: ['fixed_ne'],
      supports_specified_state: false,
    }) as CRModelInfo
    const specDraft = {
      ...CR_DEFAULT_DRAFT,
      model_id: baseModel.model_id,
      mode: 'specified_state' as const,
      te_eV: '2.5',
      ne_m3: '5e16',
      species_ar1_m3: '9.95e19',
      species_ar2_m3: '5e16',
      species_ar3_m3: '0',
      forward_mode: 'observe' as const,
    }
    const ok = validateCRDraft(specDraft, baseModel)
    assert.equal(ok.valid, true, JSON.stringify(ok.issues))
    assert.deepEqual(ok.request!.species_densities_m3, { ArI: 9.95e19, ArII: 5e16, ArIII: 0 })
    assert.equal(ok.request!.mode, 'specified_state')
    assert.equal(draftMatchesRequest(draftFromRequest(ok.request!), ok.request!), true)
    assert.equal(
      requestEquals(ok.request!, {
        ...ok.request!,
        species_densities_m3: { ArI: 9.9e19, ArII: 1e17, ArIII: 0 },
      }),
      false,
    )
    const zeroSum = validateCRDraft(
      { ...specDraft, species_ar1_m3: '0', species_ar2_m3: '0', species_ar3_m3: '0' },
      baseModel,
    )
    assert.equal(zeroSum.valid, false)
    const rejectedPressure = validateCRDraft(
      { ...specDraft, density_input_mode: 'pressure' },
      baseModel,
    )
    assert.equal(rejectedPressure.valid, false)
    const rejectedIonLoss = validateCRDraft(
      { ...specDraft, open_boundary_enabled: true, ion_loss_mode: 'bohm_unmagnetized_ref_v1' },
      baseModel,
    )
    assert.equal(rejectedIonLoss.valid, false)
    const rejectedInternal = validateCRDraft(specDraft, internalModel)
    assert.equal(rejectedInternal.valid, false)

    // Sparse specified_state requests hydrate omitted species to '0', not non-zero defaults.
    const pureAr2Req: CRResearchRequest = {
      ...ok.request!,
      species_densities_m3: { ArII: 1e16 },
    }
    const pureAr2Draft = draftFromRequest(pureAr2Req)
    assert.equal(pureAr2Draft.species_ar1_m3, '0')
    assert.equal(pureAr2Draft.species_ar2_m3, '10000000000000000')
    assert.equal(pureAr2Draft.species_ar3_m3, '0')
    assert.equal(draftMatchesRequest(pureAr2Draft, pureAr2Req), true)

    const pureAr1Req: CRResearchRequest = {
      ...ok.request!,
      species_densities_m3: { ArI: 9.95e19 },
    }
    const pureAr1Draft = draftFromRequest(pureAr1Req)
    assert.equal(pureAr1Draft.species_ar1_m3, '99500000000000000000')
    assert.equal(pureAr1Draft.species_ar2_m3, '0')
    assert.equal(pureAr1Draft.species_ar3_m3, '0')
    assert.equal(draftMatchesRequest(pureAr1Draft, pureAr1Req), true)

    // Unused total_ar_m3 does not cause requestEquals mismatch for specified_state.
    assert.equal(
      requestEquals(ok.request!, { ...ok.request!, total_ar_m3: 1e18 }),
      true,
    )
  })
})
