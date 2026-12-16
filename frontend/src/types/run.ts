import type { ApiResponse, ApiSchemas } from '../api/generated/api.generated.ts'

export type WorkbenchRunIndex = ApiResponse<'GET /api/run/workbench-index'>
export type WorkbenchRunEntry = WorkbenchRunIndex['runs'][number]
export type ReplayVerificationResult = ApiSchemas['VirtualReplayVerificationResponse']
export type SweepReplayResult = ApiSchemas['WorkbenchSweepReplay']
export type HistoricalArchiveCatalog = ApiSchemas['HistoricalArchiveCatalogResponse']
export type HistoricalArchiveSummary = ApiSchemas['HistoricalArchiveSummary']
export type HistoricalArchiveDetail = ApiSchemas['HistoricalArchiveDetailResponse']
