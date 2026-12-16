import type { AtomicSourceSummary, InstrumentPresetSummary } from '../common'

export interface M1DefaultPlasmaAssumptions {
  excitation_temperature_eV: number
  total_upper_column_density_m2: number
  intrinsic_gaussian_sigma_pm: number
  intrinsic_lorentz_hwhm_pm: number
  plot_wavelength_min_nm: number
  plot_wavelength_max_nm: number
  source_grid_points: number
  enable_grid_convergence: boolean
}

export interface M1SimulatorStatus {
  available: boolean
  message: string | null
  missing: string[]
  atomic_snapshot: string
  line_selection: string
  instrument_preset_count: number
  simulation_assumption_only: boolean
  experimental_interface_preserved: boolean
  experimental_intake_contract: string
}

export interface M1SimulatorCatalog {
  simulation_assumption_only: boolean
  experimental_validation: boolean
  atomic_snapshot_id: string
  atomic_snapshot_path: string
  atomic_snapshot_sha256: string
  species: string
  wavelength_medium: string
  level_count: number
  transition_count: number
  source_records: AtomicSourceSummary[]
  line_selection_id: string
  line_selection_path: string
  line_selection_sha256: string
  line_selection_review_status: string
  selected_line_count: number
  selected_wavelengths_nm: number[]
  instrument_presets: InstrumentPresetSummary[]
  default_plasma: M1DefaultPlasmaAssumptions
}

export interface M1SimulatedLineRow {
  transition_id: string
  wavelength_nm: number
  wavelength_medium: string
  upper_level_id: string
  lower_level_id: string
  upper_energy_eV: number
  einstein_a_s: number
  integrated_radiance_W_m2_sr: number
  relative_radiance_fraction: number
}

export interface M1UpperLevelRow {
  level_id: string
  energy_eV: number
  degeneracy: number
  relative_population: number
}

export interface M1ThroughputAuditSummary {
  source_spectral_integral_W_m2_sr: number
  response_weighted_spectral_integral_W_m2_sr: number
  broadened_spectral_integral_W_m2_sr: number
  detector_band_spectral_integral_W_m2_sr: number
  response_weighted_to_source_ratio: number | null
  ilsf_retained_fraction: number | null
  detector_band_retained_fraction: number | null
  expected_signal_counts_sum: number
  expected_dark_counts_sum: number
  expected_total_counts_sum: number
}

export interface M1GridConvergenceSummary {
  status: string
  relative_tolerance: number
  refinement_levels: number
  final_source_grid_points: number
  final_relative_l1_difference: number | null
  final_max_peak_difference: number | null
}

export interface M1SimulationRunResponse {
  run_id: string
  status: string
  simulation_assumption_only: boolean
  experimental_validation: boolean
  excitation_temperature_note: string
  atomic_snapshot_id: string
  atomic_snapshot_sha256: string
  line_selection_id: string
  line_selection_sha256: string
  line_selection_review_status: string
  instrument_model_id: string
  instrument_preset: string
  instrument_config_sha256: string
  manifest_sha256: string
  arrays_sha256: string
  figure_sha256: string
  wavelength_medium: string
  source_grid_points: number
  pixel_count: number
  selected_line_count: number
  saturated_pixel_count: number
  bad_pixel_count: number
  peak_detector_counts: number
  full_well_counts: number
  total_integrated_line_radiance_W_m2_sr: number
  plot_wavelength_min_nm: number
  plot_wavelength_max_nm: number
  grid_convergence: M1GridConvergenceSummary | null
  spectral_throughput_audit: M1ThroughputAuditSummary
  lines: M1SimulatedLineRow[]
  upper_levels: M1UpperLevelRow[]
  intrinsic_wavelength_nm: number[]
  intrinsic_spectral_density_W_m2_sr_nm: number[]
  pixel_centers_nm: number[]
  pixel_edges_nm: number[]
  detector_counts: number[]
  expected_linear_counts: number[]
  saturated_mask: boolean[]
  artifacts: string[]
}

export interface M1SimulationValidateResponse {
  run_id: string
  status: string
  preview_id: string
  source_grid_points: number
  pixel_count: number
  selected_line_count: number
  manifest_sha256: string
  arrays_sha256: string
  figure_sha256: string
}
