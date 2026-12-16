export interface DemoHubStatus {
  available: boolean
  message: string | null
  config: string
}

export interface DemoHubOverview {
  hub_id: string
  read_only: boolean
  new_scientific_calls: number
  exposure_rows: Array<{
    job_key: string
    point_index: number
    policy_id: string
    status: string
    plan?: { selected_exposure_s?: number | null }
    error?: { message?: string } | null
  }>
  ideal_observations: Array<{
    observation_key: string
    job_key: string
    status: string
  }>
  counts: {
    observations: number
    branches: number
    completed_tasks: number
    retained_plan_blocks: number
  }
}

export interface DemoSimulation {
  observation: {
    job_key: string
    observation_key: string
    exposure_s?: number | null
    status: string
  }
  wavelength_m: number[]
  pixel_edges_m: number[]
  observed_counts: number[]
  focus_wavelength_bounds_m: number[]
  wavelength_medium: string
}

export interface RecoveryCatalog {
  observations: Array<{
    observation_key: string
    job_key: string
    status: string
    noise_mode: string
  }>
  downloads: string[]
  confidence_interval_computed: boolean
}

export interface RecoveryView {
  observation: {
    observation_key: string
    job_key: string
    status: string
    noise_mode: string
  }
  branches: Array<{
    model?: string
    status?: string
    fitted_counts: number[]
    weighted_residuals: number[]
  }>
  wavelength_m: number[]
  observed_counts: number[]
  usable_mask: boolean[]
  usable_pixels: number
  paired_cost: Record<string, unknown>
  confidence_interval_computed: boolean
}

export type MechanismRow = Record<string, string | number | null>

export interface MechanismMetadata {
  scientific_execution_requested: boolean
  wavelengths_nm: number[]
  identities: Record<string, string>
  figures: Record<string, string[]>
  artifacts: string[]
  source_review_status: string
  donor_scope: string
}

export interface MechanismLine {
  wavelength_nm: number
  transition_id: string
  upper_level: string
  residual: MechanismRow[]
  upper: MechanismRow[]
  donor_available: boolean
  donor: MechanismRow[]
  dominant_link: MechanismRow[]
  link_changes: MechanismRow[]
}

export interface MixingMetadata {
  identities: Record<string, string>
  artifacts: string[]
  scientific_execution_requested: boolean
  source_review_status: string
  figures: string[]
}

export interface MixingView {
  policy: string
  responses: MechanismRow[]
  secants: MechanismRow[]
  ordering: MechanismRow[]
}

export interface NodeMetadata {
  identities: Record<string, string>
  artifacts: string[]
  scientific_execution_requested: boolean
  source_review_status: string
}

export interface NodeView {
  temperature_eV: number
  policy: string
  report: string
  request: Record<string, unknown>
  summary: Record<string, string | number>
  lines: MechanismRow[]
  wavelength_nm: number[]
  counts: number[]
}

export interface ResearchFigure {
  name: string
  png: string
  svg: string
}

export interface ResearchDownload {
  name: string
  url: string
  sha256: string
  bytes: number
}

export interface ResearchReport {
  key: string
  family: string
  step: number
  study_id: string
  study_status: string
  creation_status: string
  manifest_sha256: string
  source_bindings: number
  file_count: number
  historical_new_fits: number
  table: Record<string, unknown>
  figures: ResearchFigure[]
  documents: Record<string, string>
  downloads: ResearchDownload[]
}

export interface ResearchCatalog {
  schema_version: string
  overview_id: string
  snapshot_id: string
  unique_source_files: number
  config_sha256: string
  reports: ResearchReport[]
  scientific_calls: number
  array_decodes: number
  report_regenerations: number
}

export interface ExposureRow {
  job_key: string
  plan_row_index: number
  point_index: number
  policy_id: string
  preparation_status: string
  status: string
  can_run: boolean
  error?: { message?: string } | null
  counters?: Record<string, unknown> | null
}

export interface ExposureCatalog {
  browser_id: string
  rows: ExposureRow[]
  busy: boolean
  automatic_execution: boolean
}

export interface ExposureTrace {
  slot?: string
  counts: Array<number | null>
}

export interface ExposureView extends ExposureRow {
  wavelength_m: number[]
  traces: ExposureTrace[]
  downloads: string[]
  plot_bounds_m: number[] | null
  focus_bounds_m: number[] | null
  wavelength_medium: string | null
}

export interface PredictionCatalog {
  observations: Array<Record<string, unknown>>
  partitions: string[]
  profiles: string[]
  models: Array<{ model_id: string; available: boolean; alpha: number | null }>
  labels_used: boolean
  target_names: string[]
  target_units: string[]
}

export interface PredictionSpectrum {
  pixel_centers_m: Array<number | null>
  observed_counts: Array<number | null>
  sigma_counts: Array<number | null>
  usable_mask: Array<boolean | null>
  exposure_s: number
  wavelength_medium: string
}

export interface PredictionView {
  observation: Record<string, unknown>
  saved_result: Record<string, unknown>
  spectrum: PredictionSpectrum
  contract: Record<string, unknown>
  model_available: boolean
}

export interface RecoveryCatalogM1 {
  browser_id: string
  status: string
  read_only: boolean
  scientific_evaluations: number
  observations: Array<Record<string, unknown> & { observation_key: string }>
  branch_status_counts: Record<string, number>
  CPU_passing_records: number
  downloads: string[]
  confidence_interval_computed: boolean
  source_binding_count: number
}

export interface RecoveryViewM1 {
  observation: Record<string, unknown> & { observation_key: string }
  branches: Array<{
    model?: string
    status?: string
    fitted_counts: number[]
    weighted_residuals: number[]
  }>
  wavelength_m: number[]
  observed_counts: number[]
  usable_pixels: number
  paired_cost: Record<string, unknown>
  confidence_interval_computed: boolean
}
