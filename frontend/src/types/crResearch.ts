import type { ApiRequest, ApiResponse } from '../api/generated/api.generated.ts'

export type CRModelCatalog = ApiResponse<'GET /api/scene-lab/virtual/coupled-cr/models'>
export type CRModelInfo = CRModelCatalog['models'][number]
export type CRResearchRequest = ApiRequest<'POST /api/scene-lab/virtual/coupled-cr/research'>
export type CRResearchResult = ApiResponse<'POST /api/scene-lab/virtual/coupled-cr/research'>
export type CRResearchMode = 'fixed_ne' | 'quasineutral'
export interface CRNormalizedRequest extends CRResearchRequest {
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

export interface CRDraft {
  model_id: string
  mode: CRResearchMode
  te_eV: string
  ne_m3: string
  total_ar_m3: string
  min_nm: string
  max_nm: string
  los_m: string
  pixel_count: string
  instrument_fwhm_nm: string
  gaussian_sigma_nm: string
  exposure_s: string
  conversion_counts_m2_sr_per_joule: string
  include_lines: boolean
}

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
  reproducedAt?: string
  reproductionVerified?: boolean
}

export interface CRSavedRun extends CRSavedRunSummary {
  result?: CRResearchResult
}

export interface CRComparisonState {
  status: CRRunStatus
  error: string | null
  request: CRResearchRequest | null
  model_ids: string[]
  results: CRResearchResult[]
  pending_model_id: string | null
}

export interface CRScanPoint {
  value: number
  te_eV: number
  ne_m3: number
  result: CRResearchResult
}

export interface CRScanState {
  status: CRRunStatus
  error: string | null
  axis: 'te_eV' | 'ne_m3' | null
  values: number[]
  points: CRScanPoint[]
  pending_value: number | null
}

export interface CRReproductionState {
  run_id: string | null
  status: CRRunStatus
  error: string | null
}

export interface CRResearchState {
  catalog: CRModelCatalog | null
  catalog_status: 'idle' | 'loading' | 'valid' | 'failed'
  catalog_error: string | null
  selected_model_id: string
  draft: CRDraft
  result: CRResearchResult | null
  status: CRRunStatus
  error: string | null
  request: CRResearchRequest | null
  saved_runs: CRSavedRun[]
  reproduction: CRReproductionState
  comparison: CRComparisonState
  scan: CRScanState
}
