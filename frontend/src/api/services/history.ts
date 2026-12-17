import { requestJson, type RequestOptions } from '../client.ts'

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
}
