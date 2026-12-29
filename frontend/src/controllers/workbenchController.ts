import type { RequestOptions } from '../api/client.ts'
import type { ApiRequest, ApiResponse } from '../api/generated/api.generated.ts'
import { diagnosticsApi } from '../api/services/diagnostics.ts'
import { experimentApi } from '../api/services/experiment.ts'
import { historyApi } from '../api/services/history.ts'
import { simulationApi } from '../api/services/simulation.ts'
import {
  activateInstrumentForSource,
  editInstrument,
  INSTRUMENT_MEDIUM_MISMATCH,
  instrumentMediumMismatch,
  synchronizeNominalInstrument,
  withPreviousEvidence,
} from '../utils/instrumentEvidence.ts'
import { createCRResearchController, type CRResearchController } from './crResearch.ts'
import type { WorkbenchAction } from '../state/workbenchReducer.ts'
import type {
  ArchivedConfiguration,
  DerivedGratingOptics,
  DiagnosticRun,
  DiagnosticsStatusResponse,
  DisplayedSpectrum,
  LineFitRequest,
  LineFitResponse,
  LineIdentificationResponse,
  MolecularStudyRequest,
  N2TrotRecoveryResult,
  ObservationRequest,
  OpticsRequest,
  RunStatus,
  SavedInstrumentConfigSummary,
  SourceRequest,
  StudyRequest,
  StudyScope,
  SweepDraft,
  SweepRequest,
  SyntheticDiagnosticStudyResponse,
  VirtualInstrumentConfig,
  VirtualObserveResponse,
  WorkbenchState,
  WorkbenchSweepResponse,
} from '../types/workbenchState.ts'
import type {
  DomainIntersectionResult,
  NumericalSynthesisOptions,
  PresetTemplateId,
  ScientificModelSpec,
  SourceSynthesisResult,
} from '../types/scientific-model.ts'
import type {
  HistoricalArchiveDetail,
  ReplayVerificationResult,
  SweepReplayResult,
} from '../types/run.ts'

function errorMessage(err: unknown): string {
  return err instanceof Error ? err.message : String(err)
}

export interface WorkbenchController extends CRResearchController {
  getState: () => WorkbenchState
  bootstrap: () => Promise<void>
  loadPresetTemplate: (templateId: PresetTemplateId) => Promise<ScientificModelSpec | null>
  updateScientificSpec: (spec: ScientificModelSpec) => void
  updateNumericalOptions: (options: NumericalSynthesisOptions) => void
  setSourceSaveArtifacts: (save: boolean) => void
  checkCompatibility: () => Promise<DomainIntersectionResult | null>
  synthesizeSource: () => Promise<SourceSynthesisResult | null>
  setInstrumentEnabled: (enabled: boolean) => void
  updateInstrumentConfig: (config: VirtualInstrumentConfig) => void
  editOpticsGeometry: (patch: Partial<OpticsRequest['geometry']>) => void
  deriveOptics: () => Promise<DerivedGratingOptics | null>
  selectInstrumentPreset: (configId: string) => Promise<void>
  adaptInstrumentWindowToSource: () => Promise<VirtualInstrumentConfig | null>
  saveInstrumentConfig: (configId: string) => Promise<SavedInstrumentConfigSummary | null>
  loadSavedInstrumentConfig: (configId: string) => Promise<VirtualInstrumentConfig | null>
  setObserveOptions: (opts: { sampleNoise?: boolean; randomSeed?: number; saveArtifacts?: boolean }) => void
  observeWithInstrument: () => Promise<VirtualObserveResponse | null>
  editSweepDraft: (patch: Partial<SweepDraft>) => void
  loadSweepAxes: () => Promise<void>
  runParameterSweep: (body: SweepRequest) => Promise<WorkbenchSweepResponse | null>
  identifyLines: (
    body: ApiRequest<'POST /api/diagnostics/identify-lines'>,
    spectrum?: DisplayedSpectrum,
  ) => Promise<LineIdentificationResponse | null>
  identifyStudyLines: (
    body: ApiRequest<'POST /api/diagnostics/identify-lines'>,
  ) => Promise<LineIdentificationResponse>
  identifyCRSpectrum: (mode: 'source' | 'instrument') => Promise<LineIdentificationResponse | null>
  editLineFit: (patch: Partial<LineFitRequest>) => void
  fitSingleLine: (body?: LineFitRequest) => Promise<LineFitResponse | null>
  runSyntheticStudy: (body: StudyRequest, scope?: StudyScope) => Promise<SyntheticDiagnosticStudyResponse | null>
  editMolecularStudy: (patch: Partial<MolecularStudyRequest>) => void
  runMolecularStudy: (body?: MolecularStudyRequest) => Promise<N2TrotRecoveryResult | null>
  refreshRunsAndHistory: () => Promise<void>
  inspectArchive: (archiveId: string) => Promise<HistoricalArchiveDetail | null>
  replayRun: (runId: string, kind: 'spectrum' | 'sweep') => Promise<ReplayVerificationResult | SweepReplayResult | null>
  restoreRunConfiguration: (runId: string) => Promise<ArchivedConfiguration | null>
  refreshDiagnosticsStatus: () => Promise<DiagnosticsStatusResponse | null>
  refreshExperimentStatus: () => Promise<ApiResponse<'GET /api/experiment/status'> | null>
}

/**
 * Pure, React-independent workbench workflow controller usable both inside React
 * ``WorkbenchProvider`` and directly inside Node 26 behavior tests.
 */
export function createWorkbenchController(
  getState: () => WorkbenchState,
  dispatch: (action: WorkbenchAction) => void,
  requestOptions: RequestOptions = {},
): WorkbenchController {
  const opts = requestOptions
  let presetReqSeq = 0
  let compatReqSeq = 0
  let synthReqSeq = 0
  let instrumentPresetReqSeq = 0
  let opticsReqSeq = 0
  let observeReqSeq = 0
  let sweepReqSeq = 0
  let sweepAxesReqSeq = 0
  let lineIdReqSeq = 0
  let crLineIdReqSeq = 0
  let syntheticStudyReqSeq = 0
  let runsRefreshReqSeq = 0
  let archiveInspectReqSeq = 0
  let replayReqSeq = 0
  let restoreReqSeq = 0
  const crController = createCRResearchController(() => getState().crResearch, dispatch, opts)
  const savingInstrumentIds = new Set<string>()

  const editDiagnostic = <Request, Result>(
    run: DiagnosticRun<Request, Result>, patch: Partial<Request>,
  ): DiagnosticRun<Request, Result> => ({
    ...run, draft: { ...run.draft, ...patch }, result: null,
    status: run.request ? 'stale' : 'idle', error: null,
  })

  const executeDiagnostic = async <Request, Result>(
    input: Request,
    getRun: () => DiagnosticRun<Request, Result>,
    setRun: (run: DiagnosticRun<Request, Result>) => void,
    execute: (request: Request) => Promise<Result>,
  ): Promise<Result | null> => {
    const request = structuredClone(input)
    const started: DiagnosticRun<Request, Result> = {
      draft: request, request, result: null, status: 'pending', error: null,
    }
    setRun(started)
    try {
      const result = await execute(request)
      if (getRun() !== started) return null
      setRun({ ...started, result, status: 'valid' })
      return result
    } catch (err) {
      if (getRun() === started) setRun({ ...started, status: 'failed', error: errorMessage(err) })
      return null
    }
  }

  const specCacheFingerprint = (
    spec: ScientificModelSpec,
    numericalOptions: NumericalSynthesisOptions,
  ) => JSON.stringify({ spec, numericalOptions })

  const loadPresetTemplate = async (templateId: PresetTemplateId) => {
    const reqId = ++presetReqSeq
    const capturedSpecRev = getState().scientificModel.specRevision
    const capturedInstrumentRev = getState().instrument.instrumentRevision
    dispatch({ type: 'SET_SPEC_PENDING', pending: true, error: null })
    try {
      const spec = await simulationApi.getPresetSpec(templateId, opts)
      if (reqId !== presetReqSeq || getState().scientificModel.specRevision !== capturedSpecRev) {
        return null
      }
      const selectDefaultInstrument = getState().instrument.instrumentRevision === capturedInstrumentRev
      dispatch({ type: 'SET_PRESET_SPEC', templateId, spec })
      const state = getState()
      const desc = state.scientificModel.presetTemplates.find((d) => d.template_id === templateId)
      const cap = state.scientificModel.capabilities.find((c) => c.preset_id === spec.preset_id)
      const matchingPreset = state.instrument.builtinPresets.find(
        (p) => p.config_id === desc?.default_instrument_id,
      ) ?? state.instrument.builtinPresets.find(
        (p) => cap?.supported_instrument_kinds.includes(p.kind),
      )
      if (matchingPreset && selectDefaultInstrument) {
        const win = desc?.default_instrument_window_nm
        const window = spec.spectral_representation
        const nominal = synchronizeNominalInstrument(matchingPreset, window)
        const mismatch = instrumentMediumMismatch(nominal, window)
        const nextInstrument = mismatch || !win ? nominal : editInstrument(nominal, {
          band_min_nm: win[0],
          band_max_nm: win[1],
        })
        dispatch({
          type: 'UPDATE_INSTRUMENT_CONFIG',
          config: nextInstrument,
          syncNotice: mismatch ? INSTRUMENT_MEDIUM_MISMATCH : null,
        })
      }
      return spec
    } catch (err) {
      if (reqId === presetReqSeq && getState().scientificModel.specRevision === capturedSpecRev) {
        dispatch({ type: 'SET_SPEC_PENDING', pending: false, error: errorMessage(err) })
      }
      return null
    }
  }

  return {
    getState,
    async bootstrap() {
      dispatch({ type: 'SET_SPEC_PENDING', pending: true, error: null })
      try {
        const [presets, caps] = await Promise.all([
          simulationApi.getPresets(opts),
          simulationApi.getCapabilities(opts),
        ])
        dispatch({
          type: 'BOOTSTRAP_SIMULATION',
          templates: presets.preset_templates ?? [],
          capabilities: caps.capabilities ?? [],
          coupledCRReadiness: caps.coupled_cr_readiness,
          operatorConsumption: caps.operator_parameter_consumption ?? [],
          quantities: caps.physical_quantities ?? [],
          builtinPresets: presets.builtin_presets ?? [],
          savedConfigs: presets.saved_configs ?? [],
        })
        await loadPresetTemplate('ar_i')
      } catch (err) {
        dispatch({ type: 'SET_SPEC_PENDING', pending: false, error: errorMessage(err) })
      }
    },
    loadPresetTemplate,
    updateScientificSpec(spec) {
      dispatch({ type: 'UPDATE_SCIENTIFIC_SPEC', spec })
    },
    updateNumericalOptions(options) {
      dispatch({ type: 'UPDATE_NUMERICAL_OPTIONS', options })
    },
    setSourceSaveArtifacts(save) {
      dispatch({ type: 'SET_SOURCE_SAVE_ARTIFACTS', save })
    },
    async checkCompatibility() {
      const state = getState()
      if (!state.scientificModel.spec) return null
      const reqId = ++compatReqSeq
      const capturedSpecRev = state.scientificModel.specRevision
      const capturedInstRev = state.instrument.instrumentRevision
      dispatch({ type: 'SET_COMPATIBILITY', result: null })
      try {
        const result = await simulationApi.checkCompatibility(
          {
            scientific_spec: state.scientificModel.spec,
            numerical_options: state.scientificModel.numericalOptions,
            instrument_enabled: state.instrument.enabled && state.instrument.activeConfig !== null,
            instrument: state.instrument.enabled ? state.instrument.activeConfig : null,
          },
          opts,
        )
        const latest = getState()
        if (
          reqId !== compatReqSeq ||
          latest.scientificModel.specRevision !== capturedSpecRev ||
          latest.instrument.instrumentRevision !== capturedInstRev
        ) {
          return null
        }
        dispatch({ type: 'SET_COMPATIBILITY', result })
        return result
      } catch (err) {
        const latest = getState()
        if (
          reqId === compatReqSeq &&
          latest.scientificModel.specRevision === capturedSpecRev &&
          latest.instrument.instrumentRevision === capturedInstRev
        ) {
          dispatch({ type: 'SET_COMPATIBILITY', result: null, error: errorMessage(err) })
        }
        return null
      }
    },
    async synthesizeSource() {
      const state = getState()
      const spec = state.scientificModel.spec
      if (!spec) return null
      const numericalOptions = state.scientificModel.numericalOptions
      const reqId = ++synthReqSeq
      const capturedSpecRev = state.scientificModel.specRevision
      const fingerprint = specCacheFingerprint(spec, numericalOptions)
      const request: SourceRequest = structuredClone({
        scientific_spec: spec,
        numerical_options: numericalOptions,
        persistence_options: { save_artifacts: state.scientificModel.saveArtifacts },
      })
      dispatch({ type: 'START_SOURCE', request })
      try {
        const res = await simulationApi.synthesizeSpec(request, opts)
        const latest = getState()
        if (reqId !== synthReqSeq || latest.scientificModel.specRevision !== capturedSpecRev) {
          return null
        }
        dispatch({
          type: 'SET_SOURCE_RESULT',
          result: res,
          specJson: fingerprint,
        })
        return res
      } catch (err) {
        const latest = getState()
        if (reqId === synthReqSeq && latest.scientificModel.specRevision === capturedSpecRev) {
          dispatch({ type: 'FAIL_SOURCE', error: errorMessage(err) })
        }
        return null
      }
    },
    setInstrumentEnabled(enabled) {
      dispatch({ type: 'SET_INSTRUMENT_ENABLED', enabled })
    },
    updateInstrumentConfig(config) {
      dispatch({ type: 'UPDATE_INSTRUMENT_CONFIG', config })
    },
    editOpticsGeometry(patch) {
      dispatch({ type: 'EDIT_OPTICS_GEOMETRY', patch })
    },
    async deriveOptics() {
      const state = getState()
      const spectrum = state.scientificModel.spec?.spectral_representation
      const config = state.instrument.activeConfig
      if (!spectrum || !config || config.kind === 'ideal_spectrum' || instrumentMediumMismatch(config, spectrum)) return null
      const geometry = state.instrument.opticsGeometry
      const request: OpticsRequest = {
        source_min_nm: spectrum.source_min_nm,
        source_max_nm: spectrum.source_max_nm,
        geometry,
      }
      const reqId = ++opticsReqSeq
      const isCurrent = () => {
        const latest = getState()
        const currentSpectrum = latest.scientificModel.spec?.spectral_representation
        return reqId === opticsReqSeq &&
          latest.instrument.opticsRun.status === 'pending' &&
          latest.instrument.opticsRun.request === request &&
          latest.instrument.activeConfig === config &&
          latest.instrument.opticsGeometry === geometry &&
          currentSpectrum?.source_min_nm === request.source_min_nm &&
          currentSpectrum.source_max_nm === request.source_max_nm &&
          currentSpectrum.wavelength_medium === spectrum.wavelength_medium
      }
      dispatch({ type: 'START_OPTICS', request })
      try {
        const result = await simulationApi.deriveOpticsForSource(request, opts)
        if (!isCurrent()) return null
        const adjusted = editInstrument(config, {
          optics_geometry: result.evaluated_geometry,
          ilsf_fwhm_nm: withPreviousEvidence(config.ilsf_fwhm_nm, result.slit_bandpass_nm),
        })
        dispatch({ type: 'UPDATE_INSTRUMENT_CONFIG', config: adjusted })
        dispatch({ type: 'SET_DERIVED_OPTICS', optics: result })
        return result
      } catch (err) {
        if (isCurrent()) dispatch({ type: 'FAIL_OPTICS', error: errorMessage(err) })
        return null
      }
    },
    async selectInstrumentPreset(configId) {
      const state = getState()
      const found = state.instrument.builtinPresets.find((p) => p.config_id === configId)
      const spec = state.scientificModel.spec
      if (!found || !spec) return
      const reqId = ++instrumentPresetReqSeq
      const window = spec.spectral_representation
      const nominal = synchronizeNominalInstrument(found, window)
      if (instrumentMediumMismatch(nominal, window)) {
        dispatch({ type: 'UPDATE_INSTRUMENT_CONFIG', config: nominal, syncNotice: INSTRUMENT_MEDIUM_MISMATCH })
        dispatch({ type: 'SET_INSTRUMENT_ENABLED', enabled: true })
        return
      }
      const capturedSpecRev = state.scientificModel.specRevision
      const capturedInstRev = state.instrument.instrumentRevision
      dispatch({ type: 'SET_INSTRUMENT_PENDING', pending: true, error: null })
      try {
        const adapted = await simulationApi.adaptInstrumentWindow(
          {
            source_min_nm: window.source_min_nm,
            source_max_nm: window.source_max_nm,
            source_wavelength_medium: window.wavelength_medium ?? 'vacuum',
            instrument: nominal,
          },
          opts,
        )
        const latest = getState()
        if (
          reqId !== instrumentPresetReqSeq ||
          latest.scientificModel.specRevision !== capturedSpecRev ||
          latest.instrument.instrumentRevision !== capturedInstRev
        ) {
          return
        }
        dispatch({ type: 'UPDATE_INSTRUMENT_CONFIG', config: adapted, syncNotice: null })
        dispatch({ type: 'SET_INSTRUMENT_ENABLED', enabled: adapted.kind !== 'ideal_spectrum' })
        dispatch({ type: 'SET_INSTRUMENT_PENDING', pending: false, error: null })
      } catch (err) {
        const latest = getState()
        if (
          reqId === instrumentPresetReqSeq &&
          latest.scientificModel.specRevision === capturedSpecRev &&
          latest.instrument.instrumentRevision === capturedInstRev
        ) {
          dispatch({ type: 'SET_INSTRUMENT_PENDING', pending: false, error: errorMessage(err) })
        }
      }
    },
    async adaptInstrumentWindowToSource() {
      const state = getState()
      const spec = state.scientificModel.spec
      const active = state.instrument.activeConfig
      if (!spec || !active) return null
      const window = spec.spectral_representation
      if (instrumentMediumMismatch(active, window)) return null
      const reqId = ++instrumentPresetReqSeq
      const capturedSpecRev = state.scientificModel.specRevision
      const capturedInstRev = state.instrument.instrumentRevision
      dispatch({ type: 'SET_INSTRUMENT_PENDING', pending: true, error: null })
      try {
        const adapted = await simulationApi.adaptInstrumentWindow(
          {
            source_min_nm: window.source_min_nm,
            source_max_nm: window.source_max_nm,
            source_wavelength_medium: window.wavelength_medium ?? 'vacuum',
            instrument: active,
          },
          opts,
        )
        const latest = getState()
        if (
          reqId !== instrumentPresetReqSeq ||
          latest.scientificModel.specRevision !== capturedSpecRev ||
          latest.instrument.instrumentRevision !== capturedInstRev
        ) {
          return null
        }
        dispatch({
          type: 'UPDATE_INSTRUMENT_CONFIG',
          config: adapted,
          syncNotice: `观测窗口已适配至 ${adapted.band_min_nm.toFixed(2)} – ${adapted.band_max_nm.toFixed(2)} nm（${adapted.wavelength_medium ?? 'vacuum'}），物理源谱缓存保持不变。`,
        })
        dispatch({ type: 'SET_INSTRUMENT_PENDING', pending: false, error: null })
        return adapted
      } catch (err) {
        const latest = getState()
        if (
          reqId === instrumentPresetReqSeq &&
          latest.scientificModel.specRevision === capturedSpecRev &&
          latest.instrument.instrumentRevision === capturedInstRev
        ) {
          dispatch({ type: 'SET_INSTRUMENT_PENDING', pending: false, error: errorMessage(err) })
        }
        return null
      }
    },
    async saveInstrumentConfig(configId) {
      const state = getState()
      const active = state.instrument.activeConfig
      const trimmed = configId.trim()
      if (!active || !trimmed || savingInstrumentIds.has(trimmed)) return null
      savingInstrumentIds.add(trimmed)
      const reqId = ++instrumentPresetReqSeq
      const isCurrent = () => {
        const latest = getState()
        return reqId === instrumentPresetReqSeq &&
          latest.scientificModel.specRevision === state.scientificModel.specRevision &&
          latest.instrument.instrumentRevision === state.instrument.instrumentRevision
      }
      dispatch({ type: 'SET_INSTRUMENT_PENDING', pending: true, error: null })
      try {
        const saved = await simulationApi.saveInstrumentConfig(
          {
            config_id: trimmed,
            config: structuredClone({ ...active, config_id: trimmed }),
          },
          opts,
        )
        const summary: SavedInstrumentConfigSummary = {
          config_id: saved.config_id,
          label: saved.config.label,
          mode: saved.config.mode,
          kind: saved.config.kind,
          config_sha256: saved.config_sha256,
          relative_path: saved.relative_path,
        }
        const existing = getState().instrument.savedConfigs.filter(
          (item) => item.config_id !== summary.config_id,
        )
        dispatch({ type: 'SET_SAVED_CONFIGS', savedConfigs: [summary, ...existing] })
        if (isCurrent()) {
          dispatch({
            type: 'UPDATE_INSTRUMENT_CONFIG',
            config: saved.config,
            syncNotice: `已保存仪器配置 ${saved.config_id}（${saved.relative_path}）。`,
          })
        }
        return summary
      } catch (err) {
        if (isCurrent()) {
          dispatch({ type: 'SET_INSTRUMENT_PENDING', pending: false, error: errorMessage(err) })
        }
        return null
      } finally {
        savingInstrumentIds.delete(trimmed)
      }
    },
    async loadSavedInstrumentConfig(configId) {
      const state = getState()
      const spec = state.scientificModel.spec
      const reqId = ++instrumentPresetReqSeq
      const capturedSpecRev = state.scientificModel.specRevision
      const capturedInstRev = state.instrument.instrumentRevision
      dispatch({ type: 'SET_INSTRUMENT_PENDING', pending: true, error: null })
      try {
        const loaded = await simulationApi.loadInstrumentConfig(configId, opts)
        const latest = getState()
        if (
          reqId !== instrumentPresetReqSeq ||
          latest.scientificModel.specRevision !== capturedSpecRev ||
          latest.instrument.instrumentRevision !== capturedInstRev
        ) {
          return null
        }
        const active = activateInstrumentForSource(loaded.config, spec?.spectral_representation)
        dispatch({
          type: 'UPDATE_INSTRUMENT_CONFIG',
          config: active.config,
          opticsGeometry: active.opticsGeometry,
          syncNotice: `已加载已保存仪器配置 ${loaded.config_id}。${active.notice}`,
        })
        dispatch({ type: 'SET_INSTRUMENT_ENABLED', enabled: active.config.kind !== 'ideal_spectrum' })
        dispatch({ type: 'SET_INSTRUMENT_PENDING', pending: false, error: null })
        return active.config
      } catch (err) {
        const latest = getState()
        if (
          reqId === instrumentPresetReqSeq &&
          latest.scientificModel.specRevision === capturedSpecRev &&
          latest.instrument.instrumentRevision === capturedInstRev
        ) {
          dispatch({ type: 'SET_INSTRUMENT_PENDING', pending: false, error: errorMessage(err) })
        }
        return null
      }
    },
    setObserveOptions(options) {
      dispatch({ type: 'SET_OBSERVE_OPTIONS', ...options })
    },
    async observeWithInstrument() {
      const state = getState()
      const spec = state.scientificModel.spec
      if (!spec) return null
      const reqId = ++observeReqSeq
      const capturedSpecRev = state.scientificModel.specRevision
      const capturedInstRev = state.instrument.instrumentRevision
      const currentFingerprint = specCacheFingerprint(spec, state.scientificModel.numericalOptions)
      const source = state.scientificModel.sourceResult
      const cacheHit = source !== null &&
        state.scientificModel.cachedSpecJson === currentFingerprint
      const request: ObservationRequest = structuredClone({
        physics_cache_id: cacheHit ? source.physics_cache_id : null,
        scientific_spec: cacheHit ? null : spec,
        numerical_options: state.scientificModel.numericalOptions,
        require_cached: cacheHit,
        instrument_enabled: state.instrument.enabled && state.instrument.activeConfig !== null,
        instrument: state.instrument.enabled ? state.instrument.activeConfig : null,
        random_seed: state.instrument.sampleNoise ? state.instrument.randomSeed : null,
        parent_run_id: cacheHit ? (source.run_id ?? null) : null,
        persistence_options: { save_artifacts: state.instrument.saveArtifacts },
      })
      dispatch({ type: 'START_OBSERVATION', request })
      try {
        const res = await simulationApi.observeSpec(request, opts)
        const latest = getState()
        if (
          reqId !== observeReqSeq ||
          latest.scientificModel.specRevision !== capturedSpecRev ||
          latest.instrument.instrumentRevision !== capturedInstRev
        ) {
          return null
        }
        dispatch({
          type: 'SET_OBSERVATION_RESULT',
          result: res,
          specRevision: capturedSpecRev,
          instrumentRevision: capturedInstRev,
        })
        return res
      } catch (err) {
        const latest = getState()
        if (
          reqId === observeReqSeq &&
          latest.scientificModel.specRevision === capturedSpecRev &&
          latest.instrument.instrumentRevision === capturedInstRev
        ) {
          dispatch({ type: 'FAIL_OBSERVATION', error: errorMessage(err) })
        }
        return null
      }
    },
    editSweepDraft(patch) {
      dispatch({ type: 'EDIT_SWEEP_DRAFT', patch })
    },
    async loadSweepAxes() {
      const { spec, specRevision } = getState().scientificModel
      if (!spec) return
      const previous = getState().observation.sweepAxes
      if (previous.specRevision === specRevision && previous.data !== null) return
      const reqId = ++sweepAxesReqSeq
      const isCurrent = () => reqId === sweepAxesReqSeq &&
        getState().scientificModel.specRevision === specRevision
      dispatch({ type: 'SET_SWEEP_AXES', axes: { specRevision, data: null, error: null } })
      try {
        const data = await simulationApi.getSweepAxes(spec, opts)
        if (isCurrent()) {
          dispatch({ type: 'SET_SWEEP_AXES', axes: { specRevision, data, error: null } })
        }
      } catch (err) {
        if (isCurrent()) {
          dispatch({
            type: 'SET_SWEEP_AXES', axes: { specRevision, data: null, error: errorMessage(err) },
          })
        }
      }
    },
    async runParameterSweep(body) {
      const state = getState()
      const reqId = ++sweepReqSeq
      const request = structuredClone(body)
      const isCurrent = () => {
        const latest = getState()
        return reqId === sweepReqSeq &&
          latest.observation.sweepRun.status === 'pending' &&
          latest.observation.sweepRun.request === request &&
          latest.scientificModel.specRevision === state.scientificModel.specRevision &&
          latest.instrument.activeConfig === state.instrument.activeConfig &&
          latest.instrument.enabled === state.instrument.enabled &&
          latest.observation.sweepDraftRevision === state.observation.sweepDraftRevision
      }
      dispatch({ type: 'START_SWEEP', request })
      try {
        const res = await simulationApi.runSweep(request, opts)
        if (!isCurrent()) return null
        dispatch({ type: 'SET_SWEEP_RESULT', result: res })
        return res
      } catch (err) {
        if (isCurrent()) dispatch({ type: 'FAIL_SWEEP', error: errorMessage(err) })
        return null
      }
    },
    async restoreRunConfiguration(runId) {
      const requested = getState()
      const reqId = ++restoreReqSeq
      const scientificSelection = presetReqSeq
      const instrumentSelection = instrumentPresetReqSeq
      const hasNewInput = () => {
        const latest = getState()
        return scientificSelection !== presetReqSeq || instrumentSelection !== instrumentPresetReqSeq ||
          latest.scientificModel.specRevision !== requested.scientificModel.specRevision ||
          latest.instrument.instrumentRevision !== requested.instrument.instrumentRevision
      }
      const setRestoration = (status: RunStatus, error: string | null = null) =>
        dispatch({ type: 'SET_RESTORATION', restoration: { runId, status, error } })
      setRestoration('pending')
      try {
        const saved = await simulationApi.getArchivedConfiguration(runId, opts)
        if (reqId !== restoreReqSeq) return null
        if (hasNewInput()) {
          setRestoration('stale')
          return null
        }
        const latest = getState()
        const templateId = latest.scientificModel.presetTemplates.find(
          (entry) => entry.preset_id === saved.scientific_spec.preset_id,
        )?.template_id ?? latest.scientificModel.templateId
        dispatch({ type: 'SET_PRESET_SPEC', templateId, spec: saved.scientific_spec })
        dispatch({ type: 'UPDATE_NUMERICAL_OPTIONS', options: saved.numerical_options })
        if (saved.run_mode === 'virtual_observation') {
          if (saved.instrument) {
            const active = activateInstrumentForSource(
              saved.instrument, saved.scientific_spec.spectral_representation,
            )
            dispatch({
              type: 'UPDATE_INSTRUMENT_CONFIG', config: active.config,
              opticsGeometry: active.opticsGeometry,
              syncNotice: `已恢复观测归档 ${runId} 的仪器配置与参数来源。${active.notice}`,
            })
          }
          dispatch({ type: 'SET_INSTRUMENT_ENABLED', enabled: saved.instrument_enabled === true })
          dispatch({
            type: 'SET_OBSERVE_OPTIONS', sampleNoise: saved.random_seed != null,
            randomSeed: saved.random_seed ?? undefined,
          })
        }
        setRestoration('valid')
        return saved
      } catch (err) {
        if (reqId === restoreReqSeq) {
          if (hasNewInput()) setRestoration('stale')
          else setRestoration('failed', errorMessage(err))
        }
        return null
      }
    },
    async identifyLines(body, spectrum) {
      const reqId = ++lineIdReqSeq
      const isCurrentSpectrum = () => spectrum === undefined ||
        getState().scientificModel.sourceResult === spectrum || getState().observation.result === spectrum
      dispatch({ type: 'SET_ANALYSIS_PENDING', pending: true, error: null })
      try {
        const res = await diagnosticsApi.identifyLines(body, opts)
        if (reqId !== lineIdReqSeq) return null
        if (!isCurrentSpectrum()) {
          dispatch({ type: 'SET_ANALYSIS_PENDING', pending: false, error: null })
          return null
        }
        dispatch({ type: 'SET_LINE_ID_RESULT', result: res, spectrum: spectrum ?? null })
        return res
      } catch (err) {
        if (reqId === lineIdReqSeq) {
          dispatch({
            type: 'SET_ANALYSIS_PENDING', pending: false,
            error: isCurrentSpectrum() ? errorMessage(err) : null,
          })
        }
        return null
      }
    },
    async identifyCRSpectrum(mode) {
      const crResult = getState().crResearch.result
      if (!crResult) return null
      const reqId = ++crLineIdReqSeq
      const sourceKey = `${crResult.observation_identity}:${mode}`
      const started = {
        result: null,
        source_key: sourceKey,
        mode,
        pending: true,
        error: null,
      }
      dispatch({ type: 'SET_CR_LINE_ID', run: started })
      const wavelength = mode === 'source' ? crResult.theory_wavelength_nm : crResult.instrument_pixel_nm
      const intensity = mode === 'source' ? crResult.theory_radiance_W_m2_sr_nm : crResult.instrument_expected_counts
      try {
        const response = await diagnosticsApi.identifyLines({
          wavelength_nm: wavelength,
          intensity,
          wavelength_medium: 'vacuum',
          relative_prominence_fraction: 0.05,
          match_tolerance_policy: 'fixed',
          match_tolerance_nm: mode === 'source' ? 0.08 : 0.15,
          instrument_fwhm_nm: crResult.input.instrument_fwhm_nm ?? null,
        }, opts)
        if (reqId !== crLineIdReqSeq) return null
        dispatch({ type: 'SET_CR_LINE_ID', run: { ...started, result: response, pending: false } })
        return response
      } catch (err) {
        if (reqId !== crLineIdReqSeq) return null
        dispatch({ type: 'SET_CR_LINE_ID', run: { ...started, pending: false, error: errorMessage(err) } })
        return null
      }
    },
    identifyStudyLines(body) {
      return diagnosticsApi.identifyLines(body, opts)
    },
    editLineFit(patch) {
      dispatch({ type: 'SET_LINE_FIT', run: editDiagnostic(getState().analysis.lineFit, patch) })
    },
    fitSingleLine(body = getState().analysis.lineFit.draft) {
      return executeDiagnostic(
        body, () => getState().analysis.lineFit, (run) => dispatch({ type: 'SET_LINE_FIT', run }),
        (request) => diagnosticsApi.fitLine(request, opts),
      )
    },
    async runSyntheticStudy(body, scope = 'analysis') {
      const reqId = ++syntheticStudyReqSeq
      const request = structuredClone(body)
      const study = { scope, request, pending: true, result: null, error: null }
      dispatch({ type: 'SET_SYNTHETIC_STUDY', study })
      try {
        const res = await diagnosticsApi.runSyntheticStudy(request, opts)
        if (reqId !== syntheticStudyReqSeq) return null
        dispatch({ type: 'SET_SYNTHETIC_STUDY', study: { ...study, result: res, pending: false } })
        return res
      } catch (err) {
        if (reqId === syntheticStudyReqSeq) {
          dispatch({
            type: 'SET_SYNTHETIC_STUDY',
            study: { ...study, pending: false, error: errorMessage(err) },
          })
        }
        return null
      }
    },
    editMolecularStudy(patch) {
      dispatch({ type: 'SET_MOLECULAR_STUDY', run: editDiagnostic(getState().analysis.molecularStudy, patch) })
    },
    runMolecularStudy(body = getState().analysis.molecularStudy.draft) {
      return executeDiagnostic(
        body, () => getState().analysis.molecularStudy,
        (run) => dispatch({ type: 'SET_MOLECULAR_STUDY', run }),
        (request) => diagnosticsApi.runMolecularStudy(request, opts),
      )
    },
    async refreshRunsAndHistory() {
      const reqId = ++runsRefreshReqSeq
      dispatch({ type: 'SET_RUNS_PENDING', pending: true, error: null })
      try {
        const [index, catalog] = await Promise.all([
          historyApi.getWorkbenchRunIndex(opts),
          historyApi.listHistoricalArchives(opts),
        ])
        if (reqId !== runsRefreshReqSeq) return
        dispatch({ type: 'SET_RUN_INDEX', index })
        dispatch({ type: 'SET_HISTORICAL_CATALOG', catalog })
      } catch (err) {
        if (reqId === runsRefreshReqSeq) {
          dispatch({ type: 'SET_RUNS_PENDING', pending: false, error: errorMessage(err) })
        }
      }
    },
    async inspectArchive(archiveId) {
      const reqId = ++archiveInspectReqSeq
      dispatch({ type: 'SET_RUNS_PENDING', pending: true, error: null })
      try {
        const detail = await historyApi.inspectHistoricalArchive(archiveId, opts)
        if (reqId !== archiveInspectReqSeq) return null
        dispatch({ type: 'SET_SELECTED_ARCHIVE', detail })
        return detail
      } catch (err) {
        if (reqId === archiveInspectReqSeq) {
          dispatch({ type: 'SET_RUNS_PENDING', pending: false, error: errorMessage(err) })
        }
        return null
      }
    },
    async replayRun(runId, kind) {
      const reqId = ++replayReqSeq
      dispatch({ type: 'SET_RUNS_PENDING', pending: true, error: null })
      try {
        const res = kind === 'sweep'
          ? await simulationApi.replaySweep(runId.trim(), opts)
          : await simulationApi.replayRun(runId.trim(), opts)
        if (reqId !== replayReqSeq) return null
        dispatch({ type: 'SET_REPLAY_RESULT', result: res })
        return res
      } catch (err) {
        if (reqId === replayReqSeq) {
          dispatch({ type: 'SET_RUNS_PENDING', pending: false, error: errorMessage(err) })
        }
        return null
      }
    },
    async refreshDiagnosticsStatus() {
      try {
        const status = await diagnosticsApi.getStatus(opts)
        dispatch({ type: 'SET_DIAGNOSTICS_STATUS', status })
        return status
      } catch (err) {
        dispatch({ type: 'SET_DIAGNOSTICS_STATUS', status: null, error: errorMessage(err) })
        return null
      }
    },
    async refreshExperimentStatus() {
      try {
        const status = await experimentApi.getExperimentStatus(opts)
        dispatch({ type: 'SET_EXPERIMENT_STATUS', status })
        return status
      } catch (err) {
        dispatch({ type: 'SET_RUNS_PENDING', pending: false, error: errorMessage(err) })
        return null
      }
    },
    ...crController,
  }
}
