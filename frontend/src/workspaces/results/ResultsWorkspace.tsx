import { useEffect, useState, type FormEvent } from 'react'
import { experimentApi } from '../../api/services/experiment.ts'
import { useWorkbench } from '../../hooks/useWorkbench.ts'
import { Field } from '../../components/forms/Field.tsx'
import { ErrorAlert, InfoBadge, MetricCard } from '../../components/shared/StatusBanner.tsx'
import type { ApiResponse } from '../../api/generated/api.generated.ts'
import { shortDigest } from '../../utils/format.ts'
import { CRLineTable } from '../../components/cr/CRLineTable.tsx'
import { CRPopulationTable } from '../../components/cr/CRPopulationTable.tsx'
import { CRResultStatusStrip } from '../../components/cr/CRStatus.tsx'
import { modelById, solverAcceptancePassed, CR_STATUS_LABELS } from '../../utils/crResearch.ts'
import { downloadCRInstrumentCsv, downloadCRJson, downloadCRLinesCsv, downloadCRPopulationsCsv, downloadCRSourceCsv, downloadSavedCRSummary } from '../../utils/crExport.ts'

type ResultsTab = 'cr-runs' | 'runs' | 'history' | 'intake'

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

export function ResultsWorkspace({
  onOpenSimulation,
  onOpenCRSimulation,
}: {
  onOpenSimulation: () => void
  onOpenCRSimulation: () => void
}) {
  const [tab, setTab] = useState<ResultsTab>('cr-runs')
  const { state, controller } = useWorkbench()
  const { scientificModel, observation, runs, crResearch } = state
  const [selectedSavedId, setSelectedSavedId] = useState<string | null>(null)
  const selectedSaved = crResearch.saved_runs.find((run) => run.id === selectedSavedId)
    ?? crResearch.saved_runs[0]
    ?? null

  const [replayRunId, setReplayRunId] = useState('')
  const [replayKind, setReplayKind] = useState<'spectrum' | 'sweep'>('spectrum')

  const [manifestPath, setManifestPath] = useState('data/calibration/intake.yaml')
  const [dataRoot, setDataRoot] = useState('data/calibration')
  const [intakeReport, setIntakeReport] = useState<ApiResponse<'POST /api/experiment/inspect-intake'> | null>(null)
  const [intakeError, setIntakeError] = useState<string | null>(null)
  const [intakePending, setIntakePending] = useState(false)

  useEffect(() => {
    void controller.refreshRunsAndHistory()
  }, [controller])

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
          { id: 'cr-runs' as const, label: `CR 研究运行（${crResearch.saved_runs.length}）` },
          { id: 'runs' as const, label: '运行归档与确定性重放' },
          { id: 'history' as const, label: '历史科研归档（只读）' },
          { id: 'intake' as const, label: '实验数据接入核查' },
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

      {tab === 'cr-runs' && (
        <div className="space-y-4">
          <div className="workbench-card space-y-3 p-3.5">
            <div className="flex flex-wrap items-start justify-between gap-2">
              <div>
                <h2 className="text-sm font-semibold text-slate-900">已保存的 CR 研究运行</h2>
                <p className="mt-0.5 text-xs leading-5 text-slate-600">
                  保存记录绑定模型版本、数据集 SHA-256、条件身份与观测身份；浏览器仅持久化摘要（避免大体积谱线占满存储），完整结果在当前会话内保留，刷新页面后可通过“复算验证”按原始条件重新调用真实接口核验身份并重建结果。
                </p>
              </div>
              <div className="flex flex-wrap gap-2">
                <button type="button" className="workbench-secondary text-xs" onClick={onOpenCRSimulation}>
                  前往氩 CR 模拟
                </button>
              </div>
            </div>
            {crResearch.saved_runs.length === 0 ? (
              <p className="rounded border border-dashed border-slate-300 bg-slate-50 p-4 text-xs text-slate-500">
                当前尚无已保存的 CR 运行。在“氩 CR 模拟”计算结果后点击“保存到结果”即可在此查看、导出、复算或重新载入。
              </p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full border-collapse text-left text-[11px]" data-testid="cr-saved-runs-table">
                  <thead className="bg-slate-50 text-slate-500">
                    <tr>
                      <th className="px-2 py-1.5">运行 ID / 保存时间</th>
                      <th className="px-2 py-1.5">模型</th>
                      <th className="px-2 py-1.5">条件 / 身份</th>
                      <th className="px-2 py-1.5">粒子分数</th>
                      <th className="px-2 py-1.5">谱线数</th>
                      <th className="px-2 py-1.5">适用域 / 验收</th>
                      <th className="px-2 py-1.5">与会话结果</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {crResearch.saved_runs.map((run) => {
                      const model = modelById(crResearch.catalog, run.model_id)
                      const selected = selectedSaved?.id === run.id
                      return (
                        <tr
                          key={run.id}
                          className={`cursor-pointer align-top hover:bg-slate-50 ${selected ? 'bg-[#e8f2f2]' : ''}`}
                          onClick={() => setSelectedSavedId(run.id)}
                        >
                          <td className="px-2 py-2 font-mono">
                            <div className="font-medium">{run.id}</div>
                            <div className="text-[10px] text-slate-500">{new Date(run.savedAt).toLocaleString()}</div>
                          </td>
                          <td className="px-2 py-2">
                            <div className="font-medium">{model?.version_label ?? run.model_version}</div>
                            <div className="font-mono text-[10px] text-slate-500">{run.model_id}</div>
                          </td>
                          <td className="px-2 py-2 font-mono text-[10px]">
                            <div>Te {run.input.te_eV ?? '—'} eV · {run.input.mode ?? 'fixed_ne'}</div>
                            <div>cond {run.condition_identity.slice(0, 12)}…</div>
                            <div>obs {run.observation_identity.slice(0, 12)}…</div>
                            <div>sha {run.dataset_sha256.slice(0, 12)}…</div>
                          </td>
                          <td className="px-2 py-2 font-mono">
                            {Object.entries(run.fractions).map(([species, fraction]) => (
                              <div key={species}>{species}: {fraction.toExponential(3)}</div>
                            ))}
                          </td>
                          <td className="px-2 py-2 font-mono">{run.line_count}</td>
                          <td className="px-2 py-2 text-[10px] leading-4">
                            <div>{CR_STATUS_LABELS[run.applicability_status] ?? run.applicability_status}</div>
                            <div className="mt-1">
                              <InfoBadge tone={solverAcceptancePassed(run) ? 'ok' : 'blocked'}>
                                {solverAcceptancePassed(run) ? '数值验收通过' : '数值验收未通过'}
                              </InfoBadge>
                            </div>
                          </td>
                          <td className="px-2 py-2 text-[10px]">
                            {run.result ? '完整结果在内存' : '仅摘要（刷新/重开）'}
                            {run.reproductionVerified === true && (
                              <div className="mt-1 text-emerald-700">复算一致 · {run.reproducedAt ? new Date(run.reproducedAt).toLocaleString() : ''}</div>
                            )}
                            {run.reproductionVerified === false && <div className="mt-1 text-red-700">复算不一致</div>}
                          </td>
                        </tr>
                      )
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </div>

          {selectedSaved && (
            <div className="workbench-card space-y-3 p-3.5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h2 className="text-sm font-semibold text-slate-900">运行 {selectedSaved.id} 详情与操作</h2>
                  <p className="text-[11px] text-slate-500">
                    {selectedSaved.model_version} · {CR_STATUS_LABELS[selectedSaved.applicability_status] ?? selectedSaved.applicability_status}
                  </p>
                </div>
                <div className="flex flex-wrap gap-1.5">
                  <button
                    type="button"
                    className="workbench-secondary text-xs"
                    onClick={() => {
                      controller.loadSavedCRRun(selectedSaved.id)
                      onOpenCRSimulation()
                    }}
                  >
                    加载到 CR 工作区
                  </button>
                  <button
                    type="button"
                    className="workbench-primary text-xs"
                    disabled={crResearch.reproduction.status === 'pending'}
                    onClick={() => void controller.reproduceSavedCRRun(selectedSaved.id)}
                  >
                    {crResearch.reproduction.status === 'pending' && crResearch.reproduction.run_id === selectedSaved.id ? '复算验证中…' : '复算验证'}
                  </button>
                  {crResearch.reproduction.status === 'pending' && crResearch.reproduction.run_id === selectedSaved.id && (
                    <button type="button" className="workbench-secondary text-xs" onClick={() => controller.cancelCRReproduction()}>
                      停止复算
                    </button>
                  )}
                  <button type="button" className="workbench-secondary text-xs" onClick={() => downloadSavedCRSummary(selectedSaved)}>
                    导出摘要 JSON
                  </button>
                  <button
                    type="button"
                    className="workbench-secondary text-xs text-red-700"
                    onClick={() => controller.deleteSavedCRRun(selectedSaved.id)}
                  >
                    删除保存记录
                  </button>
                </div>
              </div>

              {crResearch.reproduction.error && crResearch.reproduction.run_id === selectedSaved.id && (
                <ErrorAlert message={crResearch.reproduction.error} />
              )}
              {crResearch.reproduction.status === 'valid' && crResearch.reproduction.run_id === selectedSaved.id && (
                <p className="rounded border border-emerald-200 bg-emerald-50 p-2 text-xs text-emerald-800" role="status">
                  复算完成：观测身份、条件身份、数据集哈希与模型标识与保存记录一致。
                </p>
              )}
              {selectedSaved.warnings.length > 0 && (
                <ul className="list-disc space-y-1 rounded border border-amber-200 bg-amber-50 p-2 pl-5 text-[11px] text-amber-900">
                  {selectedSaved.warnings.map((warning) => <li key={warning}>{warning}</li>)}
                </ul>
              )}
              <dl className="grid gap-2 text-[11px] sm:grid-cols-2 lg:grid-cols-3">
                <div><dt className="text-slate-500">数据集完整 SHA-256</dt><dd className="break-all font-mono">{selectedSaved.dataset_sha256}</dd></div>
                <div><dt className="text-slate-500">条件身份</dt><dd className="break-all font-mono">{selectedSaved.condition_identity}</dd></div>
                <div><dt className="text-slate-500">观测身份</dt><dd className="break-all font-mono">{selectedSaved.observation_identity}</dd></div>
              </dl>
              {selectedSaved.key_lines.length > 0 && (
                <div>
                  <h3 className="text-xs font-semibold text-slate-800">关键谱线</h3>
                  <ul className="mt-1 divide-y divide-slate-100 rounded border border-slate-200 text-[11px]">
                    {selectedSaved.key_lines.map((line) => (
                      <li key={line.name} className="flex flex-wrap justify-between gap-2 px-2 py-1.5">
                        <span>{line.name} · {line.wavelength_nm?.toFixed(4) ?? '—'} nm · {line.status}</span>
                        <span className="font-mono">{line.radiance_W_m2_sr === null ? '未定义' : `${line.radiance_W_m2_sr.toExponential(4)} W m⁻² sr⁻¹`}</span>
                      </li>
                    ))}
                  </ul>
                </div>
              )}

              {selectedSaved.result ? (
                <div className="space-y-3 border-t border-slate-200 pt-3">
                  <div className="flex flex-wrap gap-1.5">
                    <button type="button" className="workbench-secondary text-xs" onClick={() => downloadCRJson(selectedSaved.result!)}>下载结果 JSON</button>
                    <button type="button" className="workbench-secondary text-xs" onClick={() => downloadCRPopulationsCsv(selectedSaved.result!)}>下载布居 CSV</button>
                    <button type="button" className="workbench-secondary text-xs" onClick={() => downloadCRLinesCsv(selectedSaved.result!)}>下载谱线 CSV</button>
                    <button type="button" className="workbench-secondary text-xs" onClick={() => downloadCRSourceCsv(selectedSaved.result!)}>下载源谱 CSV</button>
                    <button type="button" className="workbench-secondary text-xs" onClick={() => downloadCRInstrumentCsv(selectedSaved.result!)}>下载仪器谱 CSV</button>
                  </div>
                  <CRResultStatusStrip result={selectedSaved.result} model={modelById(crResearch.catalog, selectedSaved.model_id)} />
                  <CRPopulationTable result={selectedSaved.result} />
                  <CRLineTable result={selectedSaved.result} limit={30} title="已保存运行谱线表" />
                </div>
              ) : (
                <p className="rounded border border-dashed border-slate-300 bg-slate-50 p-3 text-[11px] text-slate-500">
                  当前仅加载了持久化摘要；点击“复算验证”将按保存的原始输入调用真实研究接口，并核验观测身份与条件身份后在此恢复完整结果。
                </p>
              )}
            </div>
          )}
        </div>
      )}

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
                        <button
                          type="button"
                          className="workbench-secondary"
                          aria-label={`恢复配置 ${entry.run_id}`}
                          disabled={runs.restoration?.status === 'pending'}
                          onClick={() => void controller.restoreRunConfiguration(entry.run_id)}
                        >
                          恢复配置
                        </button>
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
