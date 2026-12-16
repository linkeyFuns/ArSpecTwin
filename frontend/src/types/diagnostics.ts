import type { ApiSchemas } from './api.generated'

export type LineFitRequest = ApiSchemas['LineFitRequest']
export type LineFitResponse = ApiSchemas['LineFitResponse']
export type LineFitAttempt = LineFitResponse['attempts'][number]
export type DiagnosticsStatus = ApiSchemas['DiagnosticsStatusResponse']
export type SyntheticStudyResult = ApiSchemas['SyntheticDiagnosticStudyResponse']
export type LineIdentificationResult = ApiSchemas['LineIdentificationResponse']
