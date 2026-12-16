import type { InstrumentPresetSummary } from '../common'
import type { M1ThroughputAuditSummary } from './m1'

export interface M2SourceBindingSummary {
  role: string
  path: string
  sha256: string
}

export interface M2DefaultConditions {
  electron_temperature_eV: number
  electron_density_m3: number
  neutral_argon_density_m3: number
  line_of_sight_m: number
  beta_1s4: number
  beta_1s2: number
  onset_policy: 'zero_onset' | 'clipped_table'
  intrinsic_gaussian_sigma_pm: number
  intrinsic_lorentz_hwhm_pm: number
  plot_wavelength_min_nm: number
  plot_wavelength_max_nm: number
  source_grid_points: number
}

export interface M2SimulatorStatus {
  available: boolean
  message: string | null
  missing: string[]
  atomic_snapshot: string
  puech_raw: string
  stepwise_manifest: string
  mixing_manifest: string
  instrument_preset_count: number
  simulation_assumption_only: boolean
  experimental_interface_preserved: boolean
  experimental_intake_contract: string
}

export interface M2SimulatorCatalog {
  simulation_assumption_only: boolean
  experimental_validation: boolean
  atomic_snapshot_id: string
  atomic_snapshot_path: string
  atomic_snapshot_sha256: string
  wavelength_medium: string
  state_count: number
  optical_transition_count: number
  ground_channel_count: number
  stepwise_channel_count: number
  mixing_channel_count: number
  resonance_branch_count: number
  expected_active_process_count: number
  onset_policies: Array<'zero_onset' | 'clipped_table'>
  source_bindings: M2SourceBindingSummary[]
  instrument_presets: InstrumentPresetSummary[]
  default_conditions: M2DefaultConditions
  scientific_scope_note: string
}

export interface M2StatePopulationRow {
  state_id: string
  display_name: string
  role: 'ground' | '4s_metastable' | '4s_resonance' | '4p'
  energy_eV: number
  degeneracy: number
  density_m3: number
  fraction: number
}

export interface M2SimulatedLineRow {
  transition_id: string
  wavelength_nm: number
  wavelength_medium: string
  upper_level_id: string
  lower_level_id: string
  upper_energy_eV: number
  einstein_a_s: number
  integrated_radiance_W_m2_sr: number
  relative_radiance_fraction: number
  in_detector_band: boolean
}

export interface M2SolverDiagnostics {
  active_process_count: number
  disabled_process_count: number
  ground_channel_count: number
  stepwise_channel_count: number
  mixing_channel_count: number
  resonance_branch_count: number
  matrix_rank: number
  condition_number: number
  relative_residual: number
  max_column_conservation_error: number
}

export interface M2SimulationRunResponse {
  run_id: string
  status: string
  simulation_assumption_only: boolean
  experimental_validation: boolean
  scientific_scope_note: string
  onset_policy: string
  electron_temperature_eV: number
  electron_density_m3: number
  neutral_argon_density_m3: number
  line_of_sight_m: number
  beta_1s4: number
  beta_1s2: number
  atomic_snapshot_id: string
  atomic_snapshot_sha256: string
  instrument_model_id: string
  instrument_preset: string
  instrument_config_sha256: string
  manifest_sha256: string
  arrays_sha256: string
  wavelength_medium: string
  source_grid_points: number
  pixel_count: number
  optical_line_count: number
  saturated_pixel_count: number
  bad_pixel_count: number
  peak_detector_counts: number
  full_well_counts: number
  total_integrated_line_radiance_W_m2_sr: number
  plot_wavelength_min_nm: number
  plot_wavelength_max_nm: number
  solver: M2SolverDiagnostics
  spectral_throughput_audit: M1ThroughputAuditSummary
  source_bindings: M2SourceBindingSummary[]
  states: M2StatePopulationRow[]
  lines: M2SimulatedLineRow[]
  intrinsic_wavelength_nm: number[]
  intrinsic_spectral_density_W_m2_sr_nm: number[]
  pixel_centers_nm: number[]
  pixel_edges_nm: number[]
  detector_counts: number[]
  expected_linear_counts: number[]
  saturated_mask: boolean[]
  artifacts: string[]
}

export interface M2SimulationValidateResponse {
  run_id: string
  status: string
  state_count: number
  optical_line_count: number
  pixel_count: number
  active_process_count: number
  manifest_sha256: string
  arrays_sha256: string
  instrument_config_sha256: string
}
