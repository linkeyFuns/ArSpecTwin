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
