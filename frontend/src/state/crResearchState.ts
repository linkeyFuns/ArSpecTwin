import type {
  CRComparisonFailure,
  CRComparisonPlan,
  CRDraft,
  CRModelCatalog,
  CRResearchRequest,
  CRResearchResult,
  CRResearchState,
  CRScanFailure,
  CRScanPlan,
  CRScanPoint,
  CRSavedRun,
  CRSavedRunSummary,
  CRVerifyResponse,
} from '../types/crResearch.ts'
import {
  adjustDraftForModel,
  CR_DEFAULT_DRAFT,
  draftFromRequest,
  initialCRModelId,
  isResultStale,
  modelById,
  savedResultKey,
} from '../utils/crResearch.ts'

export function createInitialCRResearchState(): CRResearchState {
  return {
    catalog: null,
    catalog_status: 'idle',
    catalog_error: null,
    selected_model_id: '',
    draft: { ...CR_DEFAULT_DRAFT },
    result: null,
    request: null,
    status: 'idle',
    error: null,
    pending_request: null,
    result_stale: false,
    last_outcome: { kind: null, at: null, message: null },
    saved_runs: [],
    archive_status: 'idle',
    archive_error: null,
    archive_loaded_at: null,
    save_status: { status: 'idle', run_id: null, error: null, saved_at: null, result_key: null },
    archive_action: { kind: null, run_id: null, error: null },
    reproduction: { run_id: null, status: 'idle', error: null, verification: null, anomaly: null },
    comparison: {
      status: 'idle', error: null, plan: null, results: [], failures: [],
      pending_model_id: null, started_at: null, finished_at: null,
    },
    scan: {
      status: 'idle', error: null, axis: null, plan: null, points: [], failures: [],
      pending_value: null, started_at: null, finished_at: null,
    },
  }
}

function refreshStale(cr: CRResearchState, draft = cr.draft): CRResearchState {
  return { ...cr, result_stale: isResultStale(cr.result, draft) }
}

export type CRAction =
  | { type: 'CR_CATALOG_PENDING' }
  | { type: 'CR_CATALOG_LOADED'; catalog: CRModelCatalog }
  | { type: 'CR_CATALOG_FAILED'; error: string }
  | { type: 'CR_SELECT_MODEL'; model_id: string }
  | { type: 'CR_EDIT_DRAFT'; patch: Partial<CRDraft> }
  | { type: 'CR_LOAD_RESULT'; result: CRResearchResult; at: string }
  | { type: 'CR_RUN_STARTED'; request: CRResearchRequest; at: string }
  | { type: 'CR_RUN_SUCCEEDED'; result: CRResearchResult; request: CRResearchRequest; at: string }
  | { type: 'CR_RUN_FAILED'; error: string; at: string }
  | { type: 'CR_RUN_CANCELLED'; error: string; at: string }
  | { type: 'CR_ARCHIVE_PENDING' }
  | { type: 'CR_ARCHIVE_LOADED'; runs: CRSavedRunSummary[]; at: string }
  | { type: 'CR_ARCHIVE_FAILED'; error: string }
  | { type: 'CR_SAVE_STARTED'; result_key: string }
  | { type: 'CR_SAVE_SUCCEEDED'; run: CRSavedRunSummary; result: CRResearchResult; result_key: string; at: string }
  | { type: 'CR_SAVE_FAILED'; result_key: string; error: string }
  | { type: 'CR_LOAD_RUN_STARTED'; run_id: string }
  | { type: 'CR_LOAD_RUN_SUCCEEDED'; run: CRSavedRun; at: string }
  | { type: 'CR_LOAD_RUN_FAILED'; run_id: string; error: string }
  | { type: 'CR_LOAD_RUN_ABORTED' }
  | { type: 'CR_DELETE_RUN_STARTED'; run_id: string }
  | { type: 'CR_DELETE_RUN_SUCCEEDED'; run_id: string }
  | { type: 'CR_DELETE_RUN_FAILED'; run_id: string; error: string }
  | { type: 'CR_REPRODUCE_STARTED'; run_id: string }
  | { type: 'CR_REPRODUCE_SUCCEEDED'; run_id: string; verification: CRVerifyResponse; reproduced_at: string }
  | { type: 'CR_REPRODUCE_MISMATCH'; run_id: string; verification: CRVerifyResponse; error: string; recorded_at: string }
  | { type: 'CR_REPRODUCE_FAILED'; run_id: string; error: string }
  | { type: 'CR_REPRODUCE_CANCELLED'; run_id: string; error: string }
  | { type: 'CR_COMPARISON_STARTED'; plan: CRComparisonPlan; started_at: string }
  | { type: 'CR_COMPARISON_PROGRESS'; pending_model_id: string | null }
  | { type: 'CR_COMPARISON_RESULT'; result: CRResearchResult }
  | { type: 'CR_COMPARISON_FAILURE'; failure: CRComparisonFailure }
  | { type: 'CR_COMPARISON_FINISHED'; finished_at: string }
  | { type: 'CR_COMPARISON_INVALID'; error: string }
  | { type: 'CR_COMPARISON_CANCELLED'; error: string; finished_at: string }
  | { type: 'CR_COMPARISON_CLEAR' }
  | { type: 'CR_SCAN_STARTED'; plan: CRScanPlan; started_at: string }
  | { type: 'CR_SCAN_PROGRESS'; pending_value: number | null }
  | { type: 'CR_SCAN_POINT'; point: CRScanPoint }
  | { type: 'CR_SCAN_FAILURE'; failure: CRScanFailure }
  | { type: 'CR_SCAN_FINISHED'; finished_at: string }
  | { type: 'CR_SCAN_INVALID'; error: string }
  | { type: 'CR_SCAN_CANCELLED'; error: string; finished_at: string }
  | { type: 'CR_SCAN_CLEAR' }

function mergeArchivedRuns(previous: CRSavedRun[], incoming: CRSavedRunSummary[]): CRSavedRun[] {
  const oldById = new Map(previous.map((run) => [run.id, run]))
  return incoming.map((summary) => {
    const old = oldById.get(summary.id)
    if (
      old?.result
      && old.observation_identity === summary.observation_identity
      && old.result_content_sha256 === summary.result_content_sha256
    ) {
      return {
        ...summary,
        result: old.result,
        reproducedAt: old.reproducedAt,
        reproductionVerified: old.reproductionVerified,
        verification: old.verification,
      }
    }
    return { ...summary }
  })
}

export function crResearchReducer(cr: CRResearchState, action: CRAction): CRResearchState {
  switch (action.type) {
    case 'CR_CATALOG_PENDING':
      return { ...cr, catalog_status: 'loading', catalog_error: null }
    case 'CR_CATALOG_LOADED': {
      const currentId = cr.selected_model_id
      const modelId = modelById(action.catalog, currentId) ? currentId : initialCRModelId(action.catalog)
      const model = modelById(action.catalog, modelId)
      const draft = adjustDraftForModel({ ...cr.draft, model_id: modelId }, model)
      return refreshStale({
        ...cr,
        catalog: action.catalog,
        catalog_status: 'valid',
        catalog_error: null,
        selected_model_id: modelId,
        draft,
      })
    }
    case 'CR_CATALOG_FAILED':
      return { ...cr, catalog_status: 'failed', catalog_error: action.error }
    case 'CR_SELECT_MODEL': {
      const model = modelById(cr.catalog, action.model_id)
      if (!model) return cr
      const draft = adjustDraftForModel({ ...cr.draft, model_id: action.model_id }, model)
      return refreshStale({
        ...cr,
        selected_model_id: action.model_id,
        draft,
        error: cr.status === 'pending' ? cr.error : null,
      })
    }
    case 'CR_EDIT_DRAFT': {
      const draft = { ...cr.draft, ...action.patch }
      if (JSON.stringify(draft) === JSON.stringify(cr.draft)) return cr
      return refreshStale({ ...cr, draft }, draft)
    }
    case 'CR_RUN_STARTED':
      return refreshStale({
        ...cr,
        pending_request: action.request,
        status: 'pending',
        error: null,
        last_outcome: { kind: null, at: action.at, message: null },
      })
    case 'CR_RUN_SUCCEEDED':
      return {
        ...cr,
        result: action.result,
        request: action.request,
        result_stale: isResultStale(action.result, cr.draft),
        pending_request: null,
        status: 'valid',
        error: null,
        last_outcome: { kind: 'succeeded', at: action.at, message: null },
        save_status: { status: 'idle', run_id: null, error: null, saved_at: null, result_key: null },
      }
    case 'CR_LOAD_RESULT': {
      const draft = draftFromRequest(action.result.input)
      return {
        ...cr,
        selected_model_id: action.result.input.model_id,
        draft,
        result: action.result,
        request: action.result.input,
        result_stale: false,
        status: 'valid',
        error: null,
        pending_request: null,
        last_outcome: { kind: 'succeeded', at: action.at, message: null },
        save_status: { status: 'idle', run_id: null, error: null, saved_at: null, result_key: null },
        archive_action: { kind: null, run_id: null, error: null },
      }
    }
    case 'CR_RUN_FAILED':
      return refreshStale({
        ...cr,
        pending_request: null,
        status: 'failed',
        error: action.error,
        last_outcome: { kind: 'failed', at: action.at, message: action.error },
      })
    case 'CR_RUN_CANCELLED':
      return refreshStale({
        ...cr,
        pending_request: null,
        status: 'cancelled',
        error: action.error,
        last_outcome: { kind: 'cancelled', at: action.at, message: action.error },
      })
    case 'CR_ARCHIVE_PENDING':
      return { ...cr, archive_status: 'loading', archive_error: null }
    case 'CR_ARCHIVE_LOADED':
      return {
        ...cr,
        saved_runs: mergeArchivedRuns(cr.saved_runs, action.runs),
        archive_status: 'valid',
        archive_error: null,
        archive_loaded_at: action.at,
      }
    case 'CR_ARCHIVE_FAILED':
      return { ...cr, archive_status: 'failed', archive_error: action.error }
    case 'CR_SAVE_STARTED':
      return {
        ...cr,
        save_status: {
          status: 'saving', run_id: null, error: null, saved_at: null, result_key: action.result_key,
        },
      }
    case 'CR_SAVE_SUCCEEDED': {
      const existing = cr.saved_runs.find((run) => run.id === action.run.id)
      const archived: CRSavedRun = {
        ...existing,
        ...action.run,
        result: action.result,
      }
      const rest = cr.saved_runs.filter((run) => run.id !== action.run.id)
      const currentKey = savedResultKey(cr.result)
      return {
        ...cr,
        saved_runs: [archived, ...rest],
        save_status: currentKey === action.result_key
          ? { status: 'saved', run_id: action.run.id, error: null, saved_at: action.at, result_key: action.result_key }
          : cr.save_status,
      }
    }
    case 'CR_SAVE_FAILED': {
      const currentKey = savedResultKey(cr.result)
      if (currentKey === action.result_key) {
        return {
          ...cr,
          save_status: {
            status: 'failed', run_id: null, error: action.error, saved_at: null, result_key: action.result_key,
          },
        }
      }
      // Late failure for an older result never pollutes the newer result's save/archive status.
      return cr
    }
    case 'CR_LOAD_RUN_STARTED':
      return {
        ...cr,
        archive_action: { kind: 'loading', run_id: action.run_id, error: null },
        pending_request: null,
      }
    case 'CR_LOAD_RUN_SUCCEEDED': {
      const loaded = action.run
      if (!loaded.result) return cr
      const draft = draftFromRequest(loaded.input)
      const rest = cr.saved_runs.filter((run) => run.id !== loaded.id)
      return {
        ...cr,
        selected_model_id: loaded.input.model_id,
        draft,
        result: loaded.result,
        request: loaded.input,
        result_stale: false,
        status: 'valid',
        error: null,
        pending_request: null,
        last_outcome: { kind: 'succeeded', at: action.at, message: null },
        saved_runs: [loaded, ...rest],
        save_status: {
          status: 'saved', run_id: loaded.id, error: null, saved_at: loaded.savedAt,
          result_key: savedResultKey(loaded.result ?? null),
        },
        archive_action: { kind: null, run_id: null, error: null },
      }
    }
    case 'CR_LOAD_RUN_FAILED':
      return {
        ...cr,
        archive_action: { kind: null, run_id: action.run_id, error: action.error },
      }
    case 'CR_LOAD_RUN_ABORTED':
      if (cr.archive_action.kind !== 'loading') return cr
      return {
        ...cr,
        archive_action: { kind: null, run_id: null, error: null },
      }
    case 'CR_DELETE_RUN_STARTED':
      return {
        ...cr,
        archive_action: { kind: 'deleting', run_id: action.run_id, error: null },
      }
    case 'CR_DELETE_RUN_SUCCEEDED':
      return {
        ...cr,
        saved_runs: cr.saved_runs.filter((run) => run.id !== action.run_id),
        archive_action: { kind: null, run_id: null, error: null },
        save_status: cr.save_status.run_id === action.run_id
          ? { status: 'idle', run_id: null, error: null, saved_at: null, result_key: null }
          : cr.save_status,
        reproduction: cr.reproduction.run_id === action.run_id
          ? { run_id: null, status: 'idle', error: null, verification: null, anomaly: cr.reproduction.anomaly }
          : cr.reproduction,
      }
    case 'CR_DELETE_RUN_FAILED':
      return {
        ...cr,
        archive_action: { kind: null, run_id: action.run_id, error: action.error },
      }
    case 'CR_REPRODUCE_STARTED':
      return {
        ...cr,
        reproduction: {
          run_id: action.run_id,
          status: 'pending',
          error: null,
          verification: cr.reproduction.verification,
          anomaly: cr.reproduction.anomaly,
        },
      }
    case 'CR_REPRODUCE_SUCCEEDED':
      return {
        ...cr,
        reproduction: {
          run_id: action.run_id,
          status: 'valid',
          error: null,
          verification: action.verification,
          anomaly: cr.reproduction.anomaly,
        },
        saved_runs: cr.saved_runs.map((run) => (run.id === action.run_id
          ? {
            ...run,
            reproducedAt: action.reproduced_at,
            reproductionVerified: true,
            verification: action.verification,
          }
          : run)),
      }
    case 'CR_REPRODUCE_MISMATCH':
      return {
        ...cr,
        reproduction: {
          run_id: action.run_id,
          status: 'failed',
          error: action.error,
          verification: action.verification,
          anomaly: {
            run_id: action.run_id,
            recordedAt: action.recorded_at,
            verification: action.verification,
          },
        },
      }
    case 'CR_REPRODUCE_FAILED':
      return {
        ...cr,
        reproduction: {
          ...cr.reproduction,
          run_id: action.run_id,
          status: 'failed',
          error: action.error,
        },
      }
    case 'CR_REPRODUCE_CANCELLED':
      return {
        ...cr,
        reproduction: {
          ...cr.reproduction,
          run_id: action.run_id,
          status: 'cancelled',
          error: action.error,
        },
      }
    case 'CR_COMPARISON_STARTED':
      return {
        ...cr,
        comparison: {
          status: 'pending',
          error: null,
          plan: action.plan,
          results: [],
          failures: [],
          pending_model_id: action.plan.models[0]?.model_id ?? null,
          started_at: action.started_at,
          finished_at: null,
        },
      }
    case 'CR_COMPARISON_PROGRESS':
      return {
        ...cr,
        comparison: { ...cr.comparison, pending_model_id: action.pending_model_id },
      }
    case 'CR_COMPARISON_RESULT':
      return {
        ...cr,
        comparison: {
          ...cr.comparison,
          results: [...cr.comparison.results, action.result],
          pending_model_id: null,
        },
      }
    case 'CR_COMPARISON_FAILURE':
      return {
        ...cr,
        comparison: {
          ...cr.comparison,
          failures: [...cr.comparison.failures, action.failure],
          pending_model_id: null,
        },
      }
    case 'CR_COMPARISON_FINISHED': {
      const failures = cr.comparison.failures
      const error = failures.length > 0
        ? `对照存在 ${failures.length} 个失败模型：${failures.map((item) => `${item.model_id}（${item.error}）`).join('；')}`
        : null
      return {
        ...cr,
        comparison: {
          ...cr.comparison,
          status: failures.length > 0 ? 'failed' : 'valid',
          error,
          pending_model_id: null,
          finished_at: action.finished_at,
        },
      }
    }
    case 'CR_COMPARISON_INVALID':
      return {
        ...cr,
        comparison: { ...cr.comparison, status: 'failed', error: action.error, pending_model_id: null },
      }
    case 'CR_COMPARISON_CANCELLED':
      return {
        ...cr,
        comparison: {
          ...cr.comparison,
          status: 'cancelled',
          error: action.error,
          pending_model_id: null,
          finished_at: action.finished_at,
        },
      }
    case 'CR_COMPARISON_CLEAR':
      return {
        ...cr,
        comparison: {
          status: 'idle', error: null, plan: null, results: [], failures: [],
          pending_model_id: null, started_at: null, finished_at: null,
        },
      }
    case 'CR_SCAN_STARTED':
      return {
        ...cr,
        scan: {
          status: 'pending',
          error: null,
          axis: action.plan.axis,
          plan: action.plan,
          points: [],
          failures: [],
          pending_value: action.plan.values[0] ?? null,
          started_at: action.started_at,
          finished_at: null,
        },
      }
    case 'CR_SCAN_PROGRESS':
      return {
        ...cr,
        scan: { ...cr.scan, pending_value: action.pending_value },
      }
    case 'CR_SCAN_POINT':
      return {
        ...cr,
        scan: {
          ...cr.scan,
          points: [...cr.scan.points, action.point],
          pending_value: null,
        },
      }
    case 'CR_SCAN_FAILURE':
      return {
        ...cr,
        scan: {
          ...cr.scan,
          failures: [...cr.scan.failures, action.failure],
          pending_value: null,
        },
      }
    case 'CR_SCAN_FINISHED': {
      const failures = cr.scan.failures
      const error = failures.length > 0
        ? `扫描存在 ${failures.length} 个失败点：${failures.map((item) => `${item.value}（${item.error}）`).join('；')}`
        : null
      return {
        ...cr,
        scan: {
          ...cr.scan,
          status: failures.length > 0 ? 'failed' : 'valid',
          error,
          pending_value: null,
          finished_at: action.finished_at,
        },
      }
    }
    case 'CR_SCAN_INVALID':
      return {
        ...cr,
        scan: {
          status: 'failed', error: action.error, axis: null, plan: null, points: [], failures: [],
          pending_value: null, started_at: null, finished_at: null,
        },
      }
    case 'CR_SCAN_CANCELLED':
      return {
        ...cr,
        scan: {
          ...cr.scan,
          status: 'cancelled',
          error: action.error,
          pending_value: null,
          finished_at: action.finished_at,
        },
      }
    case 'CR_SCAN_CLEAR':
      return {
        ...cr,
        scan: {
          status: 'idle', error: null, axis: null, plan: null, points: [], failures: [],
          pending_value: null, started_at: null, finished_at: null,
        },
      }
  }
}
