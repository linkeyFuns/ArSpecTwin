import { NumericalSynthesisOptionsDefaults } from '../api/generated/api.generated.ts'
import {
  INSTRUMENT_MEDIUM_MISMATCH,
  instrumentMediumMismatch,
  invalidateDerivedBandpass,
  synchronizeNominalInstrument,
  WORKBENCH_OPTICS_SOURCE,
} from '../utils/instrumentEvidence.ts'
import { createInitialCRResearchState, crResearchReducer, type CRAction } from './crResearchState.ts'
import type {
  AnalysisState,
  CoupledCRReadiness,
  DerivedGratingOptics,
  DiagnosticsStatusResponse,
  DisplayedSpectrum,
  ExperimentInterfaceStatus,
  InstrumentConfigurationState,
  LineIdentificationResponse,
  ObservationRequest,
  ObservationState,
  OpticsRequest,
  RunState,
  SavedInstrumentConfigSummary,
  SourceRequest,
  SweepDraft,
  SweepRequest,
  VirtualInstrumentConfig,
  VirtualObserveResponse,
  WorkbenchState,
  WorkbenchSweepResponse,
} from '../types/workbenchState.ts'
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
      crLineId: { result: null, source_key: null, mode: null, pending: false, error: null },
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
  | { type: 'SET_CR_LINE_ID'; run: AnalysisState['crLineId'] }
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
  | CRAction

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
  if (action.type.startsWith('CR_')) {
    return { ...state, crResearch: crResearchReducer(state.crResearch, action as CRAction) }
  }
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
    case 'SET_CR_LINE_ID':
      return {
        ...state,
        analysis: { ...state.analysis, crLineId: action.run },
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
  }
  return state
}

