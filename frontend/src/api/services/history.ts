import { requestJson, type RequestOptions } from '../client.ts'
import type { ApiRequest } from '../generated/api.generated.ts'

export const historyApi = {
  getWorkbenchRunIndex: (options?: RequestOptions) =>
    requestJson('GET /api/run/workbench-index', options),

  listHistoricalArchives: (options?: RequestOptions) =>
    requestJson('GET /api/history/archives', options),

  inspectHistoricalArchive: (archiveId: string, options?: RequestOptions) =>
    requestJson('GET /api/history/archives/{archive_id}', {
      ...options,
      params: { archive_id: archiveId },
    }),

  runResearchWorkflowReport: (
    body: ApiRequest<'POST /api/run/research-workflow/report'>,
    options?: RequestOptions,
  ) =>
    requestJson('POST /api/run/research-workflow/report', { ...options, body }),

  validateResearchWorkflowArchive: (
    body: ApiRequest<'POST /api/run/research-workflow/validate-archive'>,
    options?: RequestOptions,
  ) =>
    requestJson('POST /api/run/research-workflow/validate-archive', { ...options, body }),
}
