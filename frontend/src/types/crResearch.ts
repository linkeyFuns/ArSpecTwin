import type { ApiRequest, ApiResponse } from '../api/generated/api.generated.ts'

export type CRModelCatalog = ApiResponse<'GET /api/scene-lab/virtual/coupled-cr/models'>
export type CRModelInfo = CRModelCatalog['models'][number]
export type CRResearchRequest = ApiRequest<'POST /api/scene-lab/virtual/coupled-cr/research'>
export type CRResearchResult = ApiResponse<'POST /api/scene-lab/virtual/coupled-cr/research'>
export type CRResearchMode = 'fixed_ne' | 'quasineutral' | 'specified_state'
export interface CRNormalizedRequest extends CRResearchRequest {
  model_id: string
  mode: CRResearchMode
  te_eV: number
  ne_m3: number | null
  total_ar_m3: number
  los_m: number
  min_nm: number
  max_nm: number
  gaussian_sigma_nm: number
  instrument_fwhm_nm: number
  exposure_s: number
  conversion_counts_m2_sr_per_joule: number
  pixel_count: number
  include_lines: boolean
}
export type CRRunStatus = 'idle' | 'pending' | 'valid' | 'stale' | 'failed' | 'cancelled'
export type CRModelGroupId = 'primary' | 'research' | 'internal' | 'sensitivity' | 'historical'
export type CRScanAxis = 'te_eV' | 'ne_m3'
export type CRDensityMeaning = 'total_ar' | 'fixed_ar2_density'

export interface CRDraft {
  forward_mode: 'source' | 'observe' | 'legacy'
  model_id: string
  mode: CRResearchMode
  te_eV: string
  ne_m3: string
  total_ar_m3: string
  species_ar1_m3: string
  species_ar2_m3: string
  species_ar3_m3: string
  density_input_mode: 'density' | 'pressure'
  gas_temperature_K: string
  pressure_Pa: string
  pressure_eos: 'heavy_ideal_gas' | 'two_temperature_ideal_gas'
  temperature_policy: 'frozen_default' | 'continuous_upsilon_logte_v1' | 'continuous_upsilon_te_v1'
  line_policy: 'thin_gaussian_v1' | 'physical_voigt_v1'
  include_natural: boolean
  include_van_der_waals: boolean
  include_stark: boolean
  continuum_diagnostic: boolean
  line_depth_diagnostic: boolean
  min_nm: string
  max_nm: string
  los_m: string
  pixel_count: string
  instrument_fwhm_nm: string
  gaussian_sigma_nm: string
  exposure_s: string
  conversion_counts_m2_sr_per_joule: string
  include_lines: boolean
  open_boundary_enabled: boolean
  ion_loss_mode: 'none' | 'explicit_frequency' | 'bohm_unmagnetized_ref_v1'
  effective_loss_length_m: string
  sheath_edge_factor: string
  ion_wall_loss_s: string
  metastable_wall_loss_s: string
  escape_factor_mode: 'none' | 'explicit' | 'voigt_slab_self_consistent_v1' | 'mewe_self_consistent_v1'
  escape_length_m: string
  hot_electron_fraction: string
  hot_electron_temperature_eV: string
  transfer_mode: 'optically_thin' | 'uniform_slab_isolated_v1' | 'uniform_slab_grid_v1'
}

export type CRArchiveSummary = ApiResponse<'GET /api/scene-lab/virtual/coupled-cr/research/runs'>['runs'][number]
export type CRArchiveList = ApiResponse<'GET /api/scene-lab/virtual/coupled-cr/research/runs'>
export type CRArchiveDetail = ApiResponse<'GET /api/scene-lab/virtual/coupled-cr/research/runs/{run_id}'>
export type CRArchiveSaveResponse = ApiResponse<'POST /api/scene-lab/virtual/coupled-cr/research/runs'>
export type CRVerifyResponse = ApiResponse<'POST /api/scene-lab/virtual/coupled-cr/research/runs/{run_id}/verify'>

export interface CRSavedRunSummary {
  id: string
  savedAt: string
  input: CRResearchRequest
  model_id: string
  model_version: string
  dataset_sha256: string
  condition_identity: string
  observation_identity: string
  applicability_status: string
  applicability_basis: string
  fractions: Record<string, number>
  line_count: number
  key_lines: NonNullable<CRResearchResult['key_lines']>
  warnings: string[]
  solver_acceptance: Record<string, boolean | null>
  request_sha256: string
  result_content_sha256: string
  result_stored_sha256: string
  run_relative_path: string
  reproducedAt?: string
  reproductionVerified?: boolean
  verification?: CRVerifyResponse
}

export interface CRSavedRun extends CRSavedRunSummary {
  result?: CRResearchResult
}

export type CRSharedConditions = Omit<CRNormalizedRequest, 'model_id' | 'te_eV'>

export interface CRComparisonModelPlan {
  model_id: string
  model_version_label: string
  dataset_sha256: string
  role: string
  model_scope: string
  request: CRNormalizedRequest
}

export interface CRComparisonPlan {
  schema_version: 'cr-model-comparison-plan/1.0.0'
  model_scope: string
  density_meaning: CRDensityMeaning
  shared_conditions: CRSharedConditions
  models: CRComparisonModelPlan[]
}

export interface CRComparisonFailure {
  model_id: string
  error: string
}

export interface CRComparisonState {
  status: CRRunStatus
  error: string | null
  plan: CRComparisonPlan | null
  results: CRResearchResult[]
  failures: CRComparisonFailure[]
  pending_model_id: string | null
  started_at: string | null
  finished_at: string | null
}

export interface CRScanPlan {
  schema_version: 'cr-scan-plan/1.0.0'
  axis: CRScanAxis
  model_id: string
  model_scope: string
  density_meaning: CRDensityMeaning
  base_request: CRNormalizedRequest
  values: number[]
  requests: CRNormalizedRequest[]
}

export interface CRScanPoint {
  value: number
  te_eV: number
  ne_m3: number
  request: CRNormalizedRequest
  result: CRResearchResult
}

export interface CRScanFailure {
  value: number
  request: CRNormalizedRequest
  error: string
}

export interface CRScanState {
  status: CRRunStatus
  error: string | null
  axis: CRScanAxis | null
  plan: CRScanPlan | null
  points: CRScanPoint[]
  failures: CRScanFailure[]
  pending_value: number | null
  started_at: string | null
  finished_at: string | null
}

export interface CRReproductionState {
  run_id: string | null
  status: CRRunStatus
  error: string | null
  verification: CRVerifyResponse | null
  anomaly: { run_id: string; recordedAt: string; verification: CRVerifyResponse } | null
}

export interface CRSaveStatus {
  status: 'idle' | 'saving' | 'saved' | 'failed'
  run_id: string | null
  error: string | null
  saved_at: string | null
  result_key: string | null
}

export interface CRArchiveActionState {
  kind: 'loading' | 'deleting' | null
  run_id: string | null
  error: string | null
}

export interface CRResearchState {
  catalog: CRModelCatalog | null
  catalog_status: 'idle' | 'loading' | 'valid' | 'failed'
  catalog_error: string | null
  selected_model_id: string
  draft: CRDraft
  result: CRResearchResult | null
  request: CRResearchRequest | null
  status: CRRunStatus
  error: string | null
  pending_request: CRResearchRequest | null
  result_stale: boolean
  last_outcome: { kind: 'succeeded' | 'failed' | 'cancelled' | null; at: string | null; message: string | null }
  saved_runs: CRSavedRun[]
  archive_status: 'idle' | 'loading' | 'valid' | 'failed'
  archive_error: string | null
  archive_loaded_at: string | null
  save_status: CRSaveStatus
  archive_action: CRArchiveActionState
  reproduction: CRReproductionState
  comparison: CRComparisonState
  scan: CRScanState
}
