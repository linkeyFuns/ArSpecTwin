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
