import { coupledCrApi } from '../api/services/coupledCr.ts'
import type { RequestOptions } from '../api/client.ts'
import type { CRArchiveDetail, CRArchiveSaveResponse, CRVerifyResponse } from '../types/crResearch.ts'
import type {
  CRArchiveSummary,
  CRDraft,
  CRModelCatalog,
  CRNormalizedRequest,
  CRResearchRequest,
  CRResearchResult,
  CRResearchState,
  CRScanAxis,
  CRScanPoint,
  CRSavedRun,
  CRSavedRunSummary,
} from '../types/crResearch.ts'
import type { CRAction } from '../state/crResearchState.ts'
import {
  archiveSummaryToSavedRun,
  modelById,
  normalizeRequest,
  savedResultKey,
  validateCRDraft,
} from '../utils/crResearch.ts'
import {
  buildComparisonPlan,
  buildScanPlan,
  resultPlanIssues,
} from '../utils/crWorkflow.ts'

export interface CRResearchController {
  loadCRCatalog: (force?: boolean) => Promise<CRModelCatalog | null>
  loadCRRuns: (force?: boolean) => Promise<CRSavedRunSummary[] | null>
  selectCRModel: (modelId: string) => void
  editCRDraft: (patch: Partial<CRDraft>) => void
  runCRResearch: (requestOverride?: CRResearchRequest) => Promise<CRResearchResult | null>
  cancelCRResearch: () => void
  saveCurrentCRRun: () => Promise<CRSavedRun | null>
  loadSavedCRRun: (id: string) => Promise<CRSavedRun | null>
  loadCRResult: (result: CRResearchResult) => void
  reproduceSavedCRRun: (id: string) => Promise<CRVerifyResponse | null>
  cancelCRReproduction: () => void
  deleteSavedCRRun: (id: string) => Promise<boolean>
  runCRComparison: (modelIds?: string[]) => Promise<CRResearchResult[] | null>
  cancelCRComparison: () => void
  runCRScan: (axis: CRScanAxis, values: number[]) => Promise<CRScanPoint[] | null>
  cancelCRScan: () => void
}

function errorMessage(err: unknown): string {
  return err instanceof Error ? err.message : String(err)
}

function nowIso(): string {
  return new Date().toISOString()
}

function summaryMismatch(summary: CRArchiveSummary, result: CRResearchResult): string | null {
  if (summary.observation_identity !== result.observation_identity) return '归档摘要观测身份与当前结果不一致'
  if (summary.dataset_sha256 !== result.dataset_sha256) return '归档摘要数据集哈希与当前结果不一致'
  if (summary.model_id !== result.model_id) return '归档摘要模型标识与当前结果不一致'
  return null
}

function verificationErrorMessage(verification: CRVerifyResponse): string {
  const parts: string[] = []
  parts.push(`身份一致性：${verification.identity_matched ? '一致' : '不一致'}`)
  parts.push(`数值输出一致性：${verification.numerical_matched ? '一致' : '不一致'}`)
  parts.push(`质量/证据一致性：${verification.quality_matched ? '一致' : '不一致'}`)
  parts.push(`来源/解析模式一致性：${verification.provenance_matched ? '一致' : '不一致'}`)
  const fields: string[] = []
  if (verification.identity_mismatches.length > 0) fields.push(`身份[${verification.identity_mismatches.join(', ')}]`)
  if (verification.numerical_mismatches.length > 0) fields.push(`数值[${verification.numerical_mismatches.join(', ')}]`)
  if (verification.quality_mismatches.length > 0) fields.push(`质量[${verification.quality_mismatches.join(', ')}]`)
  if (verification.provenance_mismatches.length > 0) fields.push(`来源[${verification.provenance_mismatches.join(', ')}]`)
  return `复算未通过：${parts.join('；')}${fields.length > 0 ? `；不一致字段：${fields.join('；')}` : ''}。原保存结果与摘要未被修改，异常记录独立保留。`
}

export function createCRResearchController(
  getCR: () => CRResearchState,
  dispatch: (action: CRAction) => void,
  opts: RequestOptions = {},
): CRResearchController {
  let crCatalogReqSeq = 0
  let crArchiveReqSeq = 0
  let crResearchReqSeq = 0
  let crComparisonReqSeq = 0
  let crScanReqSeq = 0
  let crReproduceReqSeq = 0
  let crLoadRunReqSeq = 0
  let crDeleteReqSeq = 0
  let crResearchAbort: AbortController | null = null
  let crComparisonAbort: AbortController | null = null
  let crScanAbort: AbortController | null = null
  let crReproduceAbort: AbortController | null = null
  let crLoadRunAbort: AbortController | null = null
  let crCatalogPromise: Promise<CRModelCatalog | null> | null = null
  let crArchivePromise: Promise<CRSavedRunSummary[] | null> | null = null
  const crSaveInFlight = new Map<string, Promise<CRSavedRun | null>>()

  const abortPendingResearchWait = (reason: string) => {
    if (getCR().status !== 'pending') return
    crResearchReqSeq += 1
    crResearchAbort?.abort()
    crResearchAbort = null
    dispatch({ type: 'CR_RUN_CANCELLED', error: reason, at: nowIso() })
  }

  const loadCRCatalog = async (force = false) => {
    const current = getCR()
    if (!force && current.catalog && current.catalog_status === 'valid') return current.catalog
    if (crCatalogPromise) return crCatalogPromise
    const reqId = ++crCatalogReqSeq
    dispatch({ type: 'CR_CATALOG_PENDING' })
    const pending = coupledCrApi.listModels(opts)
      .then((catalog) => {
        if (reqId !== crCatalogReqSeq) return null
        dispatch({ type: 'CR_CATALOG_LOADED', catalog })
        return catalog
      })
      .catch((err) => {
        if (reqId === crCatalogReqSeq) dispatch({ type: 'CR_CATALOG_FAILED', error: errorMessage(err) })
        return null
      })
      .finally(() => {
        crCatalogPromise = null
      })
    crCatalogPromise = pending
    return pending
  }

  const loadCRRuns = async (force = false) => {
    const current = getCR()
    if (!force && current.archive_status === 'valid') return current.saved_runs
    if (crArchivePromise) return crArchivePromise
    const reqId = ++crArchiveReqSeq
    dispatch({ type: 'CR_ARCHIVE_PENDING' })
    const pending = coupledCrApi.listResearchRuns(opts)
      .then((response) => {
        if (reqId !== crArchiveReqSeq) return null
        const runs = response.runs.map(archiveSummaryToSavedRun)
        dispatch({ type: 'CR_ARCHIVE_LOADED', runs, at: nowIso() })
        return runs
      })
      .catch((err) => {
        if (reqId === crArchiveReqSeq) dispatch({ type: 'CR_ARCHIVE_FAILED', error: errorMessage(err) })
        return null
      })
      .finally(() => {
        crArchivePromise = null
      })
    crArchivePromise = pending
    return pending
  }

  const abortPendingArchiveLoad = () => {
    if (crLoadRunAbort || getCR().archive_action.kind === 'loading') {
      crLoadRunReqSeq += 1
      crLoadRunAbort?.abort()
      crLoadRunAbort = null
      dispatch({ type: 'CR_LOAD_RUN_ABORTED' })
    }
  }

  const selectCRModel = (modelId: string) => {
    abortPendingArchiveLoad()
    dispatch({ type: 'CR_SELECT_MODEL', model_id: modelId })
  }
  const editCRDraft = (patch: Partial<CRDraft>) => {
    abortPendingArchiveLoad()
    dispatch({ type: 'CR_EDIT_DRAFT', patch })
  }

  const runCRResearch = async (requestOverride?: CRResearchRequest) => {
    const cr = getCR()
    let request: CRResearchRequest | null = requestOverride ?? null
    if (!request) {
      const validation = validateCRDraft(cr.draft, modelById(cr.catalog, cr.selected_model_id))
      if (!validation.valid || !validation.request) {
        dispatch({
          type: 'CR_RUN_FAILED',
          error: validation.issues.map((issue) => issue.message).join(' ') || '当前参数不满足模型约束。',
          at: nowIso(),
        })
        return null
      }
      request = validation.request
    }
    const normalized = normalizeRequest(structuredClone(request))
    abortPendingArchiveLoad()
    const reqId = ++crResearchReqSeq
    crLoadRunReqSeq += 1
    crLoadRunAbort?.abort()
    crLoadRunAbort = null
    crResearchAbort?.abort()
    const abort = new AbortController()
    crResearchAbort = abort
    dispatch({ type: 'CR_RUN_STARTED', request: normalized, at: nowIso() })
    try {
      const result = await coupledCrApi.research(normalized, { ...opts, signal: abort.signal })
      if (reqId !== crResearchReqSeq || abort.signal.aborted) return null
      const issues = resultPlanIssues(normalized, result, modelById(cr.catalog, normalized.model_id))
      if (issues.length > 0) {
        dispatch({ type: 'CR_RUN_FAILED', error: `后端返回结果与请求不一致：${issues.join('；')}`, at: nowIso() })
        return null
      }
      dispatch({ type: 'CR_RUN_SUCCEEDED', result, request: normalized, at: nowIso() })
      return result
    } catch (err) {
      if (reqId !== crResearchReqSeq || abort.signal.aborted) return null
      dispatch({ type: 'CR_RUN_FAILED', error: errorMessage(err), at: nowIso() })
      return null
    } finally {
      if (crResearchAbort === abort) crResearchAbort = null
    }
  }

  const cancelCRResearch = () => {
    const wasPending = getCR().status === 'pending'
    crResearchReqSeq += 1
    crResearchAbort?.abort()
    crResearchAbort = null
    if (wasPending) {
      dispatch({
        type: 'CR_RUN_CANCELLED',
        error: '已停止浏览器等待本次理论光谱计算；服务器端已开始的求解可能继续运行，前端不宣称任务已取消。',
        at: nowIso(),
      })
    }
  }

  const saveCurrentCRRun = async () => {
    const cr = getCR()
    const result = cr.result
    if (!result) return null
    const key = savedResultKey(result)
    if (!key) return null
    const existing = crSaveInFlight.get(key)
    if (existing) return existing
    dispatch({ type: 'CR_SAVE_STARTED', result_key: key })
    const pending = (async () => {
      try {
        const response: CRArchiveSaveResponse = await coupledCrApi.saveResearchRun({ result }, opts)
        const mismatch = summaryMismatch(response, result)
        if (mismatch) {
          dispatch({ type: 'CR_SAVE_FAILED', result_key: key, error: mismatch })
          return null
        }
        const summary = archiveSummaryToSavedRun(response)
        dispatch({ type: 'CR_SAVE_SUCCEEDED', run: summary, result, result_key: key, at: nowIso() })
        return { ...summary, result }
      } catch (err) {
        dispatch({ type: 'CR_SAVE_FAILED', result_key: key, error: errorMessage(err) })
        return null
      } finally {
        crSaveInFlight.delete(key)
      }
    })()
    crSaveInFlight.set(key, pending)
    return pending
  }

  const loadSavedCRRun = async (id: string) => {
    if (!getCR().saved_runs.some((run) => run.id === id)) return null
    abortPendingResearchWait('已停止浏览器等待之前的理论光谱计算，准备加载归档结果。')
    const reqId = ++crLoadRunReqSeq
    crLoadRunAbort?.abort()
    const abort = new AbortController()
    crLoadRunAbort = abort
    dispatch({ type: 'CR_LOAD_RUN_STARTED', run_id: id })
    try {
      const detail: CRArchiveDetail = await coupledCrApi.getResearchRun(id, { ...opts, signal: abort.signal })
      if (reqId !== crLoadRunReqSeq || abort.signal.aborted) return null
      const summary = archiveSummaryToSavedRun(detail.summary)
      const mismatch = summaryMismatch(detail.summary, detail.result)
      if (mismatch) {
        dispatch({ type: 'CR_LOAD_RUN_FAILED', run_id: id, error: `归档详情完整性失败：${mismatch}` })
        return null
      }
      if (detail.result.observation_identity !== summary.observation_identity) {
        dispatch({ type: 'CR_LOAD_RUN_FAILED', run_id: id, error: '归档详情观测身份不一致' })
        return null
      }
      const existing = getCR().saved_runs.find((run) => run.id === id)
      const run: CRSavedRun = {
        ...existing,
        ...summary,
        result: detail.result,
      }
      dispatch({ type: 'CR_LOAD_RUN_SUCCEEDED', run, at: nowIso() })
      return run
    } catch (err) {
      if (reqId !== crLoadRunReqSeq || abort.signal.aborted) return null
      dispatch({ type: 'CR_LOAD_RUN_FAILED', run_id: id, error: errorMessage(err) })
      return null
    } finally {
      if (crLoadRunAbort === abort) crLoadRunAbort = null
    }
  }

  const loadCRResult = (result: CRResearchResult) => {
    abortPendingArchiveLoad()
    abortPendingResearchWait('已停止浏览器等待之前的理论光谱计算，准备载入对照/扫描结果。')
    dispatch({ type: 'CR_LOAD_RESULT', result, at: nowIso() })
  }

  const reproduceSavedCRRun = async (id: string) => {
    const run = getCR().saved_runs.find((item) => item.id === id)
    if (!run) return null
    const reqId = ++crReproduceReqSeq
    crReproduceAbort?.abort()
    const abort = new AbortController()
    crReproduceAbort = abort
    dispatch({ type: 'CR_REPRODUCE_STARTED', run_id: id })
    try {
      const verification = await coupledCrApi.verifyResearchRun(id, { ...opts, signal: abort.signal })
      if (reqId !== crReproduceReqSeq || abort.signal.aborted) return null
      if (verification.verified) {
        dispatch({
          type: 'CR_REPRODUCE_SUCCEEDED',
          run_id: id,
          verification,
          reproduced_at: nowIso(),
        })
        return verification
      }
      dispatch({
        type: 'CR_REPRODUCE_MISMATCH',
        run_id: id,
        verification,
        error: verificationErrorMessage(verification),
        recorded_at: nowIso(),
      })
      return null
    } catch (err) {
      if (reqId !== crReproduceReqSeq || abort.signal.aborted) return null
      dispatch({ type: 'CR_REPRODUCE_FAILED', run_id: id, error: errorMessage(err) })
      return null
    } finally {
      if (crReproduceAbort === abort) crReproduceAbort = null
    }
  }

  const cancelCRReproduction = () => {
    const reproduction = getCR().reproduction
    crReproduceReqSeq += 1
    crReproduceAbort?.abort()
    crReproduceAbort = null
    if (reproduction.status === 'pending' && reproduction.run_id) {
      dispatch({
        type: 'CR_REPRODUCE_CANCELLED',
        run_id: reproduction.run_id,
        error: '已停止浏览器等待本次复算；服务器端已开始的求解可能继续运行，前端不宣称任务已取消。',
      })
    }
  }

  const deleteSavedCRRun = async (id: string) => {
    if (!getCR().saved_runs.some((run) => run.id === id)) return false
    const reqId = ++crDeleteReqSeq
    dispatch({ type: 'CR_DELETE_RUN_STARTED', run_id: id })
    try {
      await coupledCrApi.deleteResearchRun(id, opts)
      if (reqId !== crDeleteReqSeq) return false
      dispatch({ type: 'CR_DELETE_RUN_SUCCEEDED', run_id: id })
      return true
    } catch (err) {
      if (reqId === crDeleteReqSeq) dispatch({ type: 'CR_DELETE_RUN_FAILED', run_id: id, error: errorMessage(err) })
      return false
    }
  }

  const runCRComparison = async (modelIds?: string[]) => {
    const cr = getCR()
    const ids = modelIds && modelIds.length > 0
      ? modelIds
      : (cr.comparison.plan?.models.map((item) => item.model_id) ?? [])
    const evaluation = buildComparisonPlan(cr.catalog, cr.draft, ids)
    if (!evaluation.valid || !evaluation.plan) {
      dispatch({
        type: 'CR_COMPARISON_INVALID',
        error: `所选模型与当前工况不兼容或不可同工况比较（未启动任何计算）：${evaluation.issues.join('；')}`,
      })
      return null
    }
    const plan = evaluation.plan
    const reqId = ++crComparisonReqSeq
    crComparisonAbort?.abort()
    const abort = new AbortController()
    crComparisonAbort = abort
    dispatch({ type: 'CR_COMPARISON_STARTED', plan, started_at: nowIso() })
    const results: CRResearchResult[] = []
    let failureCount = 0
    try {
      for (const item of plan.models) {
        if (reqId !== crComparisonReqSeq || abort.signal.aborted) return null
        dispatch({ type: 'CR_COMPARISON_PROGRESS', pending_model_id: item.model_id })
        try {
          const result = await coupledCrApi.research(item.request, { ...opts, signal: abort.signal })
          if (reqId !== crComparisonReqSeq || abort.signal.aborted) return null
          const issues = resultPlanIssues(item.request, result, modelById(cr.catalog, item.model_id))
          if (issues.length > 0) throw new Error(`结果一致性失败：${issues.join('；')}`)
          results.push(result)
          dispatch({ type: 'CR_COMPARISON_RESULT', result })
        } catch (err) {
          if (reqId !== crComparisonReqSeq || abort.signal.aborted) return null
          failureCount += 1
          dispatch({
            type: 'CR_COMPARISON_FAILURE',
            failure: { model_id: item.model_id, error: errorMessage(err) },
          })
        }
      }
      if (reqId !== crComparisonReqSeq || abort.signal.aborted) return null
      dispatch({ type: 'CR_COMPARISON_FINISHED', finished_at: nowIso() })
      return failureCount === 0 ? results : null
    } finally {
      if (crComparisonAbort === abort) crComparisonAbort = null
    }
  }

  const cancelCRComparison = () => {
    const wasPending = getCR().comparison.status === 'pending'
    crComparisonReqSeq += 1
    crComparisonAbort?.abort()
    crComparisonAbort = null
    if (wasPending) {
      dispatch({
        type: 'CR_COMPARISON_CANCELLED',
        error: '已停止浏览器等待模型对照；已完成模型结果已保留，当前模型服务器端求解可能继续，其余模型未提交。',
        finished_at: nowIso(),
      })
    }
  }

  const runCRScan = async (axis: CRScanAxis, values: number[]) => {
    const cr = getCR()
    const model = modelById(cr.catalog, cr.selected_model_id)
    const evaluation = buildScanPlan(cr.draft, model, axis, values)
    if (!evaluation.valid || !evaluation.plan) {
      dispatch({
        type: 'CR_SCAN_INVALID',
        error: `扫描计划不满足模型约束（未启动任何扫描）：${evaluation.issues.join('；')}`,
      })
      return null
    }
    const plan = evaluation.plan
    const reqId = ++crScanReqSeq
    crScanAbort?.abort()
    const abort = new AbortController()
    crScanAbort = abort
    dispatch({ type: 'CR_SCAN_STARTED', plan, started_at: nowIso() })
    const points: CRScanPoint[] = []
    let failureCount = 0
    try {
      for (let index = 0; index < plan.requests.length; index += 1) {
        if (reqId !== crScanReqSeq || abort.signal.aborted) return null
        const value = plan.values[index]
        const request: CRNormalizedRequest = plan.requests[index]
        dispatch({ type: 'CR_SCAN_PROGRESS', pending_value: value })
        try {
          const result = await coupledCrApi.research(request, { ...opts, signal: abort.signal })
          if (reqId !== crScanReqSeq || abort.signal.aborted) return null
          const issues = resultPlanIssues(request, result, model)
          if (plan.axis === 'te_eV' && result.input.te_eV !== value) {
            issues.push(`结果 Te=${result.input.te_eV} 与计划扫描值 ${value} 不一致`)
          }
          if (plan.axis === 'ne_m3' && result.input.ne_m3 !== value) {
            issues.push(`结果 ne=${result.input.ne_m3} 与计划扫描值 ${value} 不一致`)
          }
          if ((request.mode === 'fixed_ne' || request.mode === 'specified_state') && request.ne_m3 !== null) {
            const expectedNe = request.ne_m3
            const relative = Math.abs(result.ne_m3 - expectedNe) / Math.max(1, Math.abs(expectedNe))
            if (!(relative <= 1e-12)) issues.push('固定电子密度求解返回的 ne_m3 与请求不一致')
          }
          if (issues.length > 0) throw new Error(`结果一致性失败：${issues.join('；')}`)
          const point: CRScanPoint = {
            value,
            te_eV: result.input.te_eV ?? request.te_eV,
            ne_m3: result.ne_m3,
            request,
            result,
          }
          points.push(point)
          dispatch({ type: 'CR_SCAN_POINT', point })
        } catch (err) {
          if (reqId !== crScanReqSeq || abort.signal.aborted) return null
          failureCount += 1
          dispatch({
            type: 'CR_SCAN_FAILURE',
            failure: { value, request, error: errorMessage(err) },
          })
        }
      }
      if (reqId !== crScanReqSeq || abort.signal.aborted) return null
      dispatch({ type: 'CR_SCAN_FINISHED', finished_at: nowIso() })
      return failureCount === 0 ? points : null
    } finally {
      if (crScanAbort === abort) crScanAbort = null
    }
  }

  const cancelCRScan = () => {
    const wasPending = getCR().scan.status === 'pending'
    crScanReqSeq += 1
    crScanAbort?.abort()
    crScanAbort = null
    if (wasPending) {
      dispatch({
        type: 'CR_SCAN_CANCELLED',
        error: '已停止浏览器等待参数扫描；已完成扫描点已保留，当前点服务器端求解可能继续，其余扫描点未提交。',
        finished_at: nowIso(),
      })
    }
  }

  return {
    loadCRCatalog,
    loadCRRuns,
    selectCRModel,
    editCRDraft,
    runCRResearch,
    cancelCRResearch,
    saveCurrentCRRun,
    loadSavedCRRun,
    loadCRResult,
    reproduceSavedCRRun,
    cancelCRReproduction,
    deleteSavedCRRun,
    runCRComparison,
    cancelCRComparison,
    runCRScan,
    cancelCRScan,
  }
}
