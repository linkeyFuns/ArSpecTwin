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
