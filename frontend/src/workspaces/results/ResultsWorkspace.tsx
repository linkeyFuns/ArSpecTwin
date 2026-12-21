import { useEffect, useRef, useState, type FormEvent } from 'react'
import { experimentApi } from '../../api/services/experiment.ts'
import { simulationApi } from '../../api/services/simulation.ts'
import { useWorkbench } from '../../hooks/useWorkbench.ts'
import { Field } from '../../components/forms/Field.tsx'
import { ErrorAlert, InfoBadge, MetricCard } from '../../components/shared/StatusBanner.tsx'
import type { ApiResponse } from '../../api/generated/api.generated.ts'
import { shortDigest } from '../../utils/format.ts'
import { ResearchWorkflowPanel } from './ResearchWorkflowPanel.tsx'

type ResultsTab = 'runs' | 'history' | 'intake' | 'research-workflow'
type ArchivedDetail = Awaited<ReturnType<typeof simulationApi.getArchivedConfiguration>>

const RUN_LABELS: Record<string, string> = {
  source: '物理源谱',
  observation: '虚拟观测',
  analysis: '光谱分析',
  broadband: '宽波段辐射',
  sweep: '参数扫描',
}

const ARCHIVE_CATEGORY_LABELS: Record<string, string> = {
  m1_historical: '历史反演与可辨识性归档',
  m2_historical: '历史动力学与速率覆盖归档',
  broadband_historical: '历史宽波段/真空核验归档',
  experiment_readiness: '实验标定与硬件就绪归档',
  architecture_audit: '架构合规报告归档',
  other_report: '其他本地研究归档',
}

export function ResultsWorkspace({ onOpenSimulation }: { onOpenSimulation: () => void }) {
  const [tab, setTab] = useState<ResultsTab>('runs')
  const { state, controller } = useWorkbench()
  const { scientificModel, observation, runs } = state

  const [replayRunId, setReplayRunId] = useState('')
  const [replayKind, setReplayKind] = useState<'spectrum' | 'sweep'>('spectrum')

  const [manifestPath, setManifestPath] = useState('data/calibration/intake.yaml')
  const [dataRoot, setDataRoot] = useState('data/calibration')
  const [intakeReport, setIntakeReport] = useState<ApiResponse<'POST /api/experiment/inspect-intake'> | null>(null)
  const [intakeError, setIntakeError] = useState<string | null>(null)
  const [intakePending, setIntakePending] = useState(false)
  const [archiveDetail, setArchiveDetail] = useState<{ runId: string; config: ArchivedDetail } | null>(null)
  const [archiveDetailError, setArchiveDetailError] = useState<string | null>(null)
  const [archiveDetailPending, setArchiveDetailPending] = useState(false)
  const archiveDetailSeq = useRef(0)

  useEffect(() => {
    void controller.refreshRunsAndHistory()
  }, [controller])

  const inspectArchiveDetail = async (runId: string) => {
    const seq = ++archiveDetailSeq.current
    setArchiveDetailPending(true)
    setArchiveDetailError(null)
    try {
      const config = await simulationApi.getArchivedConfiguration(runId)
      if (seq !== archiveDetailSeq.current) return
      setArchiveDetail({ runId, config })
    } catch (err) {
      if (seq !== archiveDetailSeq.current) return
      setArchiveDetail(null)
      setArchiveDetailError(err instanceof Error ? err.message : String(err))
    } finally {
      if (seq === archiveDetailSeq.current) setArchiveDetailPending(false)
    }
  }

  const handleReplay = async (event: FormEvent) => {
    event.preventDefault()
    if (!replayRunId.trim()) return
    await controller.replayRun(replayRunId.trim(), replayKind)
  }

  const handleInspectIntake = async () => {
    setIntakePending(true)
    setIntakeError(null)
    try {
      const res = await experimentApi.inspectIntake({
        manifest_path: manifestPath,
        data_root: dataRoot,
      })
      setIntakeReport(res)
    } catch (err) {
      setIntakeError(err instanceof Error ? err.message : String(err))
    } finally {
      setIntakePending(false)
    }
  }

  return (
    <div className="space-y-5">
      <nav aria-label="数据与结果任务" className="flex flex-wrap gap-2">
        {[
          { id: 'runs' as const, label: '运行归档与确定性重放' },
          { id: 'history' as const, label: '历史科研归档（只读）' },
          { id: 'intake' as const, label: '实验数据接入核查' },
          { id: 'research-workflow' as const, label: '科研工作流（只读）' },
        ].map((item) => (
          <button
            key={item.id}
            type="button"
            aria-pressed={tab === item.id}
            onClick={() => setTab(item.id)}
            className="workbench-task"
          >
            {item.label}
          </button>
        ))}
      </nav>

      <ErrorAlert message={runs.error} />

      {tab === 'runs' && (
        <div className="space-y-5">
          <div className="workbench-card space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-sm font-semibold text-slate-900">当前会话与本地运行索引</h2>
              <button
                type="button"
                onClick={() => void controller.refreshRunsAndHistory()}
                className="workbench-secondary text-xs"
              >
                刷新运行索引
              </button>
            </div>
            <div className="grid gap-3 sm:grid-cols-2">
              <MetricCard
                label="当前物理源谱"
                value={scientificModel.sourceResult?.run_id ?? (scientificModel.sourceResult ? '会话缓存（未落盘）' : '暂无')}
                sub={scientificModel.sourceResult ? shortDigest(scientificModel.sourceResult.spectrum_sha256) : undefined}
              />
              <MetricCard
                label="当前虚拟观测"
                value={observation.result?.run_id ?? (observation.result ? '会话缓存（未落盘）' : '暂无')}
                sub={observation.result ? shortDigest(observation.result.observation_sha256) : undefined}
              />
            </div>

            {runs.runIndex && runs.runIndex.runs.length > 0 ? (
              <ul className="divide-y divide-slate-100 text-xs">
                {runs.runIndex.runs.map((entry) => (
                  <li key={`${entry.kind}-${entry.run_id}`} className="flex flex-wrap items-center justify-between gap-2 py-2">
                    <div className="flex flex-wrap items-center gap-2">
                      <InfoBadge>{RUN_LABELS[entry.kind] ?? entry.kind}</InfoBadge>
                      <button
                        type="button"
                        onClick={() => {
                          setReplayRunId(entry.run_id)
                          setReplayKind(entry.kind === 'sweep' ? 'sweep' : 'spectrum')
                        }}
                        className="font-mono text-[#184b54] underline"
                      >
                        {entry.run_id}
                      </button>
                      <span className="text-slate-500">{new Date(entry.archived_at).toLocaleString()}</span>
                    </div>
                    <div className="flex flex-wrap gap-2">
                      {(entry.kind === 'source' || entry.kind === 'observation') && (
                        <>
                          <button
                            type="button"
                            className="workbench-secondary"
                            aria-label={`查看归档详情 ${entry.run_id}`}
                            disabled={archiveDetailPending}
                            onClick={() => void inspectArchiveDetail(entry.run_id)}
                          >
                            查看归档详情
                          </button>
                          <button
                            type="button"
                            className="workbench-secondary"
                            aria-label={`恢复配置 ${entry.run_id}`}
                            disabled={runs.restoration?.status === 'pending'}
                            onClick={() => void controller.restoreRunConfiguration(entry.run_id)}
                          >
                            恢复配置
                          </button>
                        </>
                      )}
                      {Object.entries(entry.artifacts).map(([name, href]) => (
                        <a key={name} href={href} download className="font-mono text-[#184b54] underline">
                          {name}
                        </a>
                      ))}
                    </div>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-xs text-slate-500">当前尚无已归档运行记录。</p>
            )}
            <ErrorAlert message={archiveDetailError} />
            {archiveDetailPending && <p role="status" className="text-xs">正在读取归档详情…</p>}
            {archiveDetail && (
              <div className="rounded-md border border-slate-200 bg-slate-50/80 p-3 text-xs space-y-2">
                <div className="flex flex-wrap items-center gap-2">
                  <InfoBadge>归档详情 {archiveDetail.runId}</InfoBadge>
                  <InfoBadge>{archiveDetail.config.run_mode}</InfoBadge>
                  {archiveDetail.config.result_summary?.evidence_level && (
                    <InfoBadge
                      tone={archiveDetail.config.result_summary.evidence_level === 'E3' ? 'warn' : 'ok'}
                    >
                      {archiveDetail.config.result_summary.evidence_level}
                    </InfoBadge>
                  )}
                  <InfoBadge>experimental_validation=false</InfoBadge>
                </div>
                <div className="grid gap-2 sm:grid-cols-3">
                  <MetricCard
                    label="目录 ID"
                    value={
                      archiveDetail.config.result_summary?.species_catalog_id ??
                      archiveDetail.config.scientific_spec.species_catalog?.catalog_id ??
                      '—'
                    }
                    sub={archiveDetail.config.result_summary?.scientific_scope ?? undefined}
                  />
                  <MetricCard
                    label="净电荷残差"
                    value={
                      archiveDetail.config.result_summary?.charge_residual_m3 == null
                        ? '—'
                        : String(archiveDetail.config.result_summary.charge_residual_m3)
                    }
                    sub="m⁻³（只读归档结果）"
                  />
                  <MetricCard
                    label="审查状态"
                    value={archiveDetail.config.result_summary?.review_status ?? '—'}
                    sub="simulation_assumption_only / unreviewed"
                  />
                </div>
                {(archiveDetail.config.scientific_spec.species_catalog?.sources ?? []).length > 0 && (
                  <div>
                    <div className="font-medium text-slate-700">物种目录来源与审查状态</div>
                    <ul className="mt-1 list-disc pl-5 font-mono text-[11px] text-slate-700">
                      {(archiveDetail.config.scientific_spec.species_catalog?.sources ?? []).map((source) => (
                        <li key={`${source.source_id}-${source.source_version}`}>
                          {source.source_id} v{source.source_version} · 审查：
                          {source.scientific_review_status ?? 'unknown'} · 许可：{source.license_status} ·
                          适用域：{source.applicability ?? '—'}
                        </li>
                      ))}
                    </ul>
                  </div>
                )}
                {(archiveDetail.config.result_summary?.missing_physics ?? []).length > 0 && (
                  <div>
                    <div className="font-medium text-slate-700">非自洽/合成限制与缺失物理</div>
                    <ul className="mt-1 list-disc pl-5 text-slate-700">
                      {(archiveDetail.config.result_summary?.missing_physics ?? []).map((item) => (
                        <li key={item}>{item}</li>
                      ))}
                    </ul>
                  </div>
                )}
              </div>
            )}
            <ErrorAlert message={runs.restoration?.error ?? null} />
            {runs.restoration?.status === 'pending' && <p role="status">正在校验归档配置…</p>}
            {runs.restoration?.status === 'stale' && <p role="status">工作台输入已修改，请重新选择要恢复的配置。</p>}
            {runs.restoration?.status === 'valid' && (
              <div className="flex items-center gap-2 text-xs">
                <span role="status">已恢复 {runs.restoration.runId} 的配置，可重新计算。</span>
                <button type="button" className="workbench-secondary" onClick={onOpenSimulation}>
                  查看恢复的科研配置
                </button>
              </div>
            )}
          </div>

          <form onSubmit={(e) => void handleReplay(e)} className="workbench-card space-y-3">
            <h3 className="text-sm font-semibold text-slate-900">冷缓存确定性重放核验</h3>
            <div className="flex flex-wrap items-end gap-3">
              <Field label="12 位十六进制运行 ID">
                <input
                  type="text"
                  value={replayRunId}
                  onChange={(e) => setReplayRunId(e.target.value)}
                  placeholder="例如 a1b2c3d4e5f6"
                  className="workbench-input w-56 font-mono text-xs"
                />
              </Field>
              <Field label="归档类型">
                <select
                  value={replayKind}
                  onChange={(e) => setReplayKind(e.target.value as 'spectrum' | 'sweep')}
                  className="workbench-input text-xs"
                >
                  <option value="spectrum">单次源谱 / 观测</option>
                  <option value="sweep">双轴参数扫描</option>
                </select>
              </Field>
              <button
                type="submit"
                disabled={runs.pending || !replayRunId.trim()}
                className="rounded-md bg-[#184b54] px-4 py-2 text-xs font-medium text-white hover:bg-[#133b42] disabled:opacity-50"
              >
                {runs.pending ? '重放校验中…' : '执行冷重放校验'}
              </button>
            </div>
            {runs.replayResult && (
              <div className="rounded-md border border-slate-200 bg-slate-50 p-3 text-xs">
                <InfoBadge tone={runs.replayResult.replay_matched ? 'ok' : 'blocked'}>
                  {runs.replayResult.replay_matched ? '确定性重放完全一致' : '重放摘要不一致'}
                </InfoBadge>
                <pre className="mt-2 overflow-x-auto font-mono text-[11px] text-slate-700">
                  {JSON.stringify(runs.replayResult, null, 2)}
                </pre>
              </div>
            )}
          </form>
        </div>
      )}

      {tab === 'history' && (
        <div className="grid gap-5 lg:grid-cols-12">
          <div className="workbench-card space-y-3 lg:col-span-5">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-semibold text-slate-900">历史科研归档目录（只读）</h2>
              {runs.historicalCatalog && (
                <InfoBadge tone={runs.historicalCatalog.available ? 'ok' : 'warn'}>
                  {runs.historicalCatalog.available
                    ? `${runs.historicalCatalog.total_archives} 项归档`
                    : '目录不可用'}
                </InfoBadge>
              )}
            </div>
            <p className="text-xs text-slate-600">
              统一版本化只读读取器（/api/history/archives），保持历史数据与当前运行软件解耦，绝不伪造缺失字段。
            </p>
            {runs.historicalCatalog && !runs.historicalCatalog.available && (
              <p className="text-xs text-amber-800">{runs.historicalCatalog.reason}</p>
            )}
            <ul className="max-h-[480px] divide-y divide-slate-100 overflow-y-auto text-xs">
              {(runs.historicalCatalog?.archives ?? []).map((item) => (
                <li key={item.archive_id} className="py-2">
                  <button
                    type="button"
                    onClick={() => void controller.inspectArchive(item.archive_id)}
                    className="w-full text-left hover:text-[#184b54]"
                  >
                    <div className="font-mono font-medium">{item.archive_id}</div>
                    <div className="mt-0.5 text-[11px] text-slate-500">
                      {ARCHIVE_CATEGORY_LABELS[item.category] ?? item.category} · {item.file_count} 个文件
                    </div>
                  </button>
                </li>
              ))}
            </ul>
          </div>

          <div className="workbench-card space-y-4 lg:col-span-7">
            <h2 className="text-sm font-semibold text-slate-900">归档详情与只读文件清单</h2>
            {runs.selectedArchive ? (
              <div className="space-y-3 text-xs">
                <div className="grid gap-2 sm:grid-cols-2">
                  <MetricCard label="归档标识" value={runs.selectedArchive.summary.archive_id} sub={runs.selectedArchive.summary.relative_path} />
                  <MetricCard label="声明模式版本 / 模型版本" value={`${runs.selectedArchive.summary.schema_version ?? '未声明'} / ${runs.selectedArchive.summary.model_version ?? '未声明'}`} sub={runs.selectedArchive.summary.evidence_note} />
                </div>
                {runs.selectedArchive.manifest_preview && (
                  <details open className="rounded border border-slate-200 bg-slate-50 p-3">
                    <summary className="cursor-pointer font-medium text-slate-800">
                      清单摘要预览 ({runs.selectedArchive.summary.manifest_file})
                    </summary>
                    <pre className="mt-2 max-h-60 overflow-auto font-mono text-[11px] text-slate-700">
                      {JSON.stringify(runs.selectedArchive.manifest_preview, null, 2)}
                    </pre>
                  </details>
                )}
                <div>
                  <h3 className="mb-1.5 font-medium text-slate-700">只读文件下载</h3>
                  <ul className="max-h-56 divide-y divide-slate-100 overflow-y-auto font-mono text-[11px]">
                    {(runs.selectedArchive.files ?? []).map((f) => (
                      <li key={f.relative_name} className="flex items-center justify-between py-1.5">
                        <span>{f.relative_name}</span>
                        <a href={f.download_url} download className="text-[#184b54] underline">
                          下载 ({f.size_bytes} B)
                        </a>
                      </li>
                    ))}
                  </ul>
                </div>
              </div>
            ) : (
              <p className="text-xs text-slate-500">请从左侧列表选择任意历史归档以查看其只读清单与文件。</p>
            )}
          </div>
        </div>
      )}

      {tab === 'research-workflow' && <ResearchWorkflowPanel />}

      {tab === 'intake' && (
        <div className="workbench-card space-y-4">
          <div>
            <h2 className="text-sm font-semibold text-slate-900">实验数据接入清单只读核查</h2>
            <p className="mt-0.5 text-xs text-slate-600">
              验证本地实验标定与采集清单是否满足只读隔离契约（EXP-AR-v1.0.0）。
            </p>
          </div>
          <ErrorAlert message={intakeError} />
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label="清单相对路径">
              <input value={manifestPath} onChange={(e) => setManifestPath(e.target.value)} className="workbench-input w-full font-mono text-xs" />
            </Field>
            <Field label="数据根目录相对路径">
              <input value={dataRoot} onChange={(e) => setDataRoot(e.target.value)} className="workbench-input w-full font-mono text-xs" />
            </Field>
          </div>
          <button
            type="button"
            disabled={intakePending}
            onClick={() => void handleInspectIntake()}
            className="rounded-md bg-[#184b54] px-4 py-1.5 text-xs font-medium text-white hover:bg-[#133b42] disabled:opacity-50"
          >
            {intakePending ? '核查中…' : '执行只读接入核查'}
          </button>
          {intakeReport && (
            <pre className="max-h-72 overflow-auto rounded border border-slate-200 bg-slate-50 p-3 font-mono text-[11px] text-slate-700">
              {JSON.stringify(intakeReport, null, 2)}
            </pre>
          )}
        </div>
      )}
    </div>
  )
}
