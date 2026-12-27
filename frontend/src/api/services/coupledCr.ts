import { requestJson, type RequestOptions } from '../client.ts'
import type { ApiRequest } from '../generated/api.generated.ts'

export const coupledCrApi = {
  getStatus: (options?: RequestOptions) =>
    requestJson('GET /api/scene-lab/virtual/coupled-cr/status', options),

  listModels: (options?: RequestOptions) =>
    requestJson('GET /api/scene-lab/virtual/coupled-cr/models', options),

  research: (
    body: ApiRequest<'POST /api/scene-lab/virtual/coupled-cr/research'>,
    options?: RequestOptions,
  ) =>
    requestJson('POST /api/scene-lab/virtual/coupled-cr/research', { ...options, body }),

  simulate: (
    body: ApiRequest<'POST /api/scene-lab/virtual/coupled-cr/simulate'>,
    options?: RequestOptions,
  ) =>
    requestJson('POST /api/scene-lab/virtual/coupled-cr/simulate', { ...options, body }),

  scan: (
    body: ApiRequest<'POST /api/scene-lab/virtual/coupled-cr/scan'>,
    options?: RequestOptions,
  ) =>
    requestJson('POST /api/scene-lab/virtual/coupled-cr/scan', { ...options, body }),

  sensitivity: (
    body: ApiRequest<'POST /api/scene-lab/virtual/coupled-cr/sensitivity'>,
    options?: RequestOptions,
  ) =>
    requestJson('POST /api/scene-lab/virtual/coupled-cr/sensitivity', { ...options, body }),

  joint: (
    body: ApiRequest<'POST /api/scene-lab/virtual/coupled-cr/joint'>,
    options?: RequestOptions,
  ) =>
    requestJson('POST /api/scene-lab/virtual/coupled-cr/joint', { ...options, body }),

  listRuns: (options?: RequestOptions) =>
    requestJson('GET /api/scene-lab/virtual/coupled-cr/runs', options),

  getRun: (runId: string, options?: RequestOptions) =>
    requestJson('GET /api/scene-lab/virtual/coupled-cr/runs/{run_id}', {
      ...options,
      params: { run_id: runId },
    }),

  replay: (runId: string, options?: RequestOptions) =>
    requestJson('POST /api/scene-lab/virtual/coupled-cr/runs/{run_id}/replay', {
      ...options,
      params: { run_id: runId },
    }),
}
