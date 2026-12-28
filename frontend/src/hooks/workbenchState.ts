import type { ApiRequest, ApiResponse, ApiSchemas } from '../api/generated/api.generated.ts'
import { NumericalSynthesisOptionsDefaults } from '../api/generated/api.generated.ts'
import type { RequestOptions } from '../api/client.ts'
import { diagnosticsApi } from '../api/services/diagnostics.ts'
import { experimentApi } from '../api/services/experiment.ts'
import { historyApi } from '../api/services/history.ts'
import { simulationApi } from '../api/services/simulation.ts'
import { coupledCrApi } from '../api/services/coupledCr.ts'
import {
  activateInstrumentForSource,
  editInstrument,
  INSTRUMENT_MEDIUM_MISMATCH,
  instrumentMediumMismatch,
  invalidateDerivedBandpass,
  synchronizeNominalInstrument,
  withPreviousEvidence,
  WORKBENCH_OPTICS_SOURCE,
} from '../utils/instrumentEvidence.ts'
import type {
  CRDraft,
  CRModelCatalog,
  CRResearchRequest,
  CRResearchResult,
  CRResearchState,
  CRRunStatus,
  CRScanPoint,
  CRSavedRun,
} from '../types/crResearch.ts'
import {
  adjustDraftForModel,
  CR_DEFAULT_DRAFT,
  draftFromRequest,
  loadPersistedCRRuns,
  modelById,
  numberToInput,
  persistCRRuns,
  preferredCRModelId,
  savedRunSummary,
  validateCRDraft,
} from '../utils/crResearch.ts'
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
type OpticsRequest = ApiRequest<'POST /api/scene-lab/virtual/derive-optics-for-source'>
export type DerivedGratingOptics = ApiSchemas['SourceDerivedGratingOptics']
export type VirtualObserveResponse = ApiSchemas['VirtualObserveResponse']
export type WorkbenchSweepResponse = ApiSchemas['WorkbenchSweepResponse']
type SweepRequest = ApiRequest<'POST /api/scene-lab/virtual/sweep'>
type SweepAxes = ApiResponse<'POST /api/scene-lab/virtual/spec/sweep-axes'>
type SourceRequest = ApiRequest<'POST /api/scene-lab/virtual/spec/synthesize'>
type ObservationRequest = ApiRequest<'POST /api/scene-lab/virtual/spec/observe'>
type ArchivedConfiguration = ApiResponse<'GET /api/scene-lab/virtual/runs/{run_id}/configuration'>
type StudyRequest = ApiRequest<'POST /api/diagnostics/synthetic-study'>
type LineFitRequest = ApiRequest<'POST /api/diagnostics/fit-line'>
type MolecularStudyRequest = ApiRequest<'POST /api/diagnostics/molecular-study'>
type DisplayedSpectrum = SourceSynthesisResult | VirtualObserveResponse
export type StudyScope = 'analysis' | 'design'
type RunStatus = 'idle' | 'pending' | 'valid' | 'stale' | 'failed'

interface DiagnosticRun<Request, Result> {
  draft: Request
  request: Request | null
  result: Result | null
  status: RunStatus
  error: string | null
}

export interface SweepDraft {
  parameter: SweepRequest['parameter']
  valuesText: string
  saveArtifacts: boolean
  extraPresetIds: string[]
}
export type DiagnosticsStatusResponse = ApiSchemas['DiagnosticsStatusResponse']
export type LineIdentificationResponse = ApiSchemas['LineIdentificationResponse']
export type LineFitResponse = ApiSchemas['LineFitResponse']
export type SyntheticDiagnosticStudyResponse = ApiSchemas['SyntheticDiagnosticStudyResponse']
export type N2TrotRecoveryResult = ApiSchemas['N2TrotRecoveryResult']
export type ExperimentInterfaceStatus = ApiResponse<'GET /api/experiment/status'>
type CoupledCRReadiness = ApiSchemas['CoupledCRReadiness']

/** Layer 1: Scientific model definition, capabilities, compatibility, and cached physical source. */
export interface ScientificModelState {
  templateId: PresetTemplateId
  presetTemplates: PresetTemplateDescriptor[]
  capabilities: ModelCapability[]
  coupledCRReadiness: CoupledCRReadiness | null
  operatorConsumption: OperatorConsumptionProfile[]
  physicalQuantities: PhysicalQuantityEntry[]
  spec: ScientificModelSpec | null
  numericalOptions: NumericalSynthesisOptions
  saveArtifacts: boolean
  specRevision: number
  compatibility: DomainIntersectionResult | null
  compatibilityError: string | null
  sourceResult: SourceSynthesisResult | null
  sourceStatus: RunStatus
  sourceRequest: SourceRequest | null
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
  opticsGeometry: OpticsRequest['geometry']
  opticsRun: { status: RunStatus; request: OpticsRequest | null; error: string | null }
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
  status: RunStatus
  request: ObservationRequest | null
  resultSpecRevision: number | null
  resultInstrumentRevision: number | null
  sweepResult: WorkbenchSweepResponse | null
  sweepDraft: SweepDraft
  sweepDraftRevision: number
  sweepRun: { status: RunStatus; request: SweepRequest | null; error: string | null }
  sweepAxes: { specRevision: number; data: SweepAxes | null; error: string | null }
  pending: boolean
  error: string | null
}

/** Layer 4: Unified diagnostics & parameter inversion outputs. */
export interface AnalysisState {
  status: DiagnosticsStatusResponse | null
  statusError: string | null
  lineIdResult: LineIdentificationResponse | null
  lineIdSpectrum: DisplayedSpectrum | null
  lineFit: DiagnosticRun<LineFitRequest, LineFitResponse>
  study: {
    scope: StudyScope
    request: StudyRequest
    result: SyntheticDiagnosticStudyResponse | null
    pending: boolean
    error: string | null
  } | null
  molecularStudy: DiagnosticRun<MolecularStudyRequest, N2TrotRecoveryResult>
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
  restoration: { runId: string; status: RunStatus; error: string | null } | null
}

export interface WorkbenchState {
  scientificModel: ScientificModelState
  instrument: InstrumentConfigurationState
  observation: ObservationState
  analysis: AnalysisState
  runs: RunState
  crResearch: CRResearchState
}

function createInitialCRResearchState(): CRResearchState {
  return {
    catalog: null,
    catalog_status: 'idle',
    catalog_error: null,
    selected_model_id: '',
    draft: { ...CR_DEFAULT_DRAFT },
    result: null,
    status: 'idle',
    error: null,
    request: null,
    saved_runs: loadPersistedCRRuns(),
    reproduction: { run_id: null, status: 'idle', error: null },
    comparison: {
      status: 'idle', error: null, request: null, model_ids: [], results: [], pending_model_id: null,
    },
    scan: {
      status: 'idle', error: null, axis: null, values: [], points: [], pending_value: null,
    },
  }
}

export function createInitialWorkbenchState(): WorkbenchState {
  return {
    scientificModel: {
      templateId: 'ar_i',
      presetTemplates: [],
      capabilities: [],
      coupledCRReadiness: null,
      operatorConsumption: [],
      physicalQuantities: [],
      spec: null,
      numericalOptions: { ...NumericalSynthesisOptionsDefaults },
      saveArtifacts: false,
      specRevision: 0,
      compatibility: null,
      compatibilityError: null,
      sourceResult: null,
      sourceStatus: 'idle',
      sourceRequest: null,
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
      opticsGeometry: {
        groove_density_lines_per_mm: 1200,
        diffraction_order: 1,
        focal_length_m: 0.5,
        f_number: 6.5,
        entrance_slit_um: 50,
        source_ref: WORKBENCH_OPTICS_SOURCE,
      },
      opticsRun: { status: 'idle', request: null, error: null },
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
      status: 'idle',
      request: null,
      resultSpecRevision: null,
      resultInstrumentRevision: null,
      sweepResult: null,
      sweepDraft: {
        parameter: 'excitation_temperature_eV',
        valuesText: '',
        saveArtifacts: false,
        extraPresetIds: [],
      },
      sweepDraftRevision: 0,
      sweepRun: { status: 'idle', request: null, error: null },
      sweepAxes: { specRevision: -1, data: null, error: null },
      pending: false,
      error: null,
    },
    analysis: {
      status: null,
      statusError: null,
      lineIdResult: null,
      lineIdSpectrum: null,
      lineFit: {
        draft: { line_center_nm: 751.465, line_sigma_pm: 25.0, noise_scale: 0.02 },
        request: null, result: null, status: 'idle', error: null,
      },
      study: null,
      molecularStudy: {
        draft: {
          rotational_temperature_K: 650, upper_v0_column_density_m2: 2.0e14,
          effective_resolution_fwhm_nm: 0.25, wavelength_medium: 'air',
          band_ids: ['n2-sps-0-0', 'n2-sps-0-1', 'n2-sps-0-2'],
          compare_triplet_reference: true, noise_relative_std: 0.015,
        },
        request: null, result: null, status: 'idle', error: null,
      },
      pending: false,
      error: null,
    },
    runs: {
      runIndex: null,
      historicalCatalog: null,
      selectedArchive: null,
      replayResult: null,
      experimentStatus: null,
      restoration: null,
      pending: false,
      error: null,
    },
    crResearch: createInitialCRResearchState(),
  }
}

export type WorkbenchAction =
  | { type: 'BOOTSTRAP_SIMULATION'; templates: PresetTemplateDescriptor[]; capabilities: ModelCapability[]; coupledCRReadiness?: CoupledCRReadiness; operatorConsumption: OperatorConsumptionProfile[]; quantities: PhysicalQuantityEntry[]; builtinPresets: VirtualInstrumentConfig[]; savedConfigs: SavedInstrumentConfigSummary[] }
  | { type: 'SET_SPEC_PENDING'; pending: boolean; error?: string | null }
  | { type: 'SET_PRESET_SPEC'; templateId: PresetTemplateId; spec: ScientificModelSpec }
  | { type: 'UPDATE_SCIENTIFIC_SPEC'; spec: ScientificModelSpec }
  | { type: 'UPDATE_NUMERICAL_OPTIONS'; options: NumericalSynthesisOptions }
  | { type: 'SET_SOURCE_SAVE_ARTIFACTS'; save: boolean }
  | { type: 'SET_COMPATIBILITY'; result: DomainIntersectionResult | null; error?: string }
  | { type: 'START_SOURCE'; request: SourceRequest }
  | { type: 'FAIL_SOURCE'; error: string }
  | { type: 'SET_SOURCE_RESULT'; result: SourceSynthesisResult; specJson: string }
  | { type: 'SET_INSTRUMENT_PENDING'; pending: boolean; error?: string | null }
  | { type: 'SET_INSTRUMENT_ENABLED'; enabled: boolean }
  | { type: 'UPDATE_INSTRUMENT_CONFIG'; config: VirtualInstrumentConfig; syncNotice?: string | null; opticsGeometry?: OpticsRequest['geometry'] }
  | { type: 'SET_SAVED_CONFIGS'; savedConfigs: SavedInstrumentConfigSummary[] }
  | { type: 'EDIT_OPTICS_GEOMETRY'; patch: Partial<OpticsRequest['geometry']> }
  | { type: 'START_OPTICS'; request: OpticsRequest }
  | { type: 'SET_DERIVED_OPTICS'; optics: DerivedGratingOptics }
  | { type: 'FAIL_OPTICS'; error: string }
  | { type: 'SET_OBSERVE_OPTIONS'; sampleNoise?: boolean; randomSeed?: number; saveArtifacts?: boolean }
  | { type: 'START_OBSERVATION'; request: ObservationRequest }
  | { type: 'FAIL_OBSERVATION'; error: string }
  | { type: 'SET_OBSERVATION_RESULT'; result: VirtualObserveResponse; specRevision: number; instrumentRevision: number }
  | { type: 'EDIT_SWEEP_DRAFT'; patch: Partial<SweepDraft> }
  | { type: 'SET_SWEEP_AXES'; axes: ObservationState['sweepAxes'] }
  | { type: 'START_SWEEP'; request: SweepRequest }
  | { type: 'SET_SWEEP_RESULT'; result: WorkbenchSweepResponse }
  | { type: 'FAIL_SWEEP'; error: string }
  | { type: 'SET_ANALYSIS_PENDING'; pending: boolean; error?: string | null }
  | { type: 'SET_DIAGNOSTICS_STATUS'; status: DiagnosticsStatusResponse | null; error?: string }
  | { type: 'SET_LINE_ID_RESULT'; result: LineIdentificationResponse | null; spectrum: DisplayedSpectrum | null }
  | { type: 'SET_LINE_FIT'; run: AnalysisState['lineFit'] }
  | { type: 'SET_SYNTHETIC_STUDY'; study: AnalysisState['study'] }
  | { type: 'SET_MOLECULAR_STUDY'; run: AnalysisState['molecularStudy'] }
  | { type: 'SET_RUNS_PENDING'; pending: boolean; error?: string | null }
  | { type: 'SET_RUN_INDEX'; index: WorkbenchRunIndex }
  | { type: 'SET_HISTORICAL_CATALOG'; catalog: HistoricalArchiveCatalog }
  | { type: 'SET_SELECTED_ARCHIVE'; detail: HistoricalArchiveDetail | null }
  | { type: 'SET_REPLAY_RESULT'; result: ReplayVerificationResult | SweepReplayResult | null }
  | { type: 'SET_RESTORATION'; restoration: RunState['restoration'] }
  | { type: 'SET_EXPERIMENT_STATUS'; status: ExperimentInterfaceStatus }
  | { type: 'CR_CATALOG_PENDING' }
  | { type: 'CR_CATALOG_LOADED'; catalog: CRModelCatalog }
  | { type: 'CR_CATALOG_FAILED'; error: string }
  | { type: 'CR_SELECT_MODEL'; model_id: string }
  | { type: 'CR_EDIT_DRAFT'; patch: Partial<CRDraft> }
  | { type: 'CR_RUN_STARTED'; request: CRResearchRequest }
  | { type: 'CR_RUN_SUCCEEDED'; result: CRResearchResult; request: CRResearchRequest }
  | { type: 'CR_RUN_FAILED'; error: string }
  | { type: 'CR_RUN_CANCELLED'; error: string }
  | { type: 'CR_SAVE_RUN'; run: CRSavedRun }
  | { type: 'CR_LOAD_RUN'; run: CRSavedRun }
  | { type: 'CR_LOAD_RESULT'; result: CRResearchResult }
  | { type: 'CR_DELETE_SAVED_RUN'; id: string }
  | { type: 'CR_REPRODUCE_STARTED'; run_id: string }
  | { type: 'CR_REPRODUCE_SUCCEEDED'; run_id: string; result: CRResearchResult; verified: boolean; reproduced_at: string }
  | { type: 'CR_REPRODUCE_FAILED'; run_id: string; error: string }
  | { type: 'CR_REPRODUCE_CANCELLED'; run_id: string; error: string }
  | { type: 'CR_COMPARISON_STARTED'; request: CRResearchRequest; model_ids: string[] }
  | { type: 'CR_COMPARISON_PROGRESS'; pending_model_id: string | null }
  | { type: 'CR_COMPARISON_RESULT'; result: CRResearchResult }
  | { type: 'CR_COMPARISON_SUCCEEDED' }
  | { type: 'CR_COMPARISON_FAILED'; error: string }
  | { type: 'CR_COMPARISON_CANCELLED'; error: string }
  | { type: 'CR_COMPARISON_CLEAR' }
  | { type: 'CR_SCAN_STARTED'; axis: 'te_eV' | 'ne_m3'; values: number[] }
  | { type: 'CR_SCAN_PROGRESS'; pending_value: number | null }
  | { type: 'CR_SCAN_POINT'; point: CRScanPoint }
  | { type: 'CR_SCAN_SUCCEEDED' }
  | { type: 'CR_SCAN_FAILED'; error: string }
  | { type: 'CR_SCAN_CANCELLED'; error: string }
  | { type: 'CR_SCAN_CLEAR' }

function invalidateSweep(observation: ObservationState): Pick<
  ObservationState, 'sweepResult' | 'sweepRun'
> {
  return {
    sweepResult: null,
    sweepRun: {
      ...observation.sweepRun,
      status: observation.sweepRun.request ? 'stale' : 'idle',
      error: null,
    },
  }
}

function invalidateOptics(instrument: InstrumentConfigurationState): Pick<
  InstrumentConfigurationState, 'derivedOptics' | 'opticsRun'
> {
  return {
    derivedOptics: null,
    opticsRun: {
      ...instrument.opticsRun,
      status: instrument.opticsRun.request ? 'stale' : 'idle',
      error: null,
    },
  }
}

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
          coupledCRReadiness: action.coupledCRReadiness ?? null,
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
    case 'SET_PRESET_SPEC': {
      const updated = workbenchReducer(state, { type: 'UPDATE_SCIENTIFIC_SPEC', spec: action.spec })
      return {
        ...updated,
        scientificModel: {
          ...updated.scientificModel,
          templateId: action.templateId,
          numericalOptions: { ...NumericalSynthesisOptionsDefaults },
        },
      }
    }
    case 'UPDATE_SCIENTIFIC_SPEC': {
      // Editing any physical model parameter immediately invalidates cached source & observation.
      const nextMedium = action.spec.spectral_representation.wavelength_medium ?? 'vacuum'
      const previousSpectrum = state.scientificModel.spec?.spectral_representation
      const { source_min_nm, source_max_nm, wavelength_medium } = action.spec.spectral_representation
      const samplingChanged = previousSpectrum?.source_sampling_fwhm_nm !==
        action.spec.spectral_representation.source_sampling_fwhm_nm
      const sourceWindowChanged = previousSpectrum?.source_min_nm !== source_min_nm ||
        previousSpectrum.source_max_nm !== source_max_nm ||
        previousSpectrum.wavelength_medium !== wavelength_medium
      const currentConfig = state.instrument.activeConfig
      const window = action.spec.spectral_representation
      const synced = currentConfig ? synchronizeNominalInstrument(currentConfig, window) : null
      const mediumMismatch = synced !== null && instrumentMediumMismatch(synced, window)
      const nextConfig = sourceWindowChanged && !mediumMismatch ? invalidateDerivedBandpass(synced) : synced
      const nextInstrumentState: InstrumentConfigurationState = {
        ...state.instrument,
        ...(sourceWindowChanged ? invalidateOptics(state.instrument) : {}),
        activeConfig: nextConfig,
        instrumentRevision: state.instrument.instrumentRevision + Number(nextConfig !== currentConfig),
        pending: false,
        syncNotice: mediumMismatch ? INSTRUMENT_MEDIUM_MISMATCH : synced !== currentConfig
          ? `已自动同步虚拟仪器波长介质为 ${nextMedium === 'air' ? '空气 (air)' : '真空 (vacuum)'}，如波段超出源谱范围请点击“适配观测窗口”。`
          : sourceWindowChanged ? null : state.instrument.syncNotice,
      }
      return {
        ...state,
        scientificModel: {
          ...state.scientificModel,
          spec: action.spec,
          numericalOptions: samplingChanged
            ? { ...state.scientificModel.numericalOptions, source_sampling_fwhm_nm: null }
            : state.scientificModel.numericalOptions,
          specRevision: state.scientificModel.specRevision + 1,
          compatibility: null,
          compatibilityError: null,
          sourceResult: null,
          sourceStatus: state.scientificModel.sourceRequest ? 'stale' : 'idle',
          cachedSpecJson: null,
          pending: false,
          error: null,
        },
        instrument: nextInstrumentState,
        observation: {
          ...state.observation,
          result: null,
          status: state.observation.request ? 'stale' : 'idle',
          resultSpecRevision: null,
          resultInstrumentRevision: null,
          ...invalidateSweep(state.observation),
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
          compatibilityError: null,
          sourceResult: null,
          sourceStatus: state.scientificModel.sourceRequest ? 'stale' : 'idle',
          cachedSpecJson: null,
          pending: false,
          error: null,
        },
        instrument: { ...state.instrument, pending: false },
        observation: {
          ...state.observation,
          ...invalidateSweep(state.observation),
          result: null,
          status: state.observation.request ? 'stale' : 'idle',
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
        scientificModel: {
          ...state.scientificModel, compatibility: action.result,
          compatibilityError: action.error ?? null,
        },
      }
    case 'START_SOURCE':
      return {
        ...state,
        scientificModel: {
          ...state.scientificModel, sourceStatus: 'pending', sourceRequest: action.request,
          sourceResult: null, cachedSpecJson: null, pending: true, error: null,
        },
      }
    case 'FAIL_SOURCE':
      return {
        ...state,
        scientificModel: {
          ...state.scientificModel, sourceStatus: 'failed', pending: false, error: action.error,
        },
      }
    case 'SET_SOURCE_RESULT':
      return {
        ...state,
        scientificModel: {
          ...state.scientificModel,
          sourceResult: action.result,
          sourceStatus: 'valid',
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
        scientificModel: { ...state.scientificModel, compatibility: null, compatibilityError: null },
        instrument: {
          ...state.instrument,
          enabled: action.enabled,
          instrumentRevision: state.instrument.instrumentRevision + 1,
          pending: false,
          error: null,
        },
        observation: {
          ...state.observation,
          ...invalidateSweep(state.observation),
          result: null,
          status: state.observation.request ? 'stale' : 'idle',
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
        scientificModel: { ...state.scientificModel, compatibility: null, compatibilityError: null },
        instrument: {
          ...state.instrument,
          ...invalidateOptics(state.instrument),
          activeConfig: action.config,
          opticsGeometry: action.opticsGeometry ?? state.instrument.opticsGeometry,
          instrumentRevision: state.instrument.instrumentRevision + 1,
          syncNotice: action.syncNotice === undefined ? null : action.syncNotice,
          pending: false,
          error: null,
        },
        observation: {
          ...state.observation,
          ...invalidateSweep(state.observation),
          result: null,
          status: state.observation.request ? 'stale' : 'idle',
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
    case 'EDIT_OPTICS_GEOMETRY': {
      const activeConfig = invalidateDerivedBandpass(state.instrument.activeConfig)
      const changed = activeConfig !== state.instrument.activeConfig
      return {
        ...state,
        scientificModel: changed
          ? { ...state.scientificModel, compatibility: null, compatibilityError: null }
          : state.scientificModel,
        instrument: {
          ...state.instrument,
          ...invalidateOptics(state.instrument),
          activeConfig,
          instrumentRevision: state.instrument.instrumentRevision + Number(changed),
          pending: changed ? false : state.instrument.pending,
          opticsGeometry: { ...state.instrument.opticsGeometry, ...action.patch },
        },
        observation: changed ? {
          ...state.observation,
          ...invalidateSweep(state.observation),
          result: null,
          status: state.observation.request ? 'stale' : 'idle',
          resultSpecRevision: null,
          resultInstrumentRevision: null,
          pending: false,
          error: null,
        } : state.observation,
      }
    }
    case 'START_OPTICS':
      return {
        ...state,
        instrument: {
          ...state.instrument,
          derivedOptics: null,
          opticsRun: { status: 'pending', request: action.request, error: null },
        },
      }
    case 'SET_DERIVED_OPTICS':
      return {
        ...state,
        instrument: {
          ...state.instrument,
          derivedOptics: action.optics,
          opticsRun: { ...state.instrument.opticsRun, status: 'valid', error: null },
        },
      }
    case 'FAIL_OPTICS':
      return {
        ...state,
        instrument: {
          ...state.instrument,
          opticsRun: { ...state.instrument.opticsRun, status: 'failed', error: action.error },
        },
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
          pending: obsInputChanged ? false : state.instrument.pending,
          instrumentRevision: obsInputChanged
            ? state.instrument.instrumentRevision + 1
            : state.instrument.instrumentRevision,
        },
        observation: obsInputChanged
          ? {
              ...state.observation,
              result: null,
              status: state.observation.request ? 'stale' : 'idle',
              resultSpecRevision: null,
              resultInstrumentRevision: null,
              pending: false,
              error: null,
            }
          : state.observation,
      }
    }
    case 'START_OBSERVATION':
      return {
        ...state,
        observation: {
          ...state.observation,
          result: null,
          status: 'pending',
          request: action.request,
          pending: true,
          error: null,
        },
      }
    case 'FAIL_OBSERVATION':
      return {
        ...state,
        observation: {
          ...state.observation, status: 'failed', pending: false, error: action.error,
        },
      }
    case 'SET_OBSERVATION_RESULT':
      return {
        ...state,
        observation: {
          ...state.observation,
          result: action.result,
          status: 'valid',
          resultSpecRevision: action.specRevision,
          resultInstrumentRevision: action.instrumentRevision,
          pending: false,
          error: null,
        },
      }
    case 'EDIT_SWEEP_DRAFT':
      return {
        ...state,
        observation: {
          ...state.observation,
          ...invalidateSweep(state.observation),
          sweepDraft: { ...state.observation.sweepDraft, ...action.patch },
          sweepDraftRevision: state.observation.sweepDraftRevision + 1,
        },
      }
    case 'START_SWEEP':
      return {
        ...state,
        observation: {
          ...state.observation,
          sweepResult: null,
          sweepRun: { status: 'pending', request: action.request, error: null },
        },
      }
    case 'SET_SWEEP_AXES':
      return {
        ...state,
        observation: { ...state.observation, sweepAxes: action.axes },
      }
    case 'SET_SWEEP_RESULT':
      return {
        ...state,
        observation: {
          ...state.observation,
          sweepResult: action.result,
          sweepRun: { ...state.observation.sweepRun, status: 'valid', error: null },
        },
      }
    case 'FAIL_SWEEP':
      return {
        ...state,
        observation: {
          ...state.observation,
          sweepRun: { ...state.observation.sweepRun, status: 'failed', error: action.error },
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
        analysis: { ...state.analysis, status: action.status, statusError: action.error ?? null },
      }
    case 'SET_LINE_ID_RESULT':
      return {
        ...state,
        analysis: {
          ...state.analysis, lineIdResult: action.result, lineIdSpectrum: action.spectrum,
          pending: false, error: null,
        },
      }
    case 'SET_LINE_FIT':
      return {
        ...state,
        analysis: { ...state.analysis, lineFit: action.run },
      }
    case 'SET_SYNTHETIC_STUDY':
      return {
        ...state,
        analysis: { ...state.analysis, study: action.study },
      }
    case 'SET_MOLECULAR_STUDY':
      return {
        ...state,
        analysis: { ...state.analysis, molecularStudy: action.run },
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
    case 'SET_RESTORATION':
      return {
        ...state,
        runs: { ...state.runs, restoration: action.restoration },
      }
    case 'SET_EXPERIMENT_STATUS':
      return {
        ...state,
        runs: { ...state.runs, experimentStatus: action.status },
      }
    case 'CR_CATALOG_PENDING':
      return {
        ...state,
        crResearch: { ...state.crResearch, catalog_status: 'loading', catalog_error: null },
      }
    case 'CR_CATALOG_LOADED': {
      const cr = state.crResearch
      const currentId = cr.selected_model_id
      const modelId = modelById(action.catalog, currentId) ? currentId : preferredCRModelId(action.catalog)
      const model = modelById(action.catalog, modelId)
      const draft = adjustDraftForModel({ ...cr.draft, model_id: modelId }, model)
      const changed = JSON.stringify(draft) !== JSON.stringify(cr.draft)
      return {
        ...state,
        crResearch: {
          ...cr,
          catalog: action.catalog,
          catalog_status: 'valid',
          catalog_error: null,
          selected_model_id: modelId,
          draft,
          status: cr.result && changed ? 'stale' : cr.status,
        },
      }
    }
    case 'CR_CATALOG_FAILED':
      return {
        ...state,
        crResearch: {
          ...state.crResearch, catalog_status: 'failed', catalog_error: action.error,
        },
      }
    case 'CR_SELECT_MODEL': {
      const cr = state.crResearch
      const model = modelById(cr.catalog, action.model_id)
      if (!model) return state
      const draft = adjustDraftForModel({ ...cr.draft, model_id: action.model_id }, model)
      const changed = JSON.stringify(draft) !== JSON.stringify(cr.draft) || cr.selected_model_id !== action.model_id
      return {
        ...state,
        crResearch: {
          ...cr,
          selected_model_id: action.model_id,
          draft,
          status: cr.result && changed ? 'stale' : cr.status,
          error: null,
        },
      }
    }
    case 'CR_EDIT_DRAFT': {
      const cr = state.crResearch
      const draft = { ...cr.draft, ...action.patch }
      const changed = JSON.stringify(draft) !== JSON.stringify(cr.draft)
      if (!changed) return state
      const status: CRRunStatus = cr.status === 'pending'
        ? 'pending'
        : cr.result ? 'stale' : (cr.status === 'failed' || cr.status === 'cancelled' ? 'idle' : cr.status)
      return {
        ...state,
        crResearch: {
          ...cr,
          draft,
          status,
          error: status === 'idle' ? null : cr.error,
        },
      }
    }
    case 'CR_RUN_STARTED':
      return {
        ...state,
        crResearch: {
          ...state.crResearch,
          result: null,
          status: 'pending',
          error: null,
          request: action.request,
        },
      }
    case 'CR_RUN_SUCCEEDED':
      return {
        ...state,
        crResearch: {
          ...state.crResearch,
          result: action.result,
          request: action.request,
          status: 'valid',
          error: null,
        },
      }
    case 'CR_RUN_FAILED':
      return {
        ...state,
        crResearch: { ...state.crResearch, status: 'failed', error: action.error },
      }
    case 'CR_RUN_CANCELLED':
      return {
        ...state,
        crResearch: { ...state.crResearch, status: 'cancelled', error: action.error },
      }
    case 'CR_SAVE_RUN': {
      const cr = state.crResearch
      const rest = cr.saved_runs.filter((run) => run.id !== action.run.id)
      return {
        ...state,
        crResearch: { ...cr, saved_runs: [action.run, ...rest] },
      }
    }
    case 'CR_LOAD_RUN':
      return {
        ...state,
        crResearch: {
          ...state.crResearch,
          selected_model_id: action.run.input.model_id,
          draft: draftFromRequest(action.run.input),
          result: action.run.result ?? null,
          request: action.run.input,
          status: action.run.result ? 'valid' : 'idle',
          error: null,
        },
      }
    case 'CR_LOAD_RESULT':
      return {
        ...state,
        crResearch: {
          ...state.crResearch,
          selected_model_id: action.result.input.model_id,
          draft: draftFromRequest(action.result.input),
          result: action.result,
          request: action.result.input,
          status: 'valid',
          error: null,
        },
      }
    case 'CR_DELETE_SAVED_RUN':
      return {
        ...state,
        crResearch: {
          ...state.crResearch,
          saved_runs: state.crResearch.saved_runs.filter((run) => run.id !== action.id),
        },
      }
    case 'CR_REPRODUCE_STARTED':
      return {
        ...state,
        crResearch: {
          ...state.crResearch,
          reproduction: { run_id: action.run_id, status: 'pending', error: null },
        },
      }
    case 'CR_REPRODUCE_SUCCEEDED':
      return {
        ...state,
        crResearch: {
          ...state.crResearch,
          reproduction: { run_id: action.run_id, status: 'valid', error: null },
          saved_runs: state.crResearch.saved_runs.map((run) => (run.id === action.run_id
            ? {
              ...run,
              result: action.result,
              reproducedAt: action.reproduced_at,
              reproductionVerified: action.verified,
            }
            : run)),
        },
      }
    case 'CR_REPRODUCE_FAILED':
      return {
        ...state,
        crResearch: {
          ...state.crResearch,
          reproduction: { run_id: action.run_id, status: 'failed', error: action.error },
        },
      }
    case 'CR_REPRODUCE_CANCELLED':
      return {
        ...state,
        crResearch: {
          ...state.crResearch,
          reproduction: { run_id: action.run_id, status: 'cancelled', error: action.error },
        },
      }
    case 'CR_COMPARISON_STARTED':
      return {
        ...state,
        crResearch: {
          ...state.crResearch,
          comparison: {
            status: 'pending',
            error: null,
            request: action.request,
            model_ids: action.model_ids,
            results: [],
            pending_model_id: action.model_ids[0] ?? null,
          },
        },
      }
    case 'CR_COMPARISON_PROGRESS':
      return {
        ...state,
        crResearch: {
          ...state.crResearch,
          comparison: { ...state.crResearch.comparison, pending_model_id: action.pending_model_id },
        },
      }
    case 'CR_COMPARISON_RESULT':
      return {
        ...state,
        crResearch: {
          ...state.crResearch,
          comparison: {
            ...state.crResearch.comparison,
            results: [...state.crResearch.comparison.results, action.result],
            pending_model_id: null,
          },
        },
      }
    case 'CR_COMPARISON_SUCCEEDED':
      return {
        ...state,
        crResearch: {
          ...state.crResearch,
          comparison: { ...state.crResearch.comparison, status: 'valid', error: null, pending_model_id: null },
        },
      }
    case 'CR_COMPARISON_FAILED':
      return {
        ...state,
        crResearch: {
          ...state.crResearch,
          comparison: { ...state.crResearch.comparison, status: 'failed', error: action.error, pending_model_id: null },
        },
      }
    case 'CR_COMPARISON_CANCELLED':
      return {
        ...state,
        crResearch: {
          ...state.crResearch,
          comparison: { ...state.crResearch.comparison, status: 'cancelled', error: action.error, pending_model_id: null },
        },
      }
    case 'CR_COMPARISON_CLEAR':
      return {
        ...state,
        crResearch: {
          ...state.crResearch,
          comparison: { status: 'idle', error: null, request: null, model_ids: [], results: [], pending_model_id: null },
        },
      }
    case 'CR_SCAN_STARTED':
      return {
        ...state,
        crResearch: {
          ...state.crResearch,
          scan: {
            status: 'pending',
            error: null,
            axis: action.axis,
            values: action.values,
            points: [],
            pending_value: action.values[0] ?? null,
          },
        },
      }
    case 'CR_SCAN_PROGRESS':
      return {
        ...state,
        crResearch: {
          ...state.crResearch,
          scan: { ...state.crResearch.scan, pending_value: action.pending_value },
        },
      }
    case 'CR_SCAN_POINT':
      return {
        ...state,
        crResearch: {
          ...state.crResearch,
          scan: {
            ...state.crResearch.scan,
            points: [...state.crResearch.scan.points, action.point],
            pending_value: null,
          },
        },
      }
    case 'CR_SCAN_SUCCEEDED':
      return {
        ...state,
        crResearch: {
          ...state.crResearch,
          scan: { ...state.crResearch.scan, status: 'valid', error: null, pending_value: null },
        },
      }
    case 'CR_SCAN_FAILED':
      return {
        ...state,
        crResearch: {
          ...state.crResearch,
          scan: { ...state.crResearch.scan, status: 'failed', error: action.error, pending_value: null },
        },
      }
    case 'CR_SCAN_CANCELLED':
      return {
        ...state,
        crResearch: {
          ...state.crResearch,
          scan: { ...state.crResearch.scan, status: 'cancelled', error: action.error, pending_value: null },
        },
      }
    case 'CR_SCAN_CLEAR':
      return {
        ...state,
        crResearch: {
          ...state.crResearch,
          scan: { status: 'idle', error: null, axis: null, values: [], points: [], pending_value: null },
        },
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
  loadCRCatalog: (force?: boolean) => Promise<CRModelCatalog | null>
  selectCRModel: (modelId: string) => void
  editCRDraft: (patch: Partial<CRDraft>) => void
  runCRResearch: (requestOverride?: CRResearchRequest) => Promise<CRResearchResult | null>
  cancelCRResearch: () => void
  saveCurrentCRRun: () => CRSavedRun | null
  loadSavedCRRun: (id: string) => CRSavedRun | null
  loadCRResult: (result: CRResearchResult) => void
  reproduceSavedCRRun: (id: string) => Promise<CRResearchResult | null>
  cancelCRReproduction: () => void
  deleteSavedCRRun: (id: string) => void
  runCRComparison: (modelIds?: string[]) => Promise<CRResearchResult[] | null>
  cancelCRComparison: () => void
  runCRScan: (axis: 'te_eV' | 'ne_m3', values: number[]) => Promise<CRScanPoint[] | null>
  cancelCRScan: () => void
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
  let syntheticStudyReqSeq = 0
  let runsRefreshReqSeq = 0
  let archiveInspectReqSeq = 0
  let replayReqSeq = 0
  let restoreReqSeq = 0
  let crCatalogReqSeq = 0
  let crResearchReqSeq = 0
  let crComparisonReqSeq = 0
  let crScanReqSeq = 0
  let crReproduceReqSeq = 0
  let crResearchAbort: AbortController | null = null
  let crComparisonAbort: AbortController | null = null
  let crScanAbort: AbortController | null = null
  let crReproduceAbort: AbortController | null = null
  let crCatalogPromise: Promise<CRModelCatalog | null> | null = null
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
    async loadCRCatalog(force = false) {
      const current = getState().crResearch
      if (!force && current.catalog && current.catalog_status === 'valid') return current.catalog
      if (crCatalogPromise) return crCatalogPromise
      const reqId = ++crCatalogReqSeq
      dispatch({ type: 'CR_CATALOG_PENDING' })
      const pending = coupledCrApi.listModels(opts)
        .then((catalog) => {
          if (reqId !== crCatalogReqSeq) return null
          dispatch({ type: 'CR_CATALOG_LOADED', catalog })
          return catalog
        })
        .catch((err) => {
          if (reqId === crCatalogReqSeq) dispatch({ type: 'CR_CATALOG_FAILED', error: errorMessage(err) })
          return null
        })
        .finally(() => {
          crCatalogPromise = null
        })
      crCatalogPromise = pending
      return pending
    },
    selectCRModel(modelId) {
      dispatch({ type: 'CR_SELECT_MODEL', model_id: modelId })
    },
    editCRDraft(patch) {
      dispatch({ type: 'CR_EDIT_DRAFT', patch })
    },
    async runCRResearch(requestOverride) {
      const cr = getState().crResearch
      let request: CRResearchRequest | null = requestOverride ?? null
      if (!request) {
        const validation = validateCRDraft(cr.draft, modelById(cr.catalog, cr.selected_model_id))
        if (!validation.valid || !validation.request) {
          dispatch({
            type: 'CR_RUN_FAILED',
            error: validation.issues.map((issue) => issue.message).join(' ') || '当前参数不满足模型约束。',
          })
          return null
        }
        request = validation.request
      }
      const reqId = ++crResearchReqSeq
      crResearchAbort?.abort()
      const abort = new AbortController()
      crResearchAbort = abort
      const captured = structuredClone(request)
      dispatch({ type: 'CR_RUN_STARTED', request: captured })
      try {
        const result = await coupledCrApi.research(captured, { ...opts, signal: abort.signal })
        if (reqId !== crResearchReqSeq || abort.signal.aborted) return null
        dispatch({ type: 'CR_RUN_SUCCEEDED', result, request: captured })
        return result
      } catch (err) {
        if (reqId !== crResearchReqSeq || abort.signal.aborted) return null
        dispatch({ type: 'CR_RUN_FAILED', error: errorMessage(err) })
        return null
      } finally {
        if (crResearchAbort === abort) crResearchAbort = null
      }
    },
    cancelCRResearch() {
      crResearchReqSeq += 1
      crResearchAbort?.abort()
      crResearchAbort = null
      if (getState().crResearch.status === 'pending') {
        dispatch({ type: 'CR_RUN_CANCELLED', error: '已取消本次理论光谱计算。' })
      }
    },
    saveCurrentCRRun() {
      const cr = getState().crResearch
      if (!cr.result) return null
      const summary = savedRunSummary(cr.result)
      const existing = cr.saved_runs.find((run) => run.id === summary.id)
      const run: CRSavedRun = {
        ...existing,
        ...summary,
        savedAt: existing?.savedAt ?? summary.savedAt,
        result: cr.result,
      }
      dispatch({ type: 'CR_SAVE_RUN', run })
      persistCRRuns(getState().crResearch.saved_runs)
      return run
    },
    loadSavedCRRun(id) {
      const run = getState().crResearch.saved_runs.find((item) => item.id === id)
      if (!run) return null
      dispatch({ type: 'CR_LOAD_RUN', run })
      return run
    },
    loadCRResult(result) {
      dispatch({ type: 'CR_LOAD_RESULT', result })
    },
    async reproduceSavedCRRun(id) {
      const run = getState().crResearch.saved_runs.find((item) => item.id === id)
      if (!run) return null
      const reqId = ++crReproduceReqSeq
      crReproduceAbort?.abort()
      const abort = new AbortController()
      crReproduceAbort = abort
      const request = structuredClone(run.input)
      dispatch({ type: 'CR_REPRODUCE_STARTED', run_id: id })
      try {
        const result = await coupledCrApi.research(request, { ...opts, signal: abort.signal })
        if (reqId !== crReproduceReqSeq || abort.signal.aborted) return null
        const verified = result.observation_identity === run.observation_identity
          && result.condition_identity === run.condition_identity
          && result.dataset_sha256 === run.dataset_sha256
          && result.model_id === run.model_id
        const reproducedAt = new Date().toISOString()
        dispatch({
          type: 'CR_REPRODUCE_SUCCEEDED', run_id: id, result, verified, reproduced_at: reproducedAt,
        })
        persistCRRuns(getState().crResearch.saved_runs)
        if (!verified) {
          dispatch({
            type: 'CR_REPRODUCE_FAILED',
            run_id: id,
            error: '复算完成但结果身份与保存记录不一致，请检查模型资产哈希或缓存版本。',
          })
          return null
        }
        return result
      } catch (err) {
        if (reqId !== crReproduceReqSeq || abort.signal.aborted) return null
        dispatch({ type: 'CR_REPRODUCE_FAILED', run_id: id, error: errorMessage(err) })
        return null
      } finally {
        if (crReproduceAbort === abort) crReproduceAbort = null
      }
    },
    cancelCRReproduction() {
      crReproduceReqSeq += 1
      crReproduceAbort?.abort()
      crReproduceAbort = null
      const reproduction = getState().crResearch.reproduction
      if (reproduction.status === 'pending' && reproduction.run_id) {
        dispatch({
          type: 'CR_REPRODUCE_CANCELLED',
          run_id: reproduction.run_id,
          error: '已取消本次复算。',
        })
      }
    },
    deleteSavedCRRun(id) {
      dispatch({ type: 'CR_DELETE_SAVED_RUN', id })
      persistCRRuns(getState().crResearch.saved_runs)
    },
    async runCRComparison(modelIds) {
      const cr = getState().crResearch
      const catalog = cr.catalog
      if (!catalog) {
        dispatch({ type: 'CR_COMPARISON_FAILED', error: '模型注册表尚未加载。' })
        return null
      }
      const ids = modelIds && modelIds.length > 0 ? modelIds : cr.comparison.model_ids
      const uniqueIds = Array.from(new Set(ids))
      if (uniqueIds.length < 2) {
        dispatch({ type: 'CR_COMPARISON_FAILED', error: '请至少选择两个已登记模型进行同工况对照。' })
        return null
      }
      const prepared: Array<{ modelId: string; request: CRResearchRequest }> = []
      const issues: string[] = []
      for (const modelId of uniqueIds) {
        const model = modelById(catalog, modelId)
        if (!model) {
          issues.push(`${modelId}：模型未登记`)
          continue
        }
        const validation = validateCRDraft({ ...cr.draft, model_id: modelId }, model)
        if (!validation.valid || !validation.request) {
          issues.push(`${modelId}：${validation.issues.map((issue) => issue.message).join(' ')}`)
          continue
        }
        prepared.push({ modelId, request: validation.request })
      }
      if (issues.length > 0) {
        dispatch({
          type: 'CR_COMPARISON_FAILED',
          error: `所选模型与当前工况不兼容（未启动任何计算）：${issues.join('；')}`,
        })
        return null
      }
      const reqId = ++crComparisonReqSeq
      crComparisonAbort?.abort()
      const abort = new AbortController()
      crComparisonAbort = abort
      dispatch({ type: 'CR_COMPARISON_STARTED', request: prepared[0].request, model_ids: uniqueIds })
      const results: CRResearchResult[] = []
      try {
        for (const item of prepared) {
          if (reqId !== crComparisonReqSeq || abort.signal.aborted) return null
          dispatch({ type: 'CR_COMPARISON_PROGRESS', pending_model_id: item.modelId })
          const result = await coupledCrApi.research(item.request, { ...opts, signal: abort.signal })
          if (reqId !== crComparisonReqSeq || abort.signal.aborted) return null
          results.push(result)
          dispatch({ type: 'CR_COMPARISON_RESULT', result })
        }
        if (reqId !== crComparisonReqSeq || abort.signal.aborted) return null
        dispatch({ type: 'CR_COMPARISON_SUCCEEDED' })
        return results
      } catch (err) {
        if (reqId !== crComparisonReqSeq || abort.signal.aborted) return null
        const prefix = results.length > 0 ? `已完成 ${results.length} 个模型，` : ''
        dispatch({ type: 'CR_COMPARISON_FAILED', error: prefix + errorMessage(err) })
        return null
      } finally {
        if (crComparisonAbort === abort) crComparisonAbort = null
      }
    },
    cancelCRComparison() {
      crComparisonReqSeq += 1
      crComparisonAbort?.abort()
      crComparisonAbort = null
      if (getState().crResearch.comparison.status === 'pending') {
        dispatch({ type: 'CR_COMPARISON_CANCELLED', error: '已取消模型对照，已完成的模型结果已保留。' })
      }
    },
    async runCRScan(axis, values) {
      const cr = getState().crResearch
      const model = modelById(cr.catalog, cr.selected_model_id)
      if (!model) {
        dispatch({ type: 'CR_SCAN_FAILED', error: '请先选择科研模型。' })
        return null
      }
      const uniqueValues = Array.from(new Set(values))
      if (uniqueValues.length < 2 || uniqueValues.some((value) => !Number.isFinite(value))) {
        dispatch({ type: 'CR_SCAN_FAILED', error: '扫描至少需要 2 个有限数值。' })
        return null
      }
      const prepared: Array<{ value: number; te: number; ne: number; request: CRResearchRequest }> = []
      const issues: string[] = []
      for (const value of uniqueValues) {
        const variant = { ...cr.draft, [axis]: numberToInput(value) }
        const validation = validateCRDraft(variant, model)
        if (!validation.valid || !validation.request) {
          issues.push(`${axis === 'te_eV' ? 'Te' : 'ne'}=${value}：${validation.issues.map((issue) => issue.message).join(' ')}`)
          continue
        }
        const req = validation.request
        const ne = req.ne_m3
        if (ne === null) {
          issues.push(`${axis === 'te_eV' ? 'Te' : 'ne'}=${value}：准中性模式无法在请求前确定 ne_m3，不能作为扫描点。`)
          continue
        }
        prepared.push({ value, te: req.te_eV, ne, request: req })
      }
      if (issues.length > 0) {
        dispatch({
          type: 'CR_SCAN_FAILED',
          error: `扫描值与模型约束不兼容（未启动任何扫描）：${issues.join('；')}`,
        })
        return null
      }
      const reqId = ++crScanReqSeq
      crScanAbort?.abort()
      const abort = new AbortController()
      crScanAbort = abort
      dispatch({ type: 'CR_SCAN_STARTED', axis, values: uniqueValues })
      const points: CRScanPoint[] = []
      try {
        for (const item of prepared) {
          if (reqId !== crScanReqSeq || abort.signal.aborted) return null
          dispatch({ type: 'CR_SCAN_PROGRESS', pending_value: item.value })
          const result = await coupledCrApi.research(item.request, { ...opts, signal: abort.signal })
          if (reqId !== crScanReqSeq || abort.signal.aborted) return null
          const point: CRScanPoint = { value: item.value, te_eV: item.te, ne_m3: item.ne, result }
          points.push(point)
          dispatch({ type: 'CR_SCAN_POINT', point })
        }
        if (reqId !== crScanReqSeq || abort.signal.aborted) return null
        dispatch({ type: 'CR_SCAN_SUCCEEDED' })
        return points
      } catch (err) {
        if (reqId !== crScanReqSeq || abort.signal.aborted) return null
        const prefix = points.length > 0 ? `已完成 ${points.length} / ${prepared.length} 个扫描点，` : ''
        dispatch({ type: 'CR_SCAN_FAILED', error: prefix + errorMessage(err) })
        return null
      } finally {
        if (crScanAbort === abort) crScanAbort = null
      }
    },
    cancelCRScan() {
      crScanReqSeq += 1
      crScanAbort?.abort()
      crScanAbort = null
      if (getState().crResearch.scan.status === 'pending') {
        dispatch({ type: 'CR_SCAN_CANCELLED', error: '已取消参数扫描，已完成的扫描点已保留。' })
      }
    },
  }
}
