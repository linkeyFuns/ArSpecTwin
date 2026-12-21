import { requestJson, type RequestOptions } from '../client.ts'
import type { ApiRequest } from '../generated/api.generated.ts'

export const experimentApi = {
  getHealth: (options?: RequestOptions) =>
    requestJson('GET /api/health', options),

  getExperimentStatus: (options?: RequestOptions) =>
    requestJson('GET /api/experiment/status', options),

  inspectIntake: (
    body: ApiRequest<'POST /api/experiment/inspect-intake'>,
    options?: RequestOptions,
  ) =>
    requestJson('POST /api/experiment/inspect-intake', { ...options, body }),

  getResearchPreparationStatus: (options?: RequestOptions) =>
    requestJson('GET /api/experiment/research-preparation/status', options),

  inspectResearchPreparation: (
    body: ApiRequest<'POST /api/experiment/research-preparation/inspect'>,
    options?: RequestOptions,
  ) =>
    requestJson('POST /api/experiment/research-preparation/inspect', { ...options, body }),
}
