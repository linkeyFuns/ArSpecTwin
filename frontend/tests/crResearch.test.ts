import assert from 'node:assert/strict'
import { createHash } from 'node:crypto'
import { describe, it } from 'node:test'
import {
  createInitialWorkbenchState,
  createWorkbenchController,
  workbenchReducer,
  type WorkbenchState,
} from '../src/hooks/workbenchState.ts'
import type { CRModelCatalog, CRResearchRequest, CRResearchResult } from '../src/types/crResearch.ts'
import {
  draftFromRequest,
  groupCRModels,
  modelById,
  preferredCRModelId,
  validateCRDraft,
} from '../src/utils/crResearch.ts'

const MODELS_URL = '/api/scene-lab/virtual/coupled-cr/models'
const RESEARCH_URL = '/api/scene-lab/virtual/coupled-cr/research'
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
  const input = structuredClone(request)
  const conditionPayload = {
    mode: input.mode ?? 'fixed_ne', te_eV: input.te_eV, ne_m3: input.ne_m3 ?? null, total_ar_m3: input.total_ar_m3,
    los_m: input.los_m, min_nm: input.min_nm, max_nm: input.max_nm, gaussian_sigma_nm: input.gaussian_sigma_nm,
    instrument_fwhm_nm: input.instrument_fwhm_nm, exposure_s: input.exposure_s,
    conversion_counts_m2_sr_per_joule: input.conversion_counts_m2_sr_per_joule, pixel_count: input.pixel_count,
    include_lines: input.include_lines,
  }
  const conditionIdentity = sha(conditionPayload)
  const observationIdentity = sha({ model_id: input.model_id, conditionIdentity, observationSalt })
  const internal = input.model_id === MC250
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
    temperature_evaluation: input.model_id.startsWith('crv13_mcelroy') ? 'mcelroy-tabulated-nodes/1' : 'default',
    fractions: internal ? { ArII: 1 } : { ArI: 0.1, ArII: 0.9, ArIII: 0 },
    line_count: 2,
    key_lines: [{ name: 'Ar II 480.74 nm', transition_id: 't-480', wavelength_nm: 480.74, radiance_W_m2_sr: input.te_eV === 1.5 ? 1.0 : 2.0, status: 'defined' }],
    main_lines: [{ transition_id: 't-480', upper_level_id: 'u1', lower_level_id: 'l1', wavelength_nm: 480.74, wavelength_medium: 'vacuum', radiance_W_m2_sr: 1.0 }],
    lines: [],
    populations_m3: { 'ArI:1': 1e16, 'ArII:1': 1e15 },
    theory_wavelength_nm: [300, 900],
    theory_radiance_W_m2_sr_nm: [0, 1],
    instrument_pixel_nm: [300, 900],
    instrument_expected_counts: [0, 1],
    instrument_saturated_pixels: 0,
    full_line_radiance_W_m2_sr: 1,
    visible_line_radiance_W_m2_sr: 1,
    ne_m3: input.mode === 'quasineutral' ? 1e17 : Number(input.ne_m3),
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
    source_versions: {},
    timings_s: { solve: 0.01 },
  } as CRResearchResult
}

function makeHarness(options: { observationSalt?: () => string } = {}) {
  let state: WorkbenchState = createInitialWorkbenchState()
  const calls: Array<{ method: string; url: string; body: unknown }> = []
  const fetchImpl = (async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input)
    const method = init?.method ?? 'GET'
    const body = typeof init?.body === 'string' ? JSON.parse(init.body) : undefined
    calls.push({ method, url, body })
    let payload: unknown
    if (method === 'GET' && url === MODELS_URL) payload = catalogFixture()
    else if (method === 'POST' && url === RESEARCH_URL) payload = resultFor(body as CRResearchRequest, options.observationSalt?.() ?? '')
    else throw new Error(`unexpected ${method} ${url}`)
    return new Response(JSON.stringify(payload), { status: 200, headers: { 'Content-Type': 'application/json' } })
  }) as typeof fetch
  const controller = createWorkbenchController(
    () => state,
    (action) => { state = workbenchReducer(state, action) },
    { fetchImpl },
  )
  return { getState: () => state, controller, calls }
}

describe('R3.1 CR research shared state and model constraints', () => {
  it('groups registered models by scientific role and prefers an available explicit research candidate', async () => {
    const h = makeHarness()
    const catalog = await h.controller.loadCRCatalog()
    assert.ok(catalog)
    const groups = groupCRModels(catalog!.models)
    assert.deepEqual(groups.map((group) => group.id), ['primary', 'research', 'internal', 'sensitivity', 'historical'])
    assert.equal(groups.find((group) => group.id === 'research')?.models[0].model_id, MC45)
    assert.equal(preferredCRModelId(catalog), MC45)
    assert.equal(h.getState().crResearch.selected_model_id, MC45)
    assert.equal(h.getState().crResearch.draft.model_id, MC45)
    assert.equal(h.getState().crResearch.draft.te_eV, '1.5')
    assert.equal(h.getState().crResearch.draft.mode, 'fixed_ne')
  })

  it('validates frozen McElroy temperature nodes, hard bounds, applicability-domain warnings and internal density scope', async () => {
    const h = makeHarness()
    await h.controller.loadCRCatalog()
    const catalog = h.getState().crResearch.catalog
    const mc45 = modelById(catalog, MC45)!
    const mc250 = modelById(catalog, MC250)!
    const base = { ...h.getState().crResearch.draft }

    assert.equal(validateCRDraft(base, mc45).valid, true)
    const offNode = validateCRDraft({ ...base, te_eV: '1.3' }, mc45)
    assert.equal(offNode.valid, false)
    assert.match(offNode.issues.map((issue) => issue.message).join(' '), /冻结温度节点/)
    const outsideDomain = validateCRDraft({ ...base, te_eV: '4.0' }, mc45)
    assert.equal(outsideDomain.valid, true)
    assert.equal(outsideDomain.warnings.length, 1)
    assert.match(outsideDomain.warnings[0], /超出已扫描证据域/)

    const internalQuasi = validateCRDraft({ ...base, model_id: MC250, mode: 'quasineutral' }, mc250)
    assert.equal(internalQuasi.valid, false)
    assert.match(internalQuasi.issues.map((issue) => issue.message).join(' '), /不支持/)
    const internalFixed = validateCRDraft({ ...base, model_id: MC250, total_ar_m3: '3e17' }, mc250)
    assert.equal(internalFixed.valid, true)
    assert.equal(internalFixed.request?.total_ar_m3, 3e17)

    h.controller.selectCRModel(MC250)
    assert.equal(h.getState().crResearch.draft.model_id, MC250)
    assert.equal(h.getState().crResearch.draft.mode, 'fixed_ne')
    h.controller.editCRDraft({ te_eV: '1.3' })
    assert.equal(validateCRDraft(h.getState().crResearch.draft, mc250).valid, false)
  })

  it('keeps shared results across parameter edits as stale, saves/loads runs and verifies reproduction identity', async () => {
    let salt = ''
    const h = makeHarness({ observationSalt: () => salt })
    await h.controller.loadCRCatalog()
    h.controller.editCRDraft({ te_eV: '1.5', ne_m3: '1e17', total_ar_m3: '1e18' })
    const result = await h.controller.runCRResearch()
    assert.ok(result)
    assert.equal(h.getState().crResearch.status, 'valid')
    assert.equal(h.getState().crResearch.result?.model_id, MC45)
    const callBody = h.calls.filter((call) => call.url === RESEARCH_URL).at(-1)?.body as Record<string, unknown>
    assert.equal(callBody.te_eV, 1.5)
    assert.equal(callBody.ne_m3, 1e17)
    assert.equal(callBody.mode, 'fixed_ne')
    assert.equal(callBody.min_nm, 300)
    assert.equal(callBody.max_nm, 900)
    assert.equal(callBody.pixel_count, 2048)

    h.controller.editCRDraft({ ne_m3: '2e17' })
    assert.equal(h.getState().crResearch.status, 'stale')
    assert.ok(h.getState().crResearch.result, 'result must be preserved (not cleared) on parameter edit')
    assert.equal(h.getState().crResearch.result?.input.ne_m3, 1e17)

    const saved = h.controller.saveCurrentCRRun()
    assert.ok(saved)
    assert.equal(h.getState().crResearch.saved_runs.length, 1)
    assert.equal(saved!.id, result!.observation_identity.slice(0, 12))
    h.controller.editCRDraft({ ne_m3: '3e17' })
    const loaded = h.controller.loadSavedCRRun(saved!.id)
    assert.ok(loaded)
    assert.equal(h.getState().crResearch.draft.ne_m3, '1e17')
    assert.equal(h.getState().crResearch.status, 'valid')
    assert.equal(h.getState().crResearch.result?.observation_identity, result!.observation_identity)

    const reproduced = await h.controller.reproduceSavedCRRun(saved!.id)
    assert.ok(reproduced)
    assert.equal(h.getState().crResearch.reproduction.status, 'valid')
    assert.equal(h.getState().crResearch.saved_runs[0].reproductionVerified, true)
    assert.equal(h.getState().crResearch.saved_runs[0].result?.observation_identity, result!.observation_identity)

    salt = 'changed'
    const mismatched = await h.controller.reproduceSavedCRRun(saved!.id)
    assert.equal(mismatched, null)
    assert.equal(h.getState().crResearch.saved_runs[0].reproductionVerified, false)
    assert.equal(h.getState().crResearch.reproduction.status, 'failed')
    assert.match(h.getState().crResearch.reproduction.error ?? '', /不一致/)

    h.controller.deleteSavedCRRun(saved!.id)
    assert.equal(h.getState().crResearch.saved_runs.length, 0)
  })

  it('runs sequential same-condition model comparison and explicit CR parameter scans through the real research endpoint', async () => {
    const h = makeHarness()
    await h.controller.loadCRCatalog()
    h.controller.editCRDraft({ te_eV: '1.5', ne_m3: '1e17', total_ar_m3: '1e18' })

    const compared = await h.controller.runCRComparison(['crv12_306state', MC45])
    assert.ok(compared)
    assert.equal(compared!.length, 2)
    assert.equal(h.getState().crResearch.comparison.status, 'valid')
    const comparisonCalls = h.calls.filter((call) => call.url === RESEARCH_URL)
    assert.equal(comparisonCalls.length, 2)
    const firstBody = comparisonCalls[0].body as Record<string, unknown>
    const secondBody = comparisonCalls[1].body as Record<string, unknown>
    assert.equal(firstBody.model_id, 'crv12_306state')
    assert.equal(secondBody.model_id, MC45)
    assert.equal(firstBody.te_eV, secondBody.te_eV)
    assert.equal(firstBody.ne_m3, secondBody.ne_m3)
    assert.equal(firstBody.min_nm, secondBody.min_nm)

    const callsBeforeRejected = h.calls.filter((call) => call.url === RESEARCH_URL).length
    h.controller.editCRDraft({ mode: 'quasineutral' })
    const rejected = await h.controller.runCRComparison(['crv12_306state', MC250])
    assert.equal(rejected, null)
    assert.equal(h.calls.filter((call) => call.url === RESEARCH_URL).length, callsBeforeRejected)
    assert.match(h.getState().crResearch.comparison.error ?? '', /不兼容/)

    h.controller.editCRDraft({ mode: 'fixed_ne', te_eV: '1.5', ne_m3: '1e17' })
    const scanned = await h.controller.runCRScan('te_eV', [1.5, 2.0])
    assert.ok(scanned)
    assert.equal(scanned!.length, 2)
    assert.equal(h.getState().crResearch.scan.status, 'valid')
    assert.equal(h.getState().crResearch.scan.axis, 'te_eV')
    assert.deepEqual(h.getState().crResearch.scan.points.map((point) => point.te_eV), [1.5, 2.0])

    const callsBeforeNodeReject = h.calls.filter((call) => call.url === RESEARCH_URL).length
    const nodeRejected = await h.controller.runCRScan('te_eV', [1.3, 1.5])
    assert.equal(nodeRejected, null)
    assert.equal(h.calls.filter((call) => call.url === RESEARCH_URL).length, callsBeforeNodeReject)
    assert.match(h.getState().crResearch.scan.error ?? '', /冻结温度节点/)

    h.controller.editCRDraft({ te_eV: '1.5', mode: 'fixed_ne' })
    const scannedNe = await h.controller.runCRScan('ne_m3', [1e17, 1e18])
    assert.ok(scannedNe)
    assert.equal(scannedNe!.length, 2)
    assert.deepEqual(h.getState().crResearch.scan.points.map((point) => point.ne_m3), [1e17, 1e18])
    const callsBeforeQuasiNe = h.calls.filter((call) => call.url === RESEARCH_URL).length
    h.controller.editCRDraft({ mode: 'quasineutral' })
    const quasiNeRejected = await h.controller.runCRScan('ne_m3', [1e17, 1e18])
    assert.equal(quasiNeRejected, null)
    assert.equal(h.calls.filter((call) => call.url === RESEARCH_URL).length, callsBeforeQuasiNe)
    assert.match(h.getState().crResearch.scan.error ?? '', /准中性/)
  })

  it('adopts a comparison result into the shared CR workspace state without recomputation', async () => {
    const h = makeHarness()
    await h.controller.loadCRCatalog()
    h.controller.editCRDraft({ te_eV: '2.0' })
    const result = await h.controller.runCRResearch()
    assert.ok(result)
    const draft = draftFromRequest(result!.input)
    assert.equal(draft.model_id, MC45)
    assert.equal(draft.te_eV, '2')
    h.controller.editCRDraft({ ne_m3: '5e17' })
    assert.equal(h.getState().crResearch.status, 'stale')
    const callsBefore = h.calls.length
    h.controller.loadCRResult(result!)
    assert.equal(h.getState().crResearch.status, 'valid')
    assert.equal(h.getState().crResearch.result?.observation_identity, result!.observation_identity)
    assert.equal(h.getState().crResearch.draft.ne_m3, '1e18')
    assert.equal(h.calls.length, callsBefore)
  })
})
