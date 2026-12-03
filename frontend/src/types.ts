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
  scan_counts: number[][][][]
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
