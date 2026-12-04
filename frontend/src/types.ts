export interface SpectrumPreviewResponse {
  wavelength_nm: number[]
  source_spectral_density: number[]
  emergent_spectral_radiance: number[]
  optical_depth: number[]
  source_integral: number
  emergent_integral: number
  transfer_retained_fraction: number | null
  synthetic_test_only: boolean
}

export interface SyntheticRunRequest {
  seed: number
  wavelength_min_nm: number
  wavelength_max_nm: number
  sample_count: number
  line_center_nm: number
  line_sigma_pm: number
  tau_scale: number
  scan_center_count: number
  trigger_count: number
  repeat_count: number
  time_bin_count: number
  time_bin_width_s: number
  trigger_interval_s: number
}

export interface RunResultResponse {
  run_id: string
  status: string
  reason_code: string | null
  message: string | null
  synthetic_test_only: boolean
  artifact_count: number | null
  manifest_sha256: string | null
  receipt_sha256: string | null
  wavelength_nm: number[]
  emergent_spectral_radiance: number[]
  optical_depth: number[]
  scan_center_nm: number[]
  scan_time_bins_s: number[]
  scan_trigger_times_s: number[]
  scan_counts: number[][][][]
  scan_expected_counts: number[][][][]
  scan_accumulated_counts: number[][][]
  forward_audit: Record<string, number | null>
}

export interface RunArtifactResult {
  run_id: string
  status: string
  reason_code: string | null
  message: string | null
  artifact_count: number | null
}

export interface RunBackupResult {
  run_id: string
  status: string
  reason_code: string | null
  archive: string | null
  receipt: string | null
}

export interface RunRestoreResult {
  run_id: string
  status: string
  reason_code: string | null
  restored: string | null
}

export interface LineFitRequest {
  line_center_nm: number
  line_sigma_pm: number
  amplitude: number
  tau_scale: number
  noise_scale: number
  initial_center_nm: number
  initial_sigma_pm: number
  max_evaluations: number
  sample_count: number
}

export interface LineFitAttempt {
  start_index: number
  status: string
  evaluations: number | null
  objective: number | null
  message: string
}

export interface LineFitResponse {
  status: string
  reason_code: string | null
  true_center_nm: number
  true_sigma_pm: number
  fitted_center_nm: number | null
  fitted_sigma_pm: number | null
  objective: number | null
  evaluations: number
  attempts: LineFitAttempt[]
  wavelength_nm: number[]
  observed: number[]
  fitted: number[]
}

export interface PortalArgument {
  name: string
  required: boolean
  kind: string
  default: unknown | null
  choices: string[] | null
  help: string
  positional: boolean
}

export interface PortalInfo {
  name: string
  description: string
  script: string
  category: string
  arguments: PortalArgument[]
  running: boolean
  url: string | null
  pid: number | null
  last_error: string | null
}

export interface PortalListResponse {
  portals: PortalInfo[]
}

export interface PortalLaunchResult {
  name: string
  status: string
  url: string | null
  pid: number | null
  message: string | null
}

export interface RetrievalStatus {
  available: boolean
  message: string | null
  reports_root: string
}

export interface RetrievalCatalog {
  busy: boolean
  sources: Array<{ source_id: string; status: string }>
  runs: Array<{ job_id: string; status: string; source_id?: string }>
}

export interface RetrievalJobView {
  job_id: string
  status: string
  source_id: string
  error: { message?: string } | null
  artifacts: string[]
  selected?: {
    temperature_eV: number
    density_m3: number
    beta_1s4: number
    beta_1s2: number
    brightness_scale: number
    weighted_sse: number
  }
  temperature_ranking?: Array<{
    temperature_eV: number
    weighted_sse: number
    density_m3: number
    beta_1s4: number
    beta_1s2: number
  }>
  usable_measurements?: number
  unique_usable_pixels?: number
}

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
