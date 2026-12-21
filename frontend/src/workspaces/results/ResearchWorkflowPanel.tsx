import { useEffect, useRef, useState } from 'react'
import { experimentApi } from '../../api/services/experiment.ts'
import { historyApi } from '../../api/services/history.ts'
import { Field, SelectInput } from '../../components/forms/Field.tsx'
import { ErrorAlert, InfoBadge, MetricCard } from '../../components/shared/StatusBanner.tsx'
import { formatSci, shortDigest } from '../../utils/format.ts'
import type { ApiResponse, ApiSchemas } from '../../api/generated/api.generated.ts'

type PrepInspect = ApiResponse<'POST /api/experiment/research-preparation/inspect'>
type WorkflowReport = ApiResponse<'POST /api/run/research-workflow/report'>
type ArchiveValidation = ApiResponse<'POST /api/run/research-workflow/validate-archive'>
type PrepStatus = ApiResponse<'GET /api/experiment/research-preparation/status'>
type StageRow = ApiSchemas['ResearchWorkflowStageResponse']

function parseOptionalSeries(raw: string): number[] | null {
  const trimmed = raw.trim()
  if (!trimmed) return null
  const tokens = trimmed.split(/[\s,;]+/).filter(Boolean)
  const values = tokens.map((token) => Number(token))
  if (values.some((value) => !Number.isFinite(value))) {
    throw new Error('理论数组必须是有限数值（支持科学计数法，逗号或空白分隔）')
  }
  return values
}

function StageTable({ stages }: { stages: StageRow[] }) {
  const toneFor = (status: StageRow['status']) =>
    status === 'completed' ? 'ok' : status === 'not_configured' ? 'warn' : 'blocked'
  return (
    <div className="overflow-x-auto">
      <table className="w-full border-collapse text-left text-xs">
        <thead>
          <tr className="border-b border-slate-200 text-slate-500">
            <th className="py-1.5 pr-3">阶段</th>
            <th className="py-1.5 pr-3">状态</th>
            <th className="py-1.5">可追溯详情（只读）</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {stages.map((stage) => (
            <tr key={stage.stage}>
              <td className="py-2 pr-3 font-mono text-[11px]">{stage.stage}</td>
              <td className="py-2 pr-3">
                <InfoBadge tone={toneFor(stage.status)}>{stage.status}</InfoBadge>
              </td>
              <td className="py-2">
                <details>
                  <summary className="cursor-pointer text-[11px] text-slate-600">查看详情</summary>
                  <pre className="mt-1 max-h-56 overflow-auto rounded bg-slate-50 p-2 font-mono text-[10px] text-slate-700">
                    {JSON.stringify(stage.details, null, 2)}
                  </pre>
                </details>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

export function ResearchWorkflowPanel() {
  const [status, setStatus] = useState<PrepStatus | null>(null)
  const [statusError, setStatusError] = useState<string | null>(null)
  useEffect(() => {
    let active = true
    void experimentApi.getResearchPreparationStatus().then(
      (res) => { if (active) setStatus(res) },
      (err: unknown) => {
        if (active) setStatusError(err instanceof Error ? err.message : String(err))
      },
    )
    return () => { active = false }
  }, [])

  const [manifestPath, setManifestPath] = useState('')
  const [dataRoot, setDataRoot] = useState('')
  const [expectedHash, setExpectedHash] = useState('')
  const [prepPending, setPrepPending] = useState(false)
  const [prepError, setPrepError] = useState<string | null>(null)
  const [prepResult, setPrepResult] = useState<PrepInspect | null>(null)
  const prepSeq = useRef(0)

  const [workflowId, setWorkflowId] = useState('ui-research-workflow')
  const [wavelengthMedium, setWavelengthMedium] = useState<'vacuum' | 'air'>('vacuum')
  const [theorySourceLabel, setTheorySourceLabel] = useState('unspecified_theory_source')
  const [theoryWavelengths, setTheoryWavelengths] = useState('')
  const [theoryValues, setTheoryValues] = useState('')
  const [flowPending, setFlowPending] = useState(false)
  const [flowError, setFlowError] = useState<string | null>(null)
  const [flowResult, setFlowResult] = useState<WorkflowReport | null>(null)
  const flowSeq = useRef(0)

  const [archivePath, setArchivePath] = useState('')
  const [archiveExpectedHash, setArchiveExpectedHash] = useState('')
  const [archivePending, setArchivePending] = useState(false)
  const [archiveError, setArchiveError] = useState<string | null>(null)
  const [archiveResult, setArchiveResult] = useState<ArchiveValidation | null>(null)
  const archiveSeq = useRef(0)

  const inspectPreparation = async () => {
    const seq = ++prepSeq.current
    setPrepPending(true); setPrepError(null)
    try {
      const res = await experimentApi.inspectResearchPreparation({
        manifest_path: manifestPath.trim(),
        data_root: dataRoot.trim(),
        expected_manifest_sha256: expectedHash.trim() || null,
      })
      if (seq !== prepSeq.current) return
      setPrepResult(res)
    } catch (err) {
      if (seq !== prepSeq.current) return
      setPrepResult(null)
      setPrepError(err instanceof Error ? err.message : String(err))
    } finally {
      if (seq === prepSeq.current) setPrepPending(false)
    }
  }

  const runWorkflow = async () => {
    const seq = ++flowSeq.current
    setFlowPending(true); setFlowError(null)
    try {
      const theoryWl = parseOptionalSeries(theoryWavelengths)
      const theoryVals = parseOptionalSeries(theoryValues)
      const res = await historyApi.runResearchWorkflowReport({
        workflow_id: workflowId.trim(),
        manifest_path: manifestPath.trim(),
        data_root: dataRoot.trim(),
        expected_manifest_sha256: expectedHash.trim() || null,
        theoretical_wavelength_m: theoryWl,
        theoretical_values: theoryVals,
        wavelength_medium: wavelengthMedium,
        theory_source_label: theorySourceLabel.trim(),
      })
      if (seq !== flowSeq.current) return
      setFlowResult(res)
    } catch (err) {
      if (seq !== flowSeq.current) return
      setFlowResult(null)
      setFlowError(err instanceof Error ? err.message : String(err))
    } finally {
      if (seq === flowSeq.current) setFlowPending(false)
    }
  }

  const validateArchive = async () => {
    const seq = ++archiveSeq.current
    setArchivePending(true); setArchiveError(null)
    try {
      const res = await historyApi.validateResearchWorkflowArchive({
        archive_path: archivePath.trim(),
        expected_manifest_sha256: archiveExpectedHash.trim() || null,
      })
      if (seq !== archiveSeq.current) return
      setArchiveResult(res)
    } catch (err) {
      if (seq !== archiveSeq.current) return
      setArchiveResult(null)
      setArchiveError(err instanceof Error ? err.message : String(err))
    } finally {
      if (seq === archiveSeq.current) setArchivePending(false)
    }
  }

  return (
    <div className="space-y-5">
      <div className="workbench-card space-y-3">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div>
            <h2 className="text-sm font-semibold text-slate-900">只读实验研究准备与六阶段科研工作流</h2>
            <p className="mt-0.5 text-xs text-slate-600">
              EXP-AR-v1.0.0 保持只读隔离；仅校验仓库相对路径与哈希绑定文件，不改写原始文件，不执行采集或标定绕行。
            </p>
          </div>
          {status && <InfoBadge tone="warn">接口证据 {status.evidence_level_interface} · experimental_validation=false</InfoBadge>}
        </div>
        <ErrorAlert message={statusError} />
        {status && (
          <div className="space-y-2 text-xs">
            <div className="grid gap-2 sm:grid-cols-3">
              <MetricCard label="接口状态" value={status.interface_status ?? 'read_only_interface_only'} sub={`协议 ${status.protocol_id ?? 'EXP-AR-v1.0.0'}`} />
              <MetricCard label="离线 ADF 解析器" value={status.offline_adf_parsers_exposed ? '已暴露' : '未暴露到 Web UI'} sub="adf_parsers 仅保持离线工具" />
              <MetricCard label="证据边界" value={`${status.evidence_level_synthetic_fixture ?? 'E3'} 合成 / ${status.evidence_level_interface ?? 'E0'} 接口`} sub={status.scientific_validation ?? 'not_validated'} />
            </div>
            <div className="rounded border border-slate-200 bg-slate-50 p-2.5">
              <div className="font-medium text-slate-700">阶段清单：{status.stages.join(' → ')}</div>
              <ul className="mt-1 space-y-0.5 text-slate-600">
                {Object.entries(status.software_responsibilities).map(([name, responsibility]) => (
                  <li key={name}><span className="font-mono">{name}</span>：{responsibility}</li>
                ))}
              </ul>
              <p className="mt-1 text-[11px] text-slate-500">{status.boundary_note}</p>
            </div>
          </div>
        )}
      </div>

      <div className="workbench-card space-y-3">
        <h3 className="text-sm font-semibold text-slate-900">研究准备包只读校验（/api/experiment/research-preparation/inspect）</h3>
        <div className="grid gap-3 sm:grid-cols-3">
          <Field label="准备清单相对路径">
            <input value={manifestPath} onChange={(e) => setManifestPath(e.target.value)} placeholder="data/processed/.../preparation.json" className="workbench-input w-full font-mono text-xs" />
          </Field>
          <Field label="数据根目录相对路径">
            <input value={dataRoot} onChange={(e) => setDataRoot(e.target.value)} placeholder="data/processed" className="workbench-input w-full font-mono text-xs" />
          </Field>
          <Field label="期望清单 SHA-256（可选）">
            <input value={expectedHash} onChange={(e) => setExpectedHash(e.target.value)} placeholder="sha256:..." className="workbench-input w-full font-mono text-xs" />
          </Field>
        </div>
        <button type="button" disabled={prepPending} onClick={() => void inspectPreparation()} className="workbench-secondary text-xs">
          {prepPending ? '校验中…' : '只读校验研究准备包'}
        </button>
        <ErrorAlert message={prepError} />
        {prepResult && (
          <div className="space-y-3 rounded border border-slate-200 bg-slate-50 p-3 text-xs">
            <div className="flex flex-wrap gap-2">
              <InfoBadge tone={prepResult.report.status.startsWith('ready') ? 'ok' : 'blocked'}>{prepResult.report.status}</InfoBadge>
              <InfoBadge>{prepResult.report.evidence_level}</InfoBadge>
              <InfoBadge>{prepResult.report.synthetic_test_only ? '合成夹具' : '实验接口路径'}</InfoBadge>
              <InfoBadge>raw_read_only={String(prepResult.raw_files_read_only)}</InfoBadge>
            </div>
            {(prepResult.report.missing_reasons ?? []).length > 0 && (
              <div className="rounded border border-amber-200 bg-amber-50 p-2 text-amber-900">
                阻塞原因：{(prepResult.report.missing_reasons ?? []).join('；')}
              </div>
            )}
            {(prepResult.report.warnings ?? []).length > 0 && (
              <div>告警：{(prepResult.report.warnings ?? []).join('；')}</div>
            )}
            <div className="grid gap-2 sm:grid-cols-3">
              <MetricCard label="准备 ID" value={prepResult.report.preparation_id} sub={prepResult.report.basis} />
              <MetricCard label="清单摘要" value={shortDigest(prepResult.report.manifest_sha256)} sub={prepResult.manifest_path} />
              <MetricCard
                label="光谱摘要"
                value={prepResult.spectrum_summary ? `${prepResult.spectrum_summary.pixel_count} 像素` : '未生成（阻塞）'}
                sub={prepResult.spectrum_summary ? `${prepResult.spectrum_summary.wavelength_range_m.map((v) => v.toExponential(3)).join(' – ')} m` : undefined}
              />
            </div>
          </div>
        )}
      </div>

      <div className="workbench-card space-y-3">
        <h3 className="text-sm font-semibold text-slate-900">六阶段科研工作流只读报告（/api/run/research-workflow/report）</h3>
        <p className="text-[11px] text-slate-600">
          复用上方清单/数据根目录相对路径；诊断阶段通过 Web 只读入口不注入诊断回调，因此会如实显示 not_configured / blocked。
        </p>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <Field label="工作流 ID">
            <input value={workflowId} onChange={(e) => setWorkflowId(e.target.value)} className="workbench-input w-full font-mono text-xs" />
          </Field>
          <Field label="波长介质">
            <SelectInput
              value={wavelengthMedium}
              options={[
                { value: 'vacuum', label: '真空 (vacuum)' },
                { value: 'air', label: '空气 (air)' },
              ]}
              onChange={setWavelengthMedium}
            />
          </Field>
          <Field label="理论来源标签">
            <input value={theorySourceLabel} onChange={(e) => setTheorySourceLabel(e.target.value)} className="workbench-input w-full font-mono text-xs" />
          </Field>
        </div>
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="理论波长数组 (m，可选，逗号/空白分隔)">
            <input value={theoryWavelengths} onChange={(e) => setTheoryWavelengths(e.target.value)} className="workbench-input w-full font-mono text-xs" />
          </Field>
          <Field label="理论数值数组 (可选)">
            <input value={theoryValues} onChange={(e) => setTheoryValues(e.target.value)} className="workbench-input w-full font-mono text-xs" />
          </Field>
        </div>
        <button type="button" disabled={flowPending} onClick={() => void runWorkflow()} className="workbench-secondary text-xs">
          {flowPending ? '生成只读报告…' : '运行只读科研工作流报告'}
        </button>
        <ErrorAlert message={flowError} />
        {flowResult && (
          <div className="space-y-3 rounded border border-slate-200 bg-slate-50 p-3 text-xs">
            <div className="flex flex-wrap gap-2">
              <InfoBadge tone={flowResult.status === 'completed' ? 'ok' : 'blocked'}>{flowResult.status}</InfoBadge>
              <InfoBadge>{flowResult.evidence_level}</InfoBadge>
              <InfoBadge>{flowResult.synthetic_test_only ? '合成夹具' : '实验接口路径'}</InfoBadge>
              <InfoBadge>diagnosis_provider_configured={String(flowResult.diagnosis_provider_configured)}</InfoBadge>
            </div>
            {flowResult.blocked_reason && (
              <div className="rounded border border-amber-200 bg-amber-50 p-2 text-amber-900">阻塞原因：{flowResult.blocked_reason}</div>
            )}
            <StageTable stages={flowResult.stages} />
            {flowResult.comparison && (
              <div className="grid gap-2 sm:grid-cols-4">
                <MetricCard label="比较状态" value={flowResult.comparison.status} sub={flowResult.comparison.reason_code ?? undefined} />
                <MetricCard label="最大绝对残差" value={formatSci(flowResult.comparison.max_abs_residual)} />
                <MetricCard label="RMS 残差" value={formatSci(flowResult.comparison.rms_residual)} />
                <MetricCard label="平均残差" value={formatSci(flowResult.comparison.mean_residual)} />
              </div>
            )}
            <pre className="max-h-56 overflow-auto rounded bg-white p-2 font-mono text-[10px] text-slate-600">
              {JSON.stringify(flowResult.software_responsibilities, null, 2)}
            </pre>
          </div>
        )}
      </div>

      <div className="workbench-card space-y-3">
        <h3 className="text-sm font-semibold text-slate-900">工作流证据归档校验（/api/run/research-workflow/validate-archive）</h3>
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="归档清单相对路径">
            <input value={archivePath} onChange={(e) => setArchivePath(e.target.value)} placeholder="data/processed/.../research-workflow.manifest.json" className="workbench-input w-full font-mono text-xs" />
          </Field>
          <Field label="期望归档 SHA-256（可选）">
            <input value={archiveExpectedHash} onChange={(e) => setArchiveExpectedHash(e.target.value)} placeholder="sha256:..." className="workbench-input w-full font-mono text-xs" />
          </Field>
        </div>
        <button type="button" disabled={archivePending} onClick={() => void validateArchive()} className="workbench-secondary text-xs">
          {archivePending ? '校验中…' : '校验只读工作流归档'}
        </button>
        <ErrorAlert message={archiveError} />
        {archiveResult && (
          <div className="space-y-3 rounded border border-slate-200 bg-slate-50 p-3 text-xs">
            <div className="flex flex-wrap gap-2">
              <InfoBadge tone={archiveResult.status === 'completed' ? 'ok' : 'blocked'}>{archiveResult.status}</InfoBadge>
              <InfoBadge>{archiveResult.evidence_level}</InfoBadge>
              <InfoBadge>schema {archiveResult.schema_version}</InfoBadge>
              <InfoBadge>sha256 {shortDigest(archiveResult.manifest_sha256)}</InfoBadge>
            </div>
            {archiveResult.blocked_reason && (
              <div className="rounded border border-amber-200 bg-amber-50 p-2 text-amber-900">阻塞原因：{archiveResult.blocked_reason}</div>
            )}
            <StageTable stages={archiveResult.stages} />
          </div>
        )}
      </div>
    </div>
  )
}
