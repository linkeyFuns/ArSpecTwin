import { useState } from 'react'
import { useWorkbench } from '../../hooks/useWorkbench.ts'
import { ErrorAlert, InfoBadge } from '../../components/shared/StatusBanner.tsx'
import { CRLineTable } from '../../components/cr/CRLineTable.tsx'
import { CRPopulationTable } from '../../components/cr/CRPopulationTable.tsx'
import { CRResultStatusStrip } from '../../components/cr/CRStatus.tsx'
import { modelById, numberToInput, solverAcceptancePassed, CR_STATUS_LABELS } from '../../utils/crResearch.ts'
import {
  downloadCRInstrumentCsv,
  downloadCRJson,
  downloadCRLinesCsv,
  downloadCRPopulationsCsv,
  downloadCRSourceCsv,
  downloadSavedCRSummary,
} from '../../utils/crExport.ts'

export function CRSavedRunsPanel({ onOpenCRSimulation }: { onOpenCRSimulation: () => void }) {
  const { state, controller } = useWorkbench()
  const cr = state.crResearch
  const [selectedSavedId, setSelectedSavedId] = useState<string | null>(null)
  const selectedSaved = cr.saved_runs.find((run) => run.id === selectedSavedId) ?? cr.saved_runs[0] ?? null
  const loadingArchive = cr.archive_status === 'loading'
  const archiveAction = cr.archive_action
  const selectedActionPending = selectedSaved !== null && archiveAction.run_id === selectedSaved.id && archiveAction.kind !== null
  const verification = cr.reproduction.run_id === selectedSaved?.id ? cr.reproduction.verification : null
  const anomaly = cr.reproduction.run_id === selectedSaved?.id ? cr.reproduction.anomaly : null

  const openInWorkspace = async () => {
    if (!selectedSaved) return
    const loaded = await controller.loadSavedCRRun(selectedSaved.id)
    if (loaded) onOpenCRSimulation()
  }

  return (
    <div className="space-y-3">
      <div className="workbench-card space-y-3 p-3">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div>
            <h2 className="text-sm font-semibold text-slate-900">CR 研究完整归档（受控本地运行目录）</h2>
            <p className="mt-0.5 text-xs leading-5 text-slate-600">
              后端将完整输入、光谱、布居、模型跃迁表、求解诊断与质量证据写入受管 runs 目录（请求/结果/清单分别哈希绑定）；刷新或重启后可直接读取完整归档，无需重新计算。独立“复算验证”会重跑真实模型并分别核对身份、数值输出、质量与来源，不覆盖原保存记录。
            </p>
            {cr.archive_loaded_at && <p className="mt-0.5 text-[11px] text-slate-500">归档列表更新于 {new Date(cr.archive_loaded_at).toLocaleString()}</p>}
          </div>
          <div className="flex flex-wrap gap-1.5">
            <button type="button" className="workbench-secondary px-2 py-1 text-[11px]" onClick={() => void controller.loadCRRuns(true)} disabled={loadingArchive}>
              {loadingArchive ? '刷新归档中…' : '刷新归档列表'}
            </button>
            <button type="button" className="workbench-secondary px-2 py-1 text-[11px]" onClick={onOpenCRSimulation}>前往氩 CR 模拟</button>
          </div>
        </div>
        <ErrorAlert message={cr.archive_error} />
        {cr.saved_runs.length === 0 ? (
          <p className="rounded border border-dashed border-slate-300 bg-slate-50 p-4 text-xs text-slate-500">
            {loadingArchive ? '正在读取本地 CR 归档列表…' : '当前尚无完整归档。在“氩 CR 模拟”计算结果后点击“保存到结果”即可写入受控本地运行目录。'}
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-left text-[11px]" data-testid="cr-saved-runs-table">
              <thead className="bg-slate-50 text-slate-500">
                <tr>
                  <th className="px-2 py-1.5">运行 ID / 归档时间</th>
                  <th className="px-2 py-1.5">模型</th>
                  <th className="px-2 py-1.5">条件 / 独立身份</th>
                  <th className="px-2 py-1.5">粒子分数</th>
                  <th className="px-2 py-1.5">谱线数</th>
                  <th className="px-2 py-1.5">适用域 / 验收</th>
                  <th className="px-2 py-1.5">完整归档 / 验证状态</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {cr.saved_runs.map((run) => {
                  const model = modelById(cr.catalog, run.model_id)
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
                        <div>Te {numberToInput(run.input.te_eV ?? 2)} eV · {run.input.mode ?? 'fixed_ne'}</div>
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
                      <td className="px-2 py-2 text-[10px] leading-4">
                        <div>{run.result ? '完整结果已在当前会话载入' : '完整结果已归档（未载入）'}</div>
                        {run.reproductionVerified === true && (
                          <div className="mt-1 text-emerald-700">复算通过（身份+数值+质量）· {run.reproducedAt ? new Date(run.reproducedAt).toLocaleString() : ''}</div>
                        )}
                        {run.reproductionVerified === false && <div className="mt-1 text-red-700">复算未通过（见详情）</div>}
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
        <div className="workbench-card space-y-3 p-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-sm font-semibold text-slate-900">运行 {selectedSaved.id} 详情与操作</h2>
              <p className="text-[11px] text-slate-500">
                {selectedSaved.model_version} · {CR_STATUS_LABELS[selectedSaved.applicability_status] ?? selectedSaved.applicability_status} · {selectedSaved.run_relative_path}
              </p>
            </div>
            <div className="flex flex-wrap gap-1.5">
              <button
                type="button"
                className="workbench-secondary px-2 py-1 text-[11px]"
                disabled={selectedActionPending}
                onClick={() => void controller.loadSavedCRRun(selectedSaved.id)}
              >
                {archiveAction.kind === 'loading' && archiveAction.run_id === selectedSaved.id ? '读取完整归档中…' : selectedSaved.result ? '重新读取完整归档' : '加载完整归档结果'}
              </button>
              <button
                type="button"
                className="workbench-secondary px-2 py-1 text-[11px]"
                disabled={selectedActionPending}
                onClick={() => void openInWorkspace()}
              >
                在 CR 工作区打开
              </button>
              <button
                type="button"
                className="workbench-primary px-2 py-1 text-[11px]"
                disabled={cr.reproduction.status === 'pending'}
                onClick={() => void controller.reproduceSavedCRRun(selectedSaved.id)}
              >
                {cr.reproduction.status === 'pending' && cr.reproduction.run_id === selectedSaved.id ? '复算验证中…' : '复算验证'}
              </button>
              {cr.reproduction.status === 'pending' && cr.reproduction.run_id === selectedSaved.id && (
                <button type="button" className="workbench-secondary px-2 py-1 text-[11px]" onClick={() => controller.cancelCRReproduction()}>
                  停止浏览器等待
                </button>
              )}
              <button type="button" className="workbench-secondary px-2 py-1 text-[11px]" onClick={() => downloadSavedCRSummary(selectedSaved)}>
                导出摘要 JSON
              </button>
              <button
                type="button"
                className="workbench-secondary px-2 py-1 text-[11px] text-red-700"
                disabled={selectedActionPending}
                onClick={() => void controller.deleteSavedCRRun(selectedSaved.id)}
              >
                {archiveAction.kind === 'deleting' && archiveAction.run_id === selectedSaved.id ? '删除归档中…' : '删除本地归档'}
              </button>
            </div>
          </div>

          {archiveAction.error && archiveAction.run_id === selectedSaved.id && <ErrorAlert message={archiveAction.error} />}
          {cr.reproduction.error && cr.reproduction.run_id === selectedSaved.id && <ErrorAlert message={cr.reproduction.error} />}
          {cr.reproduction.status === 'valid' && cr.reproduction.run_id === selectedSaved.id && verification && (
            <div className="space-y-1 rounded border border-emerald-200 bg-emerald-50 p-2 text-xs text-emerald-900" role="status">
              <p>复算通过：身份、数值输出、质量/证据均逐项一致；原保存结果、摘要与哈希保持未修改。</p>
              <p className="text-[11px]">
                身份一致：{String(verification.identity_matched)} · 数值输出一致：{String(verification.numerical_matched)} · 质量/证据一致：{String(verification.quality_matched)} · 来源/解析模式一致：{String(verification.provenance_matched)}
              </p>
              <p className="break-all font-mono text-[10px]">归档内容哈希 {verification.archived_result_content_sha256}</p>
              <p className="break-all font-mono text-[10px]">复算内容哈希 {verification.recomputed_result_content_sha256}</p>
              {!verification.provenance_matched && (
                <p className="text-[11px] text-amber-900">来源/解析模式与归档不同（{verification.provenance_mismatches.join('、')}）；身份+数值+质量复算通过，但来源差异需单独审查。</p>
              )}
            </div>
          )}
          {anomaly && cr.reproduction.run_id === selectedSaved.id && (
            <div className="space-y-1 rounded border border-red-200 bg-red-50 p-2 text-xs text-red-800" role="alert" data-testid="cr-reproduction-anomaly">
              <p>异常复算记录（独立保存，未写入已验证运行记录；原结果、摘要、哈希与既有验证状态保持原样）：{new Date(anomaly.recordedAt).toLocaleString()}</p>
              <p className="text-[11px]">
                身份一致：{String(anomaly.verification.identity_matched)} · 数值输出一致：{String(anomaly.verification.numerical_matched)} · 质量/证据一致：{String(anomaly.verification.quality_matched)} · 来源一致：{String(anomaly.verification.provenance_matched)}
              </p>
              {anomaly.verification.identity_mismatches.length > 0 && <p className="text-[11px]">身份不一致字段：{anomaly.verification.identity_mismatches.join('、')}</p>}
              {anomaly.verification.numerical_mismatches.length > 0 && <p className="text-[11px]">数值不一致字段：{anomaly.verification.numerical_mismatches.join('、')}</p>}
              {anomaly.verification.quality_mismatches.length > 0 && <p className="text-[11px]">质量不一致字段：{anomaly.verification.quality_mismatches.join('、')}</p>}
              {anomaly.verification.provenance_mismatches.length > 0 && <p className="text-[11px]">来源不一致字段：{anomaly.verification.provenance_mismatches.join('、')}</p>}
              <p className="break-all font-mono text-[10px]">归档身份 {anomaly.verification.archived_identity.observation_identity}</p>
              <p className="break-all font-mono text-[10px]">复算身份 {anomaly.verification.recomputed_identity.observation_identity}</p>
            </div>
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
            <div><dt className="text-slate-500">请求哈希</dt><dd className="break-all font-mono">{selectedSaved.request_sha256}</dd></div>
            <div><dt className="text-slate-500">结果内容哈希（不含 timings）</dt><dd className="break-all font-mono">{selectedSaved.result_content_sha256}</dd></div>
            <div><dt className="text-slate-500">完整归档相对路径</dt><dd className="break-all font-mono">{selectedSaved.run_relative_path}</dd></div>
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
                <button type="button" className="workbench-secondary px-2 py-1 text-[11px]" onClick={() => downloadCRJson(selectedSaved.result!)}>下载结果 JSON</button>
                <button type="button" className="workbench-secondary px-2 py-1 text-[11px]" onClick={() => downloadCRPopulationsCsv(selectedSaved.result!)}>下载布居 CSV</button>
                <button type="button" className="workbench-secondary px-2 py-1 text-[11px]" onClick={() => downloadCRLinesCsv(selectedSaved.result!)}>下载谱线 CSV</button>
                <button type="button" className="workbench-secondary px-2 py-1 text-[11px]" onClick={() => downloadCRSourceCsv(selectedSaved.result!)}>下载源谱 CSV</button>
                <button type="button" className="workbench-secondary px-2 py-1 text-[11px]" onClick={() => downloadCRInstrumentCsv(selectedSaved.result!)}>下载仪器谱 CSV</button>
              </div>
              <CRResultStatusStrip result={selectedSaved.result} model={modelById(cr.catalog, selectedSaved.model_id)} />
              <CRPopulationTable result={selectedSaved.result} />
              <CRLineTable result={selectedSaved.result} limit={30} title="已归档运行模型跃迁表" />
            </div>
          ) : (
            <p className="rounded border border-dashed border-slate-300 bg-slate-50 p-3 text-[11px] leading-5 text-slate-500">
              完整结果已归档于 {selectedSaved.run_relative_path}，当前仅列表摘要载入会话；点击“加载完整归档结果”可直接恢复完整结果（无需重新计算），点击“复算验证”则独立重跑并校验身份与数值输出。
            </p>
          )}
        </div>
      )}
    </div>
  )
}
