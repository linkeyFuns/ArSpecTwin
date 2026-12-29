import type { ApiRequest, ApiResponse, ApiSchemas } from '../api/generated/api.generated.ts'
import type { CRResearchState } from './crResearch.ts'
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
} from './scientific-model.ts'
import type {
  HistoricalArchiveCatalog,
  HistoricalArchiveDetail,
  ReplayVerificationResult,
  SweepReplayResult,
  WorkbenchRunIndex,
} from './run.ts'

export type VirtualInstrumentConfig = ApiSchemas['VirtualInstrumentConfig']
export type SavedInstrumentConfigSummary = ApiSchemas['SavedInstrumentConfigSummary']
export type OpticsRequest = ApiRequest<'POST /api/scene-lab/virtual/derive-optics-for-source'>
export type DerivedGratingOptics = ApiSchemas['SourceDerivedGratingOptics']
export type VirtualObserveResponse = ApiSchemas['VirtualObserveResponse']
export type WorkbenchSweepResponse = ApiSchemas['WorkbenchSweepResponse']
export type SweepRequest = ApiRequest<'POST /api/scene-lab/virtual/sweep'>
export type SweepAxes = ApiResponse<'POST /api/scene-lab/virtual/spec/sweep-axes'>
export type SourceRequest = ApiRequest<'POST /api/scene-lab/virtual/spec/synthesize'>
export type ObservationRequest = ApiRequest<'POST /api/scene-lab/virtual/spec/observe'>
export type ArchivedConfiguration = ApiResponse<'GET /api/scene-lab/virtual/runs/{run_id}/configuration'>
export type StudyRequest = ApiRequest<'POST /api/diagnostics/synthetic-study'>
export type LineFitRequest = ApiRequest<'POST /api/diagnostics/fit-line'>
export type MolecularStudyRequest = ApiRequest<'POST /api/diagnostics/molecular-study'>
export type DisplayedSpectrum = SourceSynthesisResult | VirtualObserveResponse
export type StudyScope = 'analysis' | 'design'
export type RunStatus = 'idle' | 'pending' | 'valid' | 'stale' | 'failed'

export interface DiagnosticRun<Request, Result> {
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
export type CoupledCRReadiness = ApiSchemas['CoupledCRReadiness']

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
  crLineId: {
    result: LineIdentificationResponse | null
    source_key: string | null
    mode: 'source' | 'instrument' | null
    pending: boolean
    error: string | null
  }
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

