import type { InstrumentPresetSummary } from '../common'
import type { M1ThroughputAuditSummary } from './m1'

export type BroadbandPopulationMode = 'boltzmann_neutral_gas' | 'boltzmann_upper_column'
export type BroadbandBroadeningMode = 'doppler_gas_temperature' | 'physical_plasma' | 'manual'
export type BroadbandSelfAbsorptionMode =
  | 'none'
  | 'boltzmann_lower_levels'
  | 'explicit_4s_metastable_override'
export type BroadbandPhotonEnergyMode = 'hc_over_tabulated_wavelength' | 'level_energy_difference'

export interface BroadbandBandPreset {
  preset_id: string
  label: string
  wavelength_min_nm: number
  wavelength_max_nm: number
  description: string
}

export interface BroadbandFamilyCount {
  family: string
  line_count: number
  wavelength_min_nm: number
  wavelength_max_nm: number
}

export interface BroadbandFamilyRadiance {
  family: string
  line_count: number
  in_band_line_count: number
  wavelength_min_nm: number
  wavelength_max_nm: number
  integrated_radiance_W_m2_sr: number
  radiance_fraction: number
}

export interface BroadbandDefaultAssumptions {
  population_mode: BroadbandPopulationMode
  excitation_temperature_eV: number
  neutral_argon_density_m3: number
  line_of_sight_m: number
  total_upper_column_density_m2: number
  broadening_mode: BroadbandBroadeningMode
  gas_temperature_K: number
  electron_density_m3: number
  electron_temperature_eV: number
  include_natural_broadening: boolean
  include_vdw_broadening: boolean
  include_stark_broadening: boolean
  intrinsic_gaussian_sigma_pm: number
  intrinsic_lorentz_hwhm_pm: number
  self_absorption_mode: BroadbandSelfAbsorptionMode
  metastable_4s_density_m3: number
  include_ar_ii: boolean
  ar_ii_ion_fraction: number
  ar_ii_excitation_temperature_eV: number
  include_continuum: boolean
  include_free_free: boolean
  include_free_bound: boolean
  continuum_gaunt_ff: number
  continuum_biberman_xi_fb: number
  wavelength_min_nm: number
  wavelength_max_nm: number
  require_observed_wavelength: boolean
  photon_energy_convention: BroadbandPhotonEnergyMode
  include_detector_noise: boolean
  random_seed: number
}

export interface BroadbandDischargePreset {
  preset_id: string
  label: string
  description: string
  requires_ar_ii: boolean
  assumptions: BroadbandDefaultAssumptions
}

export interface BroadbandArIStatus {
  available: boolean
  ar_ii_available: boolean
  simulation_assumption_only: boolean
  message: string
  missing: string[]
  nist_raw_path: string
  nist_manifest_path: string
  nist_raw_sha256: string | null
  ar_ii_raw_path: string
  ar_ii_manifest_path: string
  ar_ii_raw_sha256: string | null
  total_transition_count_200_1100: number
  observed_transition_count_200_1100: number
  level_count_200_1100: number
  ar_ii_transition_count_200_1100: number
  ar_ii_level_count_200_1100: number
  preset_count: number
}

export interface BroadbandArICatalog {
  simulation_assumption_only: boolean
  experimental_interface_preserved: boolean
  source_name: string
  source_version: string
  access_date: string
  review_status: string
  rights_status: string
  nist_raw_path: string
  nist_raw_sha256: string
  nist_manifest_path: string
  ar_ii_available: boolean
  ar_ii_raw_path: string
  ar_ii_raw_sha256: string | null
  ar_ii_manifest_path: string
  ar_ii_transition_count: number
  ar_ii_level_count: number
  wavelength_medium: string
  total_transition_count: number
  observed_transition_count: number
  ritz_only_transition_count: number
  level_count: number
  actual_wavelength_min_nm: number
  actual_wavelength_max_nm: number
  families: BroadbandFamilyCount[]
  band_presets: BroadbandBandPreset[]
  discharge_presets: BroadbandDischargePreset[]
  defaults: BroadbandDefaultAssumptions
  default_preset: string
  instrument_presets: InstrumentPresetSummary[]
  scientific_boundaries: string[]
}

export interface BroadbandLineRow {
  transition_id: string
  species: string
  wavelength_nm: number
  wavelength_kind: string
  family: string
  upper_level_id: string
  upper_configuration: string
  upper_term: string
  upper_j: string
  lower_configuration: string
  lower_term: string
  lower_j: string
  upper_energy_eV: number
  upper_degeneracy: number
  einstein_a_s: number
  gaussian_sigma_pm: number
  lorentz_hwhm_pm: number
  integrated_radiance_W_m2_sr: number
  radiance_fraction: number
  line_center_optical_depth: number
  line_center_transmission: number
  within_detector_band: boolean
}

export interface BroadbandArIRunResponse {
  run_id: string
  status: string
  simulation_assumption_only: boolean
  experimental_validation: boolean
  species: string
  population_mode: BroadbandPopulationMode
  broadening_mode: BroadbandBroadeningMode
  self_absorption_mode: BroadbandSelfAbsorptionMode
  photon_energy_convention: BroadbandPhotonEnergyMode
  wavelength_medium: string
  include_detector_noise: boolean
  random_seed: number | null
  excitation_temperature_eV: number
  gas_temperature_K: number | null
  neutral_argon_density_m3: number | null
  line_of_sight_m: number | null
  electron_density_m3: number | null
  electron_temperature_eV: number | null
  equivalent_ideal_gas_pressure_Pa: number | null
  truncated_partition_function: number | null
  effective_total_upper_column_density_m2: number
  doppler_sigma_min_pm: number
  doppler_sigma_max_pm: number
  lorentz_hwhm_pm: number
  natural_hwhm_max_pm: number
  vdw_hwhm_max_pm: number
  stark_hwhm_max_pm: number
  total_lorentz_hwhm_max_pm: number
  stark_model_tag: string | null
  max_line_center_optical_depth: number
  optically_thick_line_count: number
  inverted_line_count: number
  thin_total_radiance_W_m2_sr: number
  emergent_total_radiance_W_m2_sr: number
  self_absorption_transmission_ratio: number
  include_ar_ii: boolean
  ar_ii_ion_fraction: number | null
  ar_ii_excitation_temperature_eV: number | null
  ar_i_line_count: number
  ar_ii_line_count: number
  ar_i_integrated_radiance_W_m2_sr: number
  ar_ii_integrated_radiance_W_m2_sr: number
  include_continuum: boolean
  continuum_free_free_radiance_W_m2_sr: number
  continuum_free_bound_radiance_W_m2_sr: number
  continuum_integrated_radiance_W_m2_sr: number
  nist_raw_path: string
  nist_raw_sha256: string
  ar_ii_raw_path: string | null
  ar_ii_raw_sha256: string | null
  instrument_model_id: string
  instrument_preset: string
  instrument_config_sha256: string
  manifest_sha256: string
  arrays_sha256: string
  pixel_csv_sha256: string
  line_ledger_csv_sha256: string
  wavelength_min_nm: number
  wavelength_max_nm: number
  source_grid_points: number
  pixel_count: number
  total_line_count: number
  in_band_line_count: number
  observed_line_count: number
  ritz_only_line_count: number
  level_count: number
  saturated_pixel_count: number
  bad_pixel_count: number
  peak_detector_counts: number
  peak_expected_linear_counts: number
  full_well_counts: number
  total_integrated_line_radiance_W_m2_sr: number
  source_quadrature_relative_error: number
  spectral_throughput_audit: M1ThroughputAuditSummary
  families: BroadbandFamilyRadiance[]
  lines: BroadbandLineRow[]
  intrinsic_wavelength_nm: number[]
  intrinsic_spectral_density_W_m2_sr_nm: number[]
  pixel_centers_nm: number[]
  expected_linear_counts: number[]
  detector_counts: number[]
  saturated_mask: boolean[]
  artifacts: string[]
  scientific_boundaries: string[]
}

export interface BroadbandArIValidateResponse {
  run_id: string
  status: string
  source_grid_points: number
  pixel_count: number
  total_line_count: number
  manifest_sha256: string
  arrays_sha256: string
  pixel_csv_sha256: string
  line_ledger_csv_sha256: string
  instrument_config_sha256: string
  nist_raw_sha256: string
}
