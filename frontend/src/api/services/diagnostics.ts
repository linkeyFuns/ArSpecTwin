import { requestJson, type RequestOptions } from '../client.ts'
import type { ApiRequest } from '../generated/api.generated.ts'

export const diagnosticsApi = {
  getStatus: (options?: RequestOptions) =>
    requestJson('GET /api/diagnostics/status', options),

  identifyLines: (
    body: ApiRequest<'POST /api/diagnostics/identify-lines'>,
    options?: RequestOptions,
  ) =>
    requestJson('POST /api/diagnostics/identify-lines', { ...options, body }),

  fitLine: (
    body: ApiRequest<'POST /api/diagnostics/fit-line'>,
    options?: RequestOptions,
  ) =>
    requestJson('POST /api/diagnostics/fit-line', { ...options, body }),

  runSyntheticStudy: (
    body: ApiRequest<'POST /api/diagnostics/synthetic-study'>,
    options?: RequestOptions,
  ) =>
    requestJson('POST /api/diagnostics/synthetic-study', { ...options, body }),

  runMolecularStudy: (
    body: ApiRequest<'POST /api/diagnostics/molecular-study'>,
    options?: RequestOptions,
  ) =>
    requestJson('POST /api/diagnostics/molecular-study', { ...options, body }),

  runSpeciesRecovery: (
    body: ApiRequest<'POST /api/diagnostics/species-recovery'>,
    options?: RequestOptions,
  ) =>
    requestJson('POST /api/diagnostics/species-recovery', { ...options, body }),
}
