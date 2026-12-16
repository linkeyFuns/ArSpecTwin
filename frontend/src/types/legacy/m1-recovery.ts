import type { LineFitAttempt } from '../diagnostics'

export interface M1RecoveredParameterRow {
  name: string
  unit: string
  true_value: number
  initial_value: number
  recovered_value: number | null
  relative_error_pct: number | null
  fisher_log_std: number | null
  hit_bound: boolean
}

export interface M1FisherSummary {
  parameter_names: string[]
  numerical_rank: number
  parameter_count: number
  full_rank: boolean
  condition_number: number | null
  sigma_ln_T_exc: number | null
  warning_rule_passed: boolean
  warning_rule_note: string
  correlation_matrix: number[][] | null
}

export interface M1RecoverySimResponse {
  simulation_assumption_only: boolean
  experimental_validation: boolean
  scientific_scope_note: string
  atomic_snapshot_id: string
  atomic_snapshot_sha256: string
  line_selection_id: string
  instrument_model_id: string
  instrument_preset: string
  seed: number
  fix_intrinsic_width: boolean
  pixel_count: number
  usable_pixel_count: number
  saturated_pixel_count: number
  bad_pixel_count: number
  peak_observed_counts: number
  full_well_counts: number
  fit_status: string
  reason_code: string | null
  message: string
  objective: number | null
  evaluations: number
  attempts: LineFitAttempt[]
  parameters: M1RecoveredParameterRow[]
  fisher: M1FisherSummary
  plot_wavelength_min_nm: number
  plot_wavelength_max_nm: number
  wavelength_nm: number[]
  observed_counts: Array<number | null>
  expected_true_counts: Array<number | null>
  fitted_counts: Array<number | null>
  weighted_residuals: Array<number | null>
}
