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
