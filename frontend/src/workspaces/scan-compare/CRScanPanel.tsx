import { useMemo, useState } from 'react'
import { useWorkbench } from '../../hooks/useWorkbench.ts'
import { ErrorAlert, InfoBadge } from '../../components/shared/StatusBanner.tsx'
import { SpectrumChart } from '../../components/spectrum/SpectrumChart.tsx'
import { CRResultStatusStrip } from '../../components/cr/CRStatus.tsx'
import type { CRScanAxis } from '../../types/crResearch.ts'
import {
  CR_MODE_LABELS,
  CR_STATUS_LABELS,
  modelById,
  numberToInput,
  solverAcceptancePassed,
} from '../../utils/crResearch.ts'
import {
  buildScanPlan,
  buildScanRecord,
  scanDefaultValues,
} from '../../utils/crWorkflow.ts'
import { saveFile } from '../../utils/crExport.ts'
import { ScanRelationshipChart } from './ScanRelationshipChart.tsx'

type ChartMode = 'source' | 'instrument'

function parseScanValues(text: string): number[] {
  return text.split(/[\s,，;；]+/).map((token) => token.trim()).filter(Boolean).map(Number)
}

export function CRScanPanel({ onOpenCRSimulation }: { onOpenCRSimulation: () => void }) {
  const { state, controller } = useWorkbench()
  const cr = state.crResearch
  const catalog = cr.catalog
  const model = modelById(catalog, cr.selected_model_id)
  const [scanAxis, setScanAxis] = useState<CRScanAxis>('te_eV')
  const [selectedScanValue, setSelectedScanValue] = useState<number | null>(null)
  const [scanChartMode, setScanChartMode] = useState<ChartMode>('source')

  const defaultsKey = `${cr.selected_model_id}|${scanAxis}|${cr.draft.mode}`
  const [valuesStore, setValuesStore] = useState<{ key: string; text: string }>({ key: '', text: '' })
  const valuesText = valuesStore.key === defaultsKey ? valuesStore.text : scanDefaultValues(scanAxis, model, cr.draft.mode)
  const setValuesText = (text: string) => setValuesStore({ key: defaultsKey, text })
  const values = useMemo(() => parseScanValues(valuesText), [valuesText])
  const evaluation = useMemo(
    () => buildScanPlan(cr.draft, model, scanAxis, values),
    [cr.draft, model, scanAxis, values],
  )
  const planPreview = evaluation.plan
  const scan = cr.scan
  const activePlan = scan.plan
  const pending = scan.status === 'pending'
  const points = scan.points
  const failures = scan.failures
  const completedByValue = useMemo(() => new Map(points.map((point) => [point.value, point])), [points])
  const failuresByValue = useMemo(() => new Map(failures.map((failure) => [failure.value, failure])), [failures])
  const selectedPoint = selectedScanValue === null
    ? (points.at(-1) ?? null)
    : (points.find((point) => point.value === selectedScanValue) ?? null)
  const selectedFailure = selectedScanValue === null
    ? null
    : (failures.find((failure) => failure.value === selectedScanValue) ?? null)

  const statusFor = (value: number): 'completed' | 'failed' | 'pending' | 'cancelled' | 'not_run' => {
    if (completedByValue.has(value)) return 'completed'
    if (failuresByValue.has(value)) return 'failed'
    if (pending && scan.pending_value === value) return 'pending'
    if (scan.status === 'cancelled') return 'cancelled'
    return 'not_run'
  }
  const statusLabels = {
    completed: '已完成',
    failed: '失败',
    pending: '计算中',
    cancelled: '已取消（未提交/未完成）',
    not_run: '未运行',
  } as const

  const exportRecord = () => {
    const record = buildScanRecord(scan)
    if (!record) return
    saveFile(
      `cr-${record.axis ?? 'scan'}-${record.model_id}-${scan.started_at?.replace(/[:.]/g, '') ?? 'record'}.json`,
      JSON.stringify(record, null, 2),
      'application/json',
    )
  }

  if (!catalog) {
    return <div className="workbench-card text-xs text-slate-600">模型注册表尚未加载，无法创建扫描计划。</div>
  }

  return (
    <div className="grid gap-3 lg:grid-cols-[340px_minmax(0,1fr)]">
      <div className="workbench-card space-y-3 p-3">
        <div>
          <h2 className="text-sm font-semibold text-slate-900">Te / ne 参数扫描</h2>
          <p className="mt-1 text-[11px] leading-5 text-slate-600">
            每个扫描点都通过真实 /api/scene-lab/virtual/coupled-cr/research 顺序求解，不插值、不伪造。支持：
            固定电子密度扫描 Te、固定电子密度扫描 ne、准中性模式扫描 Te；准中性模式扫描固定 ne 会被明确拒绝。
          </p>
        </div>
        <div className="rounded border border-slate-200 bg-slate-50 p-2 text-[11px] leading-5 text-slate-700">
          <div>当前模型：{model?.version_label ?? '未选择'}（scope={model?.model_scope ?? '—'}）</div>
          <div>当前草稿：{CR_MODE_LABELS[cr.draft.mode]} · Te {cr.draft.te_eV || '—'} eV · {cr.draft.mode === 'fixed_ne' ? `ne ${cr.draft.ne_m3 || '—'} m⁻³` : 'ne 由后端结果给出'} · 总氩/固定 Ar II 密度 {cr.draft.total_ar_m3 || '—'} m⁻³</div>
        </div>
        <label className="block text-xs font-medium text-slate-700">
          扫描轴
          <select
            name="scan-axis"
            value={scanAxis}
            onChange={(event) => setScanAxis(event.target.value as CRScanAxis)}
            className="workbench-input mt-1 block w-full"
          >
            <option value="te_eV">电子温度 Te（eV）</option>
            <option value="ne_m3" disabled={cr.draft.mode === 'quasineutral'}>电子密度 ne（m⁻³，仅固定密度模式）</option>
          </select>
        </label>
        {scanAxis === 'te_eV' && model?.temperature_nodes_eV && (
          <p className="rounded border border-amber-200 bg-amber-50 p-2 text-[11px] leading-5 text-amber-900">
            该模型冻结节点：{model.temperature_nodes_eV.map((value) => value.toFixed(2)).join('、')} eV。请仅填写这些值；不启用连续温度插值。
          </p>
        )}
        {cr.draft.mode === 'quasineutral' && (
          <p className="rounded border border-amber-200 bg-amber-50 p-2 text-[11px] leading-5 text-amber-900">
            当前为准中性模式：开放 Te 扫描，ne 由各扫描点后端结果给出；固定电子密度 ne 扫描被拒绝（控制器与预检共用同一契约）。
          </p>
        )}
        {scanAxis === 'ne_m3' && cr.draft.mode === 'quasineutral' && (
          <p className="rounded border border-red-200 bg-red-50 p-2 text-[11px] leading-5 text-red-800">
            准中性模式不能扫描固定电子密度：ne 必须由各点求解结果给出，不能由用户指定扫描值。
          </p>
        )}
        <label className="block text-xs font-medium text-slate-700">
          扫描值（逗号或空格分隔，至少 2 个）
          <textarea
            name="scan-values"
            rows={3}
            value={valuesText}
            onChange={(event) => setValuesText(event.target.value)}
            className="workbench-input mt-1 block w-full font-mono text-xs"
          />
        </label>
        <button
          type="button"
          className="workbench-secondary w-full text-xs"
          onClick={() => setValuesText(scanDefaultValues(scanAxis, model, cr.draft.mode))}
        >
          恢复当前模型默认扫描值
        </button>
        {evaluation.issues.length > 0 ? (
          <ul className="list-disc space-y-0.5 rounded border border-red-200 bg-red-50 p-2 pl-5 text-[11px] text-red-800" aria-label="扫描预检错误">
            {evaluation.issues.map((issue) => <li key={issue}>{issue}</li>)}
          </ul>
        ) : planPreview ? (
          <div className="space-y-1 rounded border border-emerald-200 bg-emerald-50 p-2 text-[11px] leading-5 text-emerald-900" data-testid="cr-scan-plan-preview">
            <div>扫描预检通过：{planPreview.values.length} 个扫描点，全部通过模型约束与精确数值校验。</div>
            <div>计划模型：{planPreview.model_id} · scope={planPreview.model_scope} · {CR_MODE_LABELS[planPreview.base_request.mode]}</div>
            <div className="font-mono text-[10px]">
              请求值：{planPreview.requests.map((request) => planPreview.axis === 'te_eV' ? `Te=${numberToInput(request.te_eV ?? Number.NaN)}` : `ne=${numberToInput(request.ne_m3 ?? Number.NaN)}`).join('、')}
            </div>
            <div className="font-mono text-[10px] text-emerald-800">所有请求参数与结果输入将按原始数值校验，不使用显示格式化替换提交值。</div>
          </div>
        ) : null}
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            className="workbench-primary flex-1"
            disabled={pending || !evaluation.valid}
            onClick={() => { setSelectedScanValue(null); void controller.runCRScan(scanAxis, values) }}
          >
            {pending ? '顺序扫描中…' : `运行 ${values.length} 点扫描`}
          </button>
          {pending && (
            <button type="button" className="workbench-secondary text-xs" onClick={() => controller.cancelCRScan()}>
              停止浏览器等待
            </button>
          )}
        </div>
        {pending && activePlan && (
          <p className="text-[11px] text-slate-600" role="status">
            已完成 {points.length} / {activePlan.values.length} 点，失败 {failures.length} 点
            {scan.pending_value !== null ? `，正在计算 ${numberToInput(scan.pending_value)}` : ''}；停止浏览器等待不宣称服务器已取消当前点。
          </p>
        )}
        <ErrorAlert message={scan.error || cr.error} />
        <ErrorAlert message={cr.archive_action.error} />
      </div>

      <div className="min-w-0 space-y-3">
        {activePlan ? (
          <>
            <section className="workbench-card space-y-2 p-3">
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div>
                  <h2 className="text-sm font-semibold text-slate-900">扫描计划与执行状态</h2>
                  <p className="text-[11px] leading-5 text-slate-500">
                    模型 {activePlan.model_id} · 轴 {activePlan.axis === 'te_eV' ? 'Te (eV)' : 'ne (m⁻³)'} ·
                    {' '}{CR_MODE_LABELS[activePlan.base_request.mode]} · scope={activePlan.model_scope} ·
                    {' '}计划 {activePlan.values.length} 点 · 完成 {points.length} · 失败 {failures.length}
                    {scan.status === 'cancelled' ? ' · 已停止浏览器等待（当前点服务器可能继续，其余点未提交）' : ''}
                  </p>
                  <p className="text-[11px] text-slate-500">
                    起始 {scan.started_at ? new Date(scan.started_at).toLocaleString() : '—'} · 结束 {scan.finished_at ? new Date(scan.finished_at).toLocaleString() : '—'}
                  </p>
                </div>
                <div className="flex flex-wrap gap-1.5">
                  <InfoBadge tone={scan.status === 'valid' ? 'ok' : scan.status === 'failed' ? 'blocked' : scan.status === 'cancelled' ? 'warn' : 'neutral'}>
                    {scan.status === 'valid' ? '扫描完成' : scan.status === 'failed' ? '存在失败点' : scan.status === 'cancelled' ? '已停止浏览器等待' : scan.status === 'pending' ? '扫描进行中' : '未开始'}
                  </InfoBadge>
                  <button type="button" className="workbench-secondary px-2 py-1 text-[11px]" onClick={exportRecord} disabled={scan.status === 'idle'}>
                    导出扫描记录 JSON
                  </button>
                </div>
              </div>
              {scan.finished_at && cr.draft && (
                <p className="text-[11px] text-slate-500">
                  扫描记录保存了全部计划请求、每点实际请求参数、结果条件/观测身份、适用域、数值验收、失败与取消状态；当前草稿变化不会重写已完成点。
                </p>
              )}
              <ScanRelationshipChart
                plan={activePlan}
                points={points}
                failures={failures}
                selectedValue={selectedPoint?.value ?? selectedFailure?.value ?? null}
                onSelect={(value) => setSelectedScanValue(value)}
              />
            </section>

            <section className="workbench-card space-y-2 p-3">
              <h2 className="text-sm font-semibold text-slate-900">扫描点表格（当前计划 {activePlan.values.length} 点）</h2>
              <div className="overflow-x-auto">
                <table className="w-full border-collapse text-left text-[11px]" data-testid="cr-scan-table">
                  <thead className="bg-slate-50 text-slate-500">
                    <tr>
                      <th className="px-2 py-1.5">计划值</th>
                      <th className="px-2 py-1.5">状态</th>
                      <th className="px-2 py-1.5">Te (eV)</th>
                      <th className="px-2 py-1.5">ne (m⁻³)</th>
                      <th className="px-2 py-1.5">粒子分数</th>
                      <th className="px-2 py-1.5">数值验收</th>
                      <th className="px-2 py-1.5">适用域</th>
                      <th className="px-2 py-1.5">估计/错误</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {activePlan.values.map((value, index) => {
                      const point = completedByValue.get(value)
                      const failure = failuresByValue.get(value)
                      const status = statusFor(value)
                      const selected = selectedPoint?.value === value || selectedFailure?.value === value
                      const request = activePlan.requests[index]
                      return (
                        <tr
                          key={value}
                          className={`cursor-pointer align-top hover:bg-slate-50 ${selected ? 'bg-[#e8f2f2]' : ''}`}
                          onClick={() => setSelectedScanValue(value)}
                        >
                          <td className="px-2 py-1.5 font-mono">{numberToInput(value)}</td>
                          <td className="px-2 py-1.5">
                            <InfoBadge tone={status === 'completed' ? 'ok' : status === 'failed' ? 'blocked' : status === 'pending' ? 'neutral' : 'warn'}>
                              {statusLabels[status]}
                            </InfoBadge>
                          </td>
                          <td className="px-2 py-1.5 font-mono">{point ? numberToInput(point.te_eV) : request.te_eV !== undefined ? numberToInput(request.te_eV) : '—'}</td>
                          <td className="px-2 py-1.5 font-mono">{point ? point.ne_m3.toExponential(4) : '—'}</td>
                          <td className="px-2 py-1.5 font-mono">
                            {point ? Object.entries(point.result.fractions).map(([species, fraction]) => (
                              <div key={species}>{species}: {fraction.toExponential(3)}</div>
                            )) : '—'}
                          </td>
                          <td className="px-2 py-1.5">
                            {point ? (
                              <InfoBadge tone={solverAcceptancePassed(point.result) ? 'ok' : 'blocked'}>
                                {solverAcceptancePassed(point.result) ? '通过' : '未通过'}
                              </InfoBadge>
                            ) : '—'}
                          </td>
                          <td className="px-2 py-1.5 text-[10px]">
                            {point ? (CR_STATUS_LABELS[point.result.applicability_status] ?? point.result.applicability_status) : '—'}
                          </td>
                          <td className="px-2 py-1.5 text-[10px] leading-4 text-slate-600">
                            {point ? `谱线 ${point.result.line_count} · obs ${point.result.observation_identity.slice(0, 10)}…` : failure ? <span className="text-red-700">{failure.error}</span> : status === 'pending' ? '等待后端返回' : status === 'cancelled' ? '浏览器停止等待；服务器当前点可能继续' : '未提交'}
                          </td>
                        </tr>
                      )
                    })}
                  </tbody>
                </table>
              </div>
            </section>

            {selectedPoint && (
              <section className="workbench-card space-y-2 p-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <h2 className="text-sm font-semibold text-slate-900">所选扫描点光谱</h2>
                    <p className="text-[11px] text-slate-500">
                      计划值 {numberToInput(selectedPoint.value)} · Te {numberToInput(selectedPoint.te_eV)} eV · ne {selectedPoint.ne_m3.toExponential(4)} m⁻³
                    </p>
                  </div>
                  <div className="flex flex-wrap gap-1">
                    {([['source', '理论源谱'], ['instrument', '虚拟仪器谱']] as Array<[ChartMode, string]>).map(([mode, label]) => (
                      <button key={mode} type="button" className="workbench-task text-xs" aria-pressed={scanChartMode === mode} onClick={() => setScanChartMode(mode)}>{label}</button>
                    ))}
                    <button type="button" className="workbench-secondary px-2 py-0.5 text-[11px]" onClick={() => { controller.loadCRResult(selectedPoint.result); onOpenCRSimulation() }}>
                      加载到 CR 工作区
                    </button>
                  </div>
                </div>
                <CRResultStatusStrip result={selectedPoint.result} model={modelById(catalog, selectedPoint.result.model_id)} />
                <SpectrumChart
                  x={scanChartMode === 'source' ? selectedPoint.result.theory_wavelength_nm : selectedPoint.result.instrument_pixel_nm}
                  series={[{
                    name: scanChartMode === 'source' ? '理论源谱（真空）' : '虚拟仪器期望计数（未标定）',
                    data: scanChartMode === 'source' ? selectedPoint.result.theory_radiance_W_m2_sr_nm : selectedPoint.result.instrument_expected_counts,
                    color: scanChartMode === 'source' ? '#184b54' : '#c2410c',
                  }]}
                  xLabel={scanChartMode === 'source' ? '真空波长 / nm' : '真空像素中心 / nm'}
                  yLabel={scanChartMode === 'source' ? '光谱辐射亮度 / W·m⁻²·sr⁻¹·nm⁻¹' : '期望计数（未标定）'}
                  physicalXAxis
                  height={330}
                  ariaLabel="扫描点光谱"
                />
              </section>
            )}
            {selectedFailure && !selectedPoint && (
              <section className="rounded border border-red-200 bg-red-50 p-3 text-xs text-red-800" role="alert">
                扫描值 {numberToInput(selectedFailure.value)} 计算失败：{selectedFailure.error}
                <div className="mt-1 font-mono text-[10px]">请求：{JSON.stringify(selectedFailure.request)}</div>
              </section>
            )}
          </>
        ) : (
          <section className="workbench-card p-6 text-xs text-slate-600">
            <h2 className="text-sm font-semibold text-slate-900">尚未运行参数扫描</h2>
            <p className="mt-1 leading-5">
              在左侧确认扫描轴和值后运行。每个点都会调用真实研究计算；扫描支持固定密度 Te / ne 与准中性 Te，结果会保留计划、实际完成点、失败点和取消状态。
            </p>
          </section>
        )}
      </div>
    </div>
  )
}
