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

export interface AtomicSourceSummary {
  source_id: string
  source_version: string
  access_date: string
  source_hash: string
  license_status: string
}

export interface InstrumentPresetSummary {
  preset_id: string
  path: string
  model_id: string
  file_sha256: string
  wavelength_medium: string
  wavelength_min_nm: number
  wavelength_max_nm: number
  pixel_count: number
  ilsf_wavelength_nm: number[]
  ilsf_fwhm_nm: number[]
  ilsf_lorentz_fraction: number[]
  response_wavelength_nm: number[]
  relative_response: number[]
  exposure_s: number
  conversion_counts_m2_sr_per_joule: number
  dark_rate_counts_s: number
  read_noise_std_counts: number
  full_well_counts: number
  adc_bits: number
  nonlinearity_curvature: number
  curve_out_of_bounds_policy: string
  assumption_notes: string[]
}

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

export interface RoleSchemaRequirement {
  role: string
  required_columns: string[]
  units: Record<string, string>
}

export interface ExperimentInterfaceStatus {
  protocol_id: string
  interface_preserved: boolean
  experimental_data_present: boolean
  readiness_status: string
  calibration_dir: string
  calibration_file_count: number
  calibration_request_id: string
  calibration_request_path: string
  calibration_request_sha256: string
  calibration_review_status: string
  required_calibration_roles: string[]
  preprocessing_id: string
  preprocessing_path: string
  preprocessing_sha256: string
  preprocessing_review_status: string
  dark_subtraction_enabled: boolean
  negative_corrected_counts_policy: string
  uncertainty_mode: string
  role_schemas: RoleSchemaRequirement[]
  human_review_gates: string[]
}

export interface ExperimentFileAuditSummary {
  file_id: string
  role: string
  relative_path: string
  status: string
  reasons: string[]
}

export interface ExperimentMeasurementAuditSummary {
  measurement_id: string
  condition_id: string
  replicate_id: string
  dataset_role: string
  status: string
  blocking_file_ids: string[]
}

export interface ExperimentIntakeInspectResponse {
  intake_id: string
  experiment_protocol_id: string
  instrument_id: string
  manifest_path: string
  manifest_file_sha256: string
  data_root: string
  status: string
  human_review_status: string
  file_count: number
  verified_file_count: number
  failed_file_count: number
  measurement_count: number
  machine_valid_measurement_count: number
  blocked_measurement_count: number
  files: ExperimentFileAuditSummary[]
  measurements: ExperimentMeasurementAuditSummary[]
}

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
