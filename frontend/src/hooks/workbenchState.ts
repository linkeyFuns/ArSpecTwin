import type { ApiRequest, ApiResponse, ApiSchemas } from '../api/generated/api.generated.ts'
import type { RequestOptions } from '../api/client.ts'
import { diagnosticsApi } from '../api/services/diagnostics.ts'
import { experimentApi } from '../api/services/experiment.ts'
import { historyApi } from '../api/services/history.ts'
import { simulationApi } from '../api/services/simulation.ts'
import type {
  DomainIntersectionResult,
  ModelCapability,
  NumericalSynthesisOptions,
  OperatorConsumptionProfile,
  PhysicalQuantityEntry,
  PresetTemplateDescriptor,
  PresetTemplateId,
  ScientificModelSpec,
  SourceSynthesisResult,
} from '../types/scientific-model.ts'
import type {
  HistoricalArchiveCatalog,
  HistoricalArchiveDetail,
  ReplayVerificationResult,
  SweepReplayResult,
  WorkbenchRunIndex,
} from '../types/run.ts'

export type VirtualInstrumentConfig = ApiSchemas['VirtualInstrumentConfig']
export type SavedInstrumentConfigSummary = ApiSchemas['SavedInstrumentConfigSummary']
export type DerivedGratingOptics = ApiSchemas['DerivedGratingOptics']
export type VirtualObserveResponse = ApiSchemas['VirtualObserveResponse']
export type WorkbenchSweepResponse = ApiSchemas['WorkbenchSweepResponse']
export type DiagnosticsStatusResponse = ApiSchemas['DiagnosticsStatusResponse']
export type LineIdentificationResponse = ApiSchemas['LineIdentificationResponse']
export type LineFitResponse = ApiSchemas['LineFitResponse']
export type SyntheticDiagnosticStudyResponse = ApiSchemas['SyntheticDiagnosticStudyResponse']
export type N2TrotRecoveryResult = ApiSchemas['N2TrotRecoveryResult']
export type ExperimentInterfaceStatus = ApiResponse<'GET /api/experiment/status'>

/** Layer 1: Scientific model definition, capabilities, compatibility, and cached physical source. */
export interface ScientificModelState {
  templateId: PresetTemplateId
  presetTemplates: PresetTemplateDescriptor[]
  capabilities: ModelCapability[]
  operatorConsumption: OperatorConsumptionProfile[]
  physicalQuantities: PhysicalQuantityEntry[]
  spec: ScientificModelSpec | null
  numericalOptions: NumericalSynthesisOptions
  saveArtifacts: boolean
  specRevision: number
  compatibility: DomainIntersectionResult | null
  sourceResult: SourceSynthesisResult | null
  cachedSpecJson: string | null
  pending: boolean
  error: string | null
}

/** Layer 2: Decoupled parametric virtual instrument configuration & optics. */
export interface InstrumentConfigurationState {
  enabled: boolean
  activeConfig: VirtualInstrumentConfig | null
  builtinPresets: VirtualInstrumentConfig[]
  savedConfigs: SavedInstrumentConfigSummary[]
  derivedOptics: DerivedGratingOptics | null
  sampleNoise: boolean
  randomSeed: number
  saveArtifacts: boolean
  instrumentRevision: number
  syncNotice: string | null
  pending: boolean
  error: string | null
}

/** Layer 3: Virtual observation & two-axis parameter sweep outputs. */
export interface ObservationState {
  result: VirtualObserveResponse | null
  resultSpecRevision: number | null
  resultInstrumentRevision: number | null
  sweepResult: WorkbenchSweepResponse | null
  pending: boolean
  error: string | null
}

/** Layer 4: Unified diagnostics & parameter inversion outputs. */
export interface AnalysisState {
  status: DiagnosticsStatusResponse | null
  lineIdResult: LineIdentificationResponse | null
  lineFitResult: LineFitResponse | null
  syntheticStudyResult: SyntheticDiagnosticStudyResponse | null
  molecularStudyResult: N2TrotRecoveryResult | null
  pending: boolean
  error: string | null
}

/** Layer 5: Unified run archive, deterministic replay, and read-only historical archives. */
export interface RunState {
  runIndex: WorkbenchRunIndex | null
  historicalCatalog: HistoricalArchiveCatalog | null
  selectedArchive: HistoricalArchiveDetail | null
  replayResult: ReplayVerificationResult | SweepReplayResult | null
  experimentStatus: ExperimentInterfaceStatus | null
  pending: boolean
  error: string | null
}

export interface WorkbenchState {
  scientificModel: ScientificModelState
  instrument: InstrumentConfigurationState
  observation: ObservationState
  analysis: AnalysisState
  runs: RunState
}

export function createInitialWorkbenchState(): WorkbenchState {
  return {
    scientificModel: {
      templateId: 'ar_i',
      presetTemplates: [],
      capabilities: [],
      operatorConsumption: [],
      physicalQuantities: [],
      spec: null,
      numericalOptions: {
        source_sampling_fwhm_nm: null,
        source_grid_points: null,
        transient_rtol: 1e-7,
        transient_atol_rel: 1e-15,
      },
      saveArtifacts: false,
      specRevision: 0,
      compatibility: null,
      sourceResult: null,
      cachedSpecJson: null,
      pending: false,
      error: null,
    },
    instrument: {
      enabled: true,
      activeConfig: null,
      builtinPresets: [],
      savedConfigs: [],
      derivedOptics: null,
      sampleNoise: false,
      randomSeed: 20261214,
      saveArtifacts: false,
      instrumentRevision: 0,
      syncNotice: null,
      pending: false,
      error: null,
    },
    observation: {
      result: null,
      resultSpecRevision: null,
      resultInstrumentRevision: null,
      sweepResult: null,
      pending: false,
      error: null,
    },
    analysis: {
      status: null,
      lineIdResult: null,
      lineFitResult: null,
      syntheticStudyResult: null,
      molecularStudyResult: null,
      pending: false,
      error: null,
    },
    runs: {
      runIndex: null,
      historicalCatalog: null,
      selectedArchive: null,
      replayResult: null,
      experimentStatus: null,
      pending: false,
      error: null,
    },
  }
}

export type WorkbenchAction =
  | { type: 'BOOTSTRAP_SIMULATION'; templates: PresetTemplateDescriptor[]; capabilities: ModelCapability[]; operatorConsumption: OperatorConsumptionProfile[]; quantities: PhysicalQuantityEntry[]; builtinPresets: VirtualInstrumentConfig[]; savedConfigs: SavedInstrumentConfigSummary[] }
  | { type: 'SET_SPEC_PENDING'; pending: boolean; error?: string | null }
  | { type: 'SET_PRESET_SPEC'; templateId: PresetTemplateId; spec: ScientificModelSpec }
  | { type: 'UPDATE_SCIENTIFIC_SPEC'; spec: ScientificModelSpec }
  | { type: 'UPDATE_NUMERICAL_OPTIONS'; options: NumericalSynthesisOptions }
  | { type: 'SET_SOURCE_SAVE_ARTIFACTS'; save: boolean }
  | { type: 'SET_COMPATIBILITY'; result: DomainIntersectionResult | null }
  | { type: 'SET_SOURCE_RESULT'; result: SourceSynthesisResult; specJson: string }
  | { type: 'SET_INSTRUMENT_PENDING'; pending: boolean; error?: string | null }
  | { type: 'SET_INSTRUMENT_ENABLED'; enabled: boolean }
  | { type: 'UPDATE_INSTRUMENT_CONFIG'; config: VirtualInstrumentConfig; syncNotice?: string | null }
  | { type: 'SET_SAVED_CONFIGS'; savedConfigs: SavedInstrumentConfigSummary[] }
  | { type: 'SET_DERIVED_OPTICS'; optics: DerivedGratingOptics | null }
  | { type: 'SET_OBSERVE_OPTIONS'; sampleNoise?: boolean; randomSeed?: number; saveArtifacts?: boolean }
  | { type: 'SET_OBSERVATION_PENDING'; pending: boolean; error?: string | null }
  | { type: 'SET_OBSERVATION_RESULT'; result: VirtualObserveResponse; specRevision: number; instrumentRevision: number }
  | { type: 'SET_SWEEP_RESULT'; result: WorkbenchSweepResponse }
  | { type: 'SET_ANALYSIS_PENDING'; pending: boolean; error?: string | null }
  | { type: 'SET_DIAGNOSTICS_STATUS'; status: DiagnosticsStatusResponse }
  | { type: 'SET_LINE_ID_RESULT'; result: LineIdentificationResponse }
  | { type: 'SET_LINE_FIT_RESULT'; result: LineFitResponse }
  | { type: 'SET_SYNTHETIC_STUDY_RESULT'; result: SyntheticDiagnosticStudyResponse }
  | { type: 'SET_MOLECULAR_STUDY_RESULT'; result: N2TrotRecoveryResult }
  | { type: 'SET_RUNS_PENDING'; pending: boolean; error?: string | null }
  | { type: 'SET_RUN_INDEX'; index: WorkbenchRunIndex }
  | { type: 'SET_HISTORICAL_CATALOG'; catalog: HistoricalArchiveCatalog }
  | { type: 'SET_SELECTED_ARCHIVE'; detail: HistoricalArchiveDetail | null }
  | { type: 'SET_REPLAY_RESULT'; result: ReplayVerificationResult | SweepReplayResult | null }
  | { type: 'SET_EXPERIMENT_STATUS'; status: ExperimentInterfaceStatus }

/** Pure 5-layer reducer enforcing source cache invalidation and instrument decoupling. */
export function workbenchReducer(state: WorkbenchState, action: WorkbenchAction): WorkbenchState {
  switch (action.type) {
    case 'BOOTSTRAP_SIMULATION':
      return {
        ...state,
        scientificModel: {
          ...state.scientificModel,
          presetTemplates: action.templates,
          capabilities: action.capabilities,
          operatorConsumption: action.operatorConsumption,
          physicalQuantities: action.quantities,
        },
        instrument: {
          ...state.instrument,
          builtinPresets: action.builtinPresets,
          savedConfigs: action.savedConfigs,
          activeConfig: state.instrument.activeConfig ?? action.builtinPresets[0] ?? null,
        },
      }
    case 'SET_SPEC_PENDING':
      return {
        ...state,
        scientificModel: {
          ...state.scientificModel,
          pending: action.pending,
          error: action.error === undefined ? state.scientificModel.error : action.error,
        },
      }
    case 'SET_PRESET_SPEC':
      return {
        ...state,
        scientificModel: {
          ...state.scientificModel,
          templateId: action.templateId,
          spec: action.spec,
          specRevision: state.scientificModel.specRevision + 1,
          compatibility: null,
          sourceResult: null,
          cachedSpecJson: null,
          pending: false,
          error: null,
        },
        observation: {
          ...state.observation,
          result: null,
          resultSpecRevision: null,
          resultInstrumentRevision: null,
          sweepResult: null,
          pending: false,
          error: null,
        },
      }
    case 'UPDATE_SCIENTIFIC_SPEC': {
      // Editing any physical model parameter immediately invalidates cached source & observation.
      // When wavelength_medium changes, automatically synchronize the active instrument medium (V0.9.2 C06).
      const nextMedium = action.spec.spectral_representation.wavelength_medium ?? 'vacuum'
      const curInstrument = state.instrument.activeConfig
      const mediumChanged =
        curInstrument !== null &&
        (curInstrument.wavelength_medium ?? 'vacuum') !== nextMedium
      const nextInstrumentState: InstrumentConfigurationState = mediumChanged
        ? {
            ...state.instrument,
            activeConfig: {
              ...curInstrument,
              wavelength_medium: nextMedium,
            },
            instrumentRevision: state.instrument.instrumentRevision + 1,
            syncNotice: `已自动同步虚拟仪器波长介质为 ${nextMedium === 'air' ? '空气 (air)' : '真空 (vacuum)'}，如波段超出源谱范围请点击“适配观测窗口”。`,
          }
        : state.instrument
      return {
        ...state,
        scientificModel: {
          ...state.scientificModel,
          spec: action.spec,
          specRevision: state.scientificModel.specRevision + 1,
          compatibility: null,
          sourceResult: null,
          cachedSpecJson: null,
          pending: false,
          error: null,
        },
        instrument: nextInstrumentState,
        observation: {
          ...state.observation,
          result: null,
          resultSpecRevision: null,
          resultInstrumentRevision: null,
          sweepResult: null,
          pending: false,
          error: null,
        },
      }
    }
    case 'UPDATE_NUMERICAL_OPTIONS':
      return {
        ...state,
        scientificModel: {
          ...state.scientificModel,
          numericalOptions: action.options,
          specRevision: state.scientificModel.specRevision + 1,
          compatibility: null,
          sourceResult: null,
          cachedSpecJson: null,
          pending: false,
          error: null,
        },
        observation: {
          ...state.observation,
          result: null,
          resultSpecRevision: null,
          resultInstrumentRevision: null,
          pending: false,
          error: null,
        },
      }
    case 'SET_SOURCE_SAVE_ARTIFACTS':
      return {
        ...state,
        scientificModel: { ...state.scientificModel, saveArtifacts: action.save },
      }
    case 'SET_COMPATIBILITY':
      return {
        ...state,
        scientificModel: { ...state.scientificModel, compatibility: action.result },
      }
    case 'SET_SOURCE_RESULT':
      return {
        ...state,
        scientificModel: {
          ...state.scientificModel,
          sourceResult: action.result,
          cachedSpecJson: action.specJson,
          pending: false,
          error: null,
        },
      }
    case 'SET_INSTRUMENT_PENDING':
      return {
        ...state,
        instrument: {
          ...state.instrument,
          pending: action.pending,
          error: action.error === undefined ? state.instrument.error : action.error,
        },
      }
    case 'SET_INSTRUMENT_ENABLED':
      // Instrument changes NEVER invalidate scientificModel.sourceResult,
      // but MUST invalidate stale observation results and compatibility verdicts (V0.9.2 C03).
      return {
        ...state,
        scientificModel: { ...state.scientificModel, compatibility: null },
        instrument: {
          ...state.instrument,
          enabled: action.enabled,
          instrumentRevision: state.instrument.instrumentRevision + 1,
          error: null,
        },
        observation: {
          ...state.observation,
          result: null,
          resultSpecRevision: null,
          resultInstrumentRevision: null,
          pending: false,
          error: null,
        },
      }
    case 'UPDATE_INSTRUMENT_CONFIG':
      // Instrument parameter edits NEVER clear or trigger physical source recomputation,
      // but MUST invalidate stale observation results and compatibility verdicts (V0.9.2 C03).
      return {
        ...state,
        scientificModel: { ...state.scientificModel, compatibility: null },
        instrument: {
          ...state.instrument,
          activeConfig: action.config,
          instrumentRevision: state.instrument.instrumentRevision + 1,
          syncNotice: action.syncNotice === undefined ? null : action.syncNotice,
          error: null,
        },
        observation: {
          ...state.observation,
          result: null,
          resultSpecRevision: null,
          resultInstrumentRevision: null,
          pending: false,
          error: null,
        },
      }
    case 'SET_SAVED_CONFIGS':
      return {
        ...state,
        instrument: { ...state.instrument, savedConfigs: action.savedConfigs },
      }
    case 'SET_DERIVED_OPTICS':
      return {
        ...state,
        instrument: { ...state.instrument, derivedOptics: action.optics, pending: false, error: null },
      }
    case 'SET_OBSERVE_OPTIONS': {
      const obsInputChanged =
        (action.sampleNoise !== undefined && action.sampleNoise !== state.instrument.sampleNoise) ||
        (action.randomSeed !== undefined && action.randomSeed !== state.instrument.randomSeed)
      return {
        ...state,
        instrument: {
          ...state.instrument,
          sampleNoise: action.sampleNoise ?? state.instrument.sampleNoise,
          randomSeed: action.randomSeed ?? state.instrument.randomSeed,
          saveArtifacts: action.saveArtifacts ?? state.instrument.saveArtifacts,
          instrumentRevision: obsInputChanged
            ? state.instrument.instrumentRevision + 1
            : state.instrument.instrumentRevision,
        },
        observation: obsInputChanged
          ? {
              ...state.observation,
              result: null,
              resultSpecRevision: null,
              resultInstrumentRevision: null,
              pending: false,
              error: null,
            }
          : state.observation,
      }
    }
    case 'SET_OBSERVATION_PENDING':
      return {
        ...state,
        observation: {
          ...state.observation,
          pending: action.pending,
          error: action.error === undefined ? state.observation.error : action.error,
        },
      }
    case 'SET_OBSERVATION_RESULT':
      return {
        ...state,
        observation: {
          ...state.observation,
          result: action.result,
          resultSpecRevision: action.specRevision,
          resultInstrumentRevision: action.instrumentRevision,
          pending: false,
          error: null,
        },
      }
    case 'SET_SWEEP_RESULT':
      return {
        ...state,
        observation: {
          ...state.observation,
          sweepResult: action.result,
          pending: false,
          error: null,
        },
      }
    case 'SET_ANALYSIS_PENDING':
      return {
        ...state,
        analysis: {
          ...state.analysis,
          pending: action.pending,
          error: action.error === undefined ? state.analysis.error : action.error,
        },
      }
    case 'SET_DIAGNOSTICS_STATUS':
      return {
        ...state,
        analysis: { ...state.analysis, status: action.status },
      }
    case 'SET_LINE_ID_RESULT':
      return {
        ...state,
        analysis: { ...state.analysis, lineIdResult: action.result, pending: false, error: null },
      }
    case 'SET_LINE_FIT_RESULT':
      return {
        ...state,
        analysis: { ...state.analysis, lineFitResult: action.result, pending: false, error: null },
      }
    case 'SET_SYNTHETIC_STUDY_RESULT':
      return {
        ...state,
        analysis: { ...state.analysis, syntheticStudyResult: action.result, pending: false, error: null },
      }
    case 'SET_MOLECULAR_STUDY_RESULT':
      return {
        ...state,
        analysis: { ...state.analysis, molecularStudyResult: action.result, pending: false, error: null },
      }
    case 'SET_RUNS_PENDING':
      return {
        ...state,
        runs: {
          ...state.runs,
          pending: action.pending,
          error: action.error === undefined ? state.runs.error : action.error,
        },
      }
    case 'SET_RUN_INDEX':
      return {
        ...state,
        runs: { ...state.runs, runIndex: action.index, pending: false, error: null },
      }
    case 'SET_HISTORICAL_CATALOG':
      return {
        ...state,
        runs: { ...state.runs, historicalCatalog: action.catalog, pending: false, error: null },
      }
    case 'SET_SELECTED_ARCHIVE':
      return {
        ...state,
        runs: { ...state.runs, selectedArchive: action.detail, pending: false, error: null },
      }
    case 'SET_REPLAY_RESULT':
      return {
        ...state,
        runs: { ...state.runs, replayResult: action.result, pending: false, error: null },
      }
    case 'SET_EXPERIMENT_STATUS':
      return {
        ...state,
        runs: { ...state.runs, experimentStatus: action.status },
      }
  }
}

function errorMessage(err: unknown): string {
  return err instanceof Error ? err.message : String(err)
}

export interface WorkbenchController {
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
  selectInstrumentPreset: (configId: string) => Promise<void>
  adaptInstrumentWindowToSource: () => Promise<VirtualInstrumentConfig | null>
  saveInstrumentConfig: (configId: string) => Promise<SavedInstrumentConfigSummary | null>
  loadSavedInstrumentConfig: (configId: string) => Promise<VirtualInstrumentConfig | null>
  setObserveOptions: (opts: { sampleNoise?: boolean; randomSeed?: number; saveArtifacts?: boolean }) => void
  observeWithInstrument: () => Promise<VirtualObserveResponse | null>
  runParameterSweep: (
    body: ApiRequest<'POST /api/scene-lab/virtual/sweep'>,
  ) => Promise<WorkbenchSweepResponse | null>
  identifyLines: (
    body: ApiRequest<'POST /api/diagnostics/identify-lines'>,
  ) => Promise<LineIdentificationResponse | null>
  fitSingleLine: (
    body: ApiRequest<'POST /api/diagnostics/fit-line'>,
  ) => Promise<LineFitResponse | null>
  runSyntheticStudy: (
    body: ApiRequest<'POST /api/diagnostics/synthetic-study'>,
  ) => Promise<SyntheticDiagnosticStudyResponse | null>
  runMolecularStudy: (
    body: ApiRequest<'POST /api/diagnostics/molecular-study'>,
  ) => Promise<N2TrotRecoveryResult | null>
  refreshRunsAndHistory: () => Promise<void>
  inspectArchive: (archiveId: string) => Promise<HistoricalArchiveDetail | null>
  replayRun: (runId: string, kind: 'spectrum' | 'sweep') => Promise<ReplayVerificationResult | SweepReplayResult | null>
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
  let observeReqSeq = 0
  let sweepReqSeq = 0
  let lineIdReqSeq = 0
  let lineFitReqSeq = 0
  let syntheticStudyReqSeq = 0
  let molecularStudyReqSeq = 0
  let runsRefreshReqSeq = 0
  let archiveInspectReqSeq = 0
  let replayReqSeq = 0

  const specCacheFingerprint = (
    spec: ScientificModelSpec,
    numericalOptions: NumericalSynthesisOptions,
  ) => JSON.stringify({ spec, numericalOptions })

  const loadPresetTemplate = async (templateId: PresetTemplateId) => {
    const reqId = ++presetReqSeq
    const capturedSpecRev = getState().scientificModel.specRevision
    dispatch({ type: 'SET_SPEC_PENDING', pending: true, error: null })
    try {
      const spec = await simulationApi.getPresetSpec(templateId, opts)
      if (reqId !== presetReqSeq || getState().scientificModel.specRevision !== capturedSpecRev) {
        return null
      }
      dispatch({ type: 'SET_PRESET_SPEC', templateId, spec })
      const state = getState()
      const desc = state.scientificModel.presetTemplates.find((d) => d.template_id === templateId)
      const cap = state.scientificModel.capabilities.find((c) => c.preset_id === spec.preset_id)
      const matchingPreset = state.instrument.builtinPresets.find(
        (p) => p.config_id === desc?.default_instrument_id,
      ) ?? state.instrument.builtinPresets.find(
        (p) => cap?.supported_instrument_kinds.includes(p.kind),
      )
      if (matchingPreset) {
        const win = desc?.default_instrument_window_nm
        const nextInstrument: VirtualInstrumentConfig = {
          ...matchingPreset,
          wavelength_medium: spec.spectral_representation.wavelength_medium ?? 'vacuum',
          band_min_nm: win ? win[0] : matchingPreset.band_min_nm,
          band_max_nm: win ? win[1] : matchingPreset.band_max_nm,
        }
        dispatch({
          type: 'UPDATE_INSTRUMENT_CONFIG',
          config: nextInstrument,
          syncNotice: null,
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
          dispatch({ type: 'SET_SPEC_PENDING', pending: false, error: errorMessage(err) })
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
      dispatch({ type: 'SET_SPEC_PENDING', pending: true, error: null })
      try {
        const res = await simulationApi.synthesizeSpec(
          {
            scientific_spec: spec,
            numerical_options: numericalOptions,
            persistence_options: { save_artifacts: state.scientificModel.saveArtifacts },
          },
          opts,
        )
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
          dispatch({ type: 'SET_SPEC_PENDING', pending: false, error: errorMessage(err) })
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
    async selectInstrumentPreset(configId) {
      const state = getState()
      const found = state.instrument.builtinPresets.find((p) => p.config_id === configId)
      const spec = state.scientificModel.spec
      if (!found || !spec) return
      const reqId = ++instrumentPresetReqSeq
      const capturedSpecRev = state.scientificModel.specRevision
      const capturedInstRev = state.instrument.instrumentRevision
      dispatch({ type: 'SET_INSTRUMENT_PENDING', pending: true, error: null })
      try {
        const adapted = await simulationApi.adaptInstrumentWindow(
          {
            source_min_nm: spec.spectral_representation.source_min_nm,
            source_max_nm: spec.spectral_representation.source_max_nm,
            instrument: {
              ...found,
              wavelength_medium: spec.spectral_representation.wavelength_medium ?? 'vacuum',
            },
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
      const reqId = ++instrumentPresetReqSeq
      const capturedSpecRev = state.scientificModel.specRevision
      const capturedInstRev = state.instrument.instrumentRevision
      dispatch({ type: 'SET_INSTRUMENT_PENDING', pending: true, error: null })
      try {
        const adapted = await simulationApi.adaptInstrumentWindow(
          {
            source_min_nm: spec.spectral_representation.source_min_nm,
            source_max_nm: spec.spectral_representation.source_max_nm,
            instrument: {
              ...active,
              wavelength_medium: spec.spectral_representation.wavelength_medium ?? 'vacuum',
            },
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
      if (!active || !trimmed) return null
      dispatch({ type: 'SET_INSTRUMENT_PENDING', pending: true, error: null })
      try {
        const saved = await simulationApi.saveInstrumentConfig(
          {
            config_id: trimmed,
            config: { ...active, config_id: trimmed },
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
        dispatch({
          type: 'UPDATE_INSTRUMENT_CONFIG',
          config: saved.config,
          syncNotice: `已保存仪器配置 ${saved.config_id}（${saved.relative_path}）。`,
        })
        dispatch({ type: 'SET_INSTRUMENT_PENDING', pending: false, error: null })
        return summary
      } catch (err) {
        dispatch({ type: 'SET_INSTRUMENT_PENDING', pending: false, error: errorMessage(err) })
        return null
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
        const loadedCfg = loaded.config
        const synced: VirtualInstrumentConfig = spec
          ? {
              ...loadedCfg,
              wavelength_medium: spec.spectral_representation.wavelength_medium ?? loadedCfg.wavelength_medium ?? 'vacuum',
            }
          : loadedCfg
        dispatch({
          type: 'UPDATE_INSTRUMENT_CONFIG',
          config: synced,
          syncNotice: `已加载已保存仪器配置 ${synced.config_id}。`,
        })
        dispatch({ type: 'SET_INSTRUMENT_ENABLED', enabled: synced.kind !== 'ideal_spectrum' })
        dispatch({ type: 'SET_INSTRUMENT_PENDING', pending: false, error: null })
        return synced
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
      dispatch({ type: 'SET_OBSERVATION_PENDING', pending: true, error: null })
      try {
        const currentFingerprint = specCacheFingerprint(spec, state.scientificModel.numericalOptions)
        const cacheHit =
          state.scientificModel.sourceResult !== null &&
          state.scientificModel.cachedSpecJson === currentFingerprint
        const res = await simulationApi.observeSpec(
          {
            physics_cache_id: cacheHit ? state.scientificModel.sourceResult?.physics_cache_id : null,
            scientific_spec: cacheHit ? null : spec,
            numerical_options: state.scientificModel.numericalOptions,
            require_cached: cacheHit,
            instrument_enabled: state.instrument.enabled && state.instrument.activeConfig !== null,
            instrument: state.instrument.enabled ? state.instrument.activeConfig : null,
            random_seed: state.instrument.sampleNoise ? state.instrument.randomSeed : null,
            parent_run_id: cacheHit ? (state.scientificModel.sourceResult?.run_id ?? null) : null,
            persistence_options: { save_artifacts: state.instrument.saveArtifacts },
          },
          opts,
        )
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
          dispatch({ type: 'SET_OBSERVATION_PENDING', pending: false, error: errorMessage(err) })
        }
        return null
      }
    },
    async runParameterSweep(body) {
      const state = getState()
      const reqId = ++sweepReqSeq
      const capturedSpecRev = state.scientificModel.specRevision
      dispatch({ type: 'SET_OBSERVATION_PENDING', pending: true, error: null })
      try {
        const res = await simulationApi.runSweep(body, opts)
        if (reqId !== sweepReqSeq || getState().scientificModel.specRevision !== capturedSpecRev) {
          return null
        }
        dispatch({ type: 'SET_SWEEP_RESULT', result: res })
        return res
      } catch (err) {
        if (reqId === sweepReqSeq && getState().scientificModel.specRevision === capturedSpecRev) {
          dispatch({ type: 'SET_OBSERVATION_PENDING', pending: false, error: errorMessage(err) })
        }
        return null
      }
    },
    async identifyLines(body) {
      const reqId = ++lineIdReqSeq
      dispatch({ type: 'SET_ANALYSIS_PENDING', pending: true, error: null })
      try {
        const res = await diagnosticsApi.identifyLines(body, opts)
        if (reqId !== lineIdReqSeq) return null
        dispatch({ type: 'SET_LINE_ID_RESULT', result: res })
        return res
      } catch (err) {
        if (reqId === lineIdReqSeq) {
          dispatch({ type: 'SET_ANALYSIS_PENDING', pending: false, error: errorMessage(err) })
        }
        return null
      }
    },
    async fitSingleLine(body) {
      const reqId = ++lineFitReqSeq
      dispatch({ type: 'SET_ANALYSIS_PENDING', pending: true, error: null })
      try {
        const res = await diagnosticsApi.fitLine(body, opts)
        if (reqId !== lineFitReqSeq) return null
        dispatch({ type: 'SET_LINE_FIT_RESULT', result: res })
        return res
      } catch (err) {
        if (reqId === lineFitReqSeq) {
          dispatch({ type: 'SET_ANALYSIS_PENDING', pending: false, error: errorMessage(err) })
        }
        return null
      }
    },
    async runSyntheticStudy(body) {
      const reqId = ++syntheticStudyReqSeq
      dispatch({ type: 'SET_ANALYSIS_PENDING', pending: true, error: null })
      try {
        const res = await diagnosticsApi.runSyntheticStudy(body, opts)
        if (reqId !== syntheticStudyReqSeq) return null
        dispatch({ type: 'SET_SYNTHETIC_STUDY_RESULT', result: res })
        return res
      } catch (err) {
        if (reqId === syntheticStudyReqSeq) {
          dispatch({ type: 'SET_ANALYSIS_PENDING', pending: false, error: errorMessage(err) })
        }
        return null
      }
    },
    async runMolecularStudy(body) {
      const reqId = ++molecularStudyReqSeq
      dispatch({ type: 'SET_ANALYSIS_PENDING', pending: true, error: null })
      try {
        const res = await diagnosticsApi.runMolecularStudy(body, opts)
        if (reqId !== molecularStudyReqSeq) return null
        dispatch({ type: 'SET_MOLECULAR_STUDY_RESULT', result: res })
        return res
      } catch (err) {
        if (reqId === molecularStudyReqSeq) {
          dispatch({ type: 'SET_ANALYSIS_PENDING', pending: false, error: errorMessage(err) })
        }
        return null
      }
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
        dispatch({ type: 'SET_ANALYSIS_PENDING', pending: false, error: errorMessage(err) })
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
  }
}
