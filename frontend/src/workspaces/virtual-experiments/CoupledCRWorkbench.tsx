import { useEffect, useRef, useState } from 'react'
import type { ApiRequest, ApiResponse } from '../../api/generated/api.generated.ts'
import { coupledCrApi } from '../../api/services/coupledCr.ts'
import { ErrorAlert, InfoBadge, MetricCard } from '../../components/shared/StatusBanner.tsx'
import { Field } from '../../components/forms/Field.tsx'
import { CRResearchPanel } from './CRResearchPanel.tsx'

type SimulateRequest = ApiRequest<'POST /api/scene-lab/virtual/coupled-cr/simulate'>
type SimulateResponse = ApiResponse<'POST /api/scene-lab/virtual/coupled-cr/simulate'>
type ScanRequest = ApiRequest<'POST /api/scene-lab/virtual/coupled-cr/scan'>
type ScanResponse = ApiResponse<'POST /api/scene-lab/virtual/coupled-cr/scan'>
type SensitivityRequest = ApiRequest<'POST /api/scene-lab/virtual/coupled-cr/sensitivity'>
type SensitivityResponse = ApiResponse<'POST /api/scene-lab/virtual/coupled-cr/sensitivity'>
type JointRequest = ApiRequest<'POST /api/scene-lab/virtual/coupled-cr/joint'>
type JointResponse = ApiResponse<'POST /api/scene-lab/virtual/coupled-cr/joint'>
type StatusResponse = ApiResponse<'GET /api/scene-lab/virtual/coupled-cr/status'>
type RunListResponse = ApiResponse<'GET /api/scene-lab/virtual/coupled-cr/runs'>
type ReplayResponse = ApiResponse<'POST /api/scene-lab/virtual/coupled-cr/runs/{run_id}/replay'>

type OperationKind = 'simulate' | 'scan' | 'sensitivity' | 'joint'
type ResultView =
  | { kind: 'simulate'; data: SimulateResponse }
  | { kind: 'scan'; data: ScanResponse }
  | { kind: 'sensitivity'; data: SensitivityResponse }
  | { kind: 'joint'; data: JointResponse }

type RequestStatus = 'idle' | 'pending' | 'valid' | 'stale' | 'failed' | 'cancelled'

type TheoryPreset = 'synthetic_two_level' | 'atm01_ar_coupled_23state' | 'atm01_ar_coupled_23state_lxcat_p1'

interface FormState {
  preset: TheoryPreset
  mode: 'steady' | 'transient'
  electronTemperature: string
  electronDensity: string
  pulseDuration: string
  afterglowDuration: string
  exposureStart: string
  exposureEnd: string
  noisySeed: string
  scanAxis: ScanRequest['axis']
  scanValues: string
  noiseStd: string
  jointKind: JointRequest['joint_kind']
  saveArtifact: boolean
}

const INITIAL_FORM: FormState = {
  preset: 'synthetic_two_level',
  mode: 'steady',
  electronTemperature: '2.2',
  electronDensity: '1e17',
  pulseDuration: '0.2',
  afterglowDuration: '1.0',
  exposureStart: '0.0',
  exposureEnd: '0.2',
  noisySeed: '',
  scanAxis: 'electron_temperature_eV',
  scanValues: '2.0, 2.2, 2.4',
  noiseStd: '50',
  jointKind: 'multiwindow',
  saveArtifact: false,
}

function parseValues(text: string): number[] {
  return text.split(/[,\s]+/).map((item) => item.trim()).filter(Boolean).map(Number)
}

function buildSimulateRequest(form: FormState): SimulateRequest {
  const request: SimulateRequest = {
    preset: form.preset,
    mode: form.mode,
    electron_temperature_eV: Number(form.electronTemperature),
    electron_density_m3: Number(form.electronDensity),
    noisy_seed: form.noisySeed.trim() === '' ? null : Number(form.noisySeed),
    save_artifact: form.saveArtifact,
  }
  if (form.mode === 'transient') {
    return {
      ...request,
      pulse_duration_s: Number(form.pulseDuration),
      afterglow_duration_s: Number(form.afterglowDuration),
      exposure_start_s: Number(form.exposureStart),
      exposure_end_s: Number(form.exposureEnd),
    }
  }
  return request
}

function buildScanRequest(form: FormState): ScanRequest {
  return {
    ...buildSimulateRequest(form),
    axis: form.scanAxis,
    values: parseValues(form.scanValues),
  }
}

function buildSensitivityRequest(form: FormState): SensitivityRequest {
  const base: SensitivityRequest = {
    preset: form.preset,
    mode: form.mode,
    electron_temperature_eV: Number(form.electronTemperature),
    electron_density_m3: Number(form.electronDensity),
    observation_noise_std_counts: form.noiseStd.trim() === '' ? null : Number(form.noiseStd),
    save_artifact: form.saveArtifact,
  }
  if (form.mode === 'transient') {
    return {
      ...base,
      pulse_duration_s: Number(form.pulseDuration),
      afterglow_duration_s: Number(form.afterglowDuration),
      exposure_start_s: Number(form.exposureStart),
      exposure_end_s: Number(form.exposureEnd),
    }
  }
  return base
}

function buildJointRequest(form: FormState): JointRequest {
  return {
    joint_kind: form.jointKind,
    electron_temperature_eV: Number(form.electronTemperature),
    electron_density_m3: Number(form.electronDensity),
    max_evaluations: 180,
    save_artifact: form.saveArtifact,
  }
}

function isAbortError(error: unknown): boolean {
  return error instanceof DOMException && error.name === 'AbortError'
}

export function CoupledCRWorkbench() {
  const [status, setStatus] = useState<StatusResponse | null>(null)
  const [statusError, setStatusError] = useState<string | null>(null)
  const [form, setForm] = useState<FormState>(INITIAL_FORM)
  const [requestStatus, setRequestStatus] = useState<RequestStatus>('idle')
  const [error, setError] = useState<string | null>(null)
  const [result, setResult] = useState<ResultView | null>(null)
  const [runs, setRuns] = useState<RunListResponse | null>(null)
  const [replay, setReplay] = useState<ReplayResponse | null>(null)
  const sequence = useRef(0)
  const replaySequence = useRef(0)
  const controllerRef = useRef<AbortController | null>(null)
  const replayControllerRef = useRef<AbortController | null>(null)

  useEffect(() => {
    const controller = new AbortController()
    coupledCrApi.getStatus({ signal: controller.signal })
      .then((payload) => { if (!controller.signal.aborted) setStatus(payload) })
      .catch((err) => {
        if (!controller.signal.aborted) {
          setStatusError(err instanceof Error ? err.message : String(err))
        }
      })
    return () => controller.abort()
  }, [])

  useEffect(() => () => {
    controllerRef.current?.abort()
    replayControllerRef.current?.abort()
  }, [])

  const refreshRuns = async () => {
    try {
      setRuns(await coupledCrApi.listRuns())
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    }
  }

  useEffect(() => {
    const controller = new AbortController()
    coupledCrApi.listRuns({ signal: controller.signal })
      .then((payload) => { if (!controller.signal.aborted) setRuns(payload) })
      .catch((err) => {
        if (!controller.signal.aborted) {
          setError(err instanceof Error ? err.message : String(err))
        }
      })
    return () => controller.abort()
  }, [])

  const updateForm = (patch: Partial<FormState>) => {
    setForm((prev) => ({ ...prev, ...patch }))
    if (requestStatus === 'pending') {
      sequence.current += 1
      controllerRef.current?.abort()
      controllerRef.current = null
      setResult(null)
      setRequestStatus('stale')
      return
    }
    if (requestStatus === 'valid') {
      setRequestStatus('stale')
      setResult(null)
    }
    if (requestStatus === 'cancelled' || requestStatus === 'failed') {
      setRequestStatus('idle')
      setError(null)
    }
  }

  const run = async (kind: OperationKind) => {
    const mySequence = ++sequence.current
    controllerRef.current?.abort()
    const controller = new AbortController()
    controllerRef.current = controller
    setRequestStatus('pending')
    setError(null)
    setReplay(null)
    try {
      let payload: ResultView
      if (kind === 'simulate') {
        payload = {
          kind,
          data: await coupledCrApi.simulate(buildSimulateRequest(form), {
            signal: controller.signal,
          }),
        }
      } else if (kind === 'scan') {
        payload = {
          kind,
          data: await coupledCrApi.scan(buildScanRequest(form), {
            signal: controller.signal,
          }),
        }
      } else if (kind === 'sensitivity') {
        payload = {
          kind,
          data: await coupledCrApi.sensitivity(buildSensitivityRequest(form), {
            signal: controller.signal,
          }),
        }
      } else {
        payload = {
          kind,
          data: await coupledCrApi.joint(buildJointRequest(form), {
            signal: controller.signal,
          }),
        }
      }
      if (mySequence !== sequence.current) return
      setResult(payload)
      setRequestStatus('valid')
      if (form.saveArtifact) void refreshRuns()
    } catch (err) {
      if (mySequence !== sequence.current) return
      if (isAbortError(err)) {
        setRequestStatus('cancelled')
        setResult(null)
        return
      }
      setRequestStatus('failed')
      setError(err instanceof Error ? err.message : String(err))
    }
  }

  const cancel = () => {
    sequence.current += 1
    controllerRef.current?.abort()
    controllerRef.current = null
    setRequestStatus('cancelled')
    setResult(null)
  }

  const replayRun = async (runId: string) => {
    const mySequence = ++replaySequence.current
    replayControllerRef.current?.abort()
    const controller = new AbortController()
    replayControllerRef.current = controller
    setReplay(null)
    try {
      const payload = await coupledCrApi.replay(runId, { signal: controller.signal })
      if (mySequence !== replaySequence.current) return
      setReplay(payload)
    } catch (err) {
      if (mySequence !== replaySequence.current || isAbortError(err)) return
      setError(err instanceof Error ? err.message : String(err))
    }
  }

  const capability = status?.capability as Record<string, unknown> | undefined
  const presetOptions = Array.isArray(capability?.preset_options)
    ? capability.preset_options as Array<Record<string, unknown>>
    : []
  const p1PresetAvailable = presetOptions.some(
    (item) => item.id === 'atm01_ar_coupled_23state_lxcat_p1',
  )
  const activePresetInfo = presetOptions.find((item) => item.id === form.preset)
  const activePresetLabel = typeof activePresetInfo?.label === 'string'
    ? activePresetInfo.label
    : form.preset === 'atm01_ar_coupled_23state_lxcat_p1'
      ? 'Ar I/Ar II 23 态 P1 LXCat 来源预设（本地数据/E3）'
      : form.preset === 'atm01_ar_coupled_23state'
        ? 'Ar I/Ar II 23 态耦合理论预设'
        : '三能级合成夹具'

  return (
    <div className="space-y-4">
      <CRResearchPanel />
      <div className="workbench-card flex flex-wrap items-center justify-between gap-2 text-xs">
        <div className="flex flex-wrap items-center gap-2">
          <InfoBadge tone="ok">仅合成 E3</InfoBadge>
          <InfoBadge tone="warn">层 D BLOCKED</InfoBadge>
          <span className="text-slate-600">
            既有耦合 CR 工作台：Ar 理论预设为参数化假设的 E2/E3 理论计算，三能级夹具保留用于软件测试；不接入真实动力学数据，不重算前端科学量。
          </span>
        </div>
        {capability && (
          <span className="font-mono text-[11px] text-slate-500">
            {String(capability.capability_id)}
          </span>
        )}
      </div>
      <ErrorAlert message={statusError ?? error} />

      <div className="workbench-card grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Field label="计算预设">
          <select
            aria-label="耦合 CR 计算预设"
            className="workbench-input text-xs"
            value={form.preset}
            onChange={(e) => updateForm({ preset: e.target.value as TheoryPreset })}
          >
            <option value="atm01_ar_coupled_23state">Ar I/Ar II 23 态耦合理论预设（假设/E2-E3）</option>
            {p1PresetAvailable && (
              <option value="atm01_ar_coupled_23state_lxcat_p1">
                Ar I/Ar II 23 态 P1 LXCat 来源预设（本地数据/E3）
              </option>
            )}
            <option value="synthetic_two_level">三能级合成夹具（软件测试）</option>
          </select>
        </Field>
        <Field label="时间工况">
          <select
            aria-label="时间工况"
            className="workbench-input text-xs"
            value={form.mode}
            onChange={(e) => updateForm({ mode: e.target.value as FormState['mode'] })}
          >
            <option value="steady">稳态</option>
            <option value="transient">时间门控（脉冲 + 余辉）</option>
          </select>
        </Field>
        <Field label="电子温度 T_e (eV)">
          <input
            aria-label="合成 CR 电子温度 T_e (eV)"
            className="workbench-input text-xs"
            value={form.electronTemperature}
            onChange={(e) => updateForm({ electronTemperature: e.target.value })}
          />
        </Field>
        <Field label="电子密度 n_e (m⁻³)">
          <input
            aria-label="合成 CR 电子密度 n_e (m⁻³)"
            className="workbench-input text-xs"
            value={form.electronDensity}
            onChange={(e) => updateForm({ electronDensity: e.target.value })}
          />
        </Field>
        <Field label="噪声种子（可空）">
          <input
            aria-label="合成 CR 噪声种子"
            className="workbench-input text-xs"
            value={form.noisySeed}
            onChange={(e) => updateForm({ noisySeed: e.target.value })}
          />
        </Field>
        {form.mode === 'transient' && (
          <>
            <Field label="脉冲时长 (s)">
              <input
                aria-label="脉冲时长 (s)"
                className="workbench-input text-xs"
                value={form.pulseDuration}
                onChange={(e) => updateForm({ pulseDuration: e.target.value })}
              />
            </Field>
            <Field label="余辉时长 (s)">
              <input
                aria-label="余辉时长 (s)"
                className="workbench-input text-xs"
                value={form.afterglowDuration}
                onChange={(e) => updateForm({ afterglowDuration: e.target.value })}
              />
            </Field>
            <Field label="曝光窗口起点 (s)">
              <input
                aria-label="曝光窗口起点 (s)"
                className="workbench-input text-xs"
                value={form.exposureStart}
                onChange={(e) => updateForm({ exposureStart: e.target.value })}
              />
            </Field>
            <Field label="曝光窗口终点 (s)">
              <input
                aria-label="曝光窗口终点 (s)"
                className="workbench-input text-xs"
                value={form.exposureEnd}
                onChange={(e) => updateForm({ exposureEnd: e.target.value })}
              />
            </Field>
          </>
        )}
        <Field label="扫描轴">
          <select
            aria-label="耦合 CR 扫描轴"
            className="workbench-input text-xs"
            value={form.scanAxis}
            onChange={(e) => updateForm({ scanAxis: e.target.value as ScanRequest['axis'] })}
          >
            <option value="electron_temperature_eV">electron_temperature_eV</option>
            <option value="electron_density_m3">electron_density_m3</option>
            <option value="pulse_duration_s">pulse_duration_s</option>
          </select>
        </Field>
        <Field label="扫描取值（逗号分隔）">
          <input
            aria-label="耦合 CR 扫描取值"
            className="workbench-input text-xs"
            value={form.scanValues}
            onChange={(e) => updateForm({ scanValues: e.target.value })}
          />
        </Field>
        <Field label="观测噪声标准差（可空）">
          <input
            aria-label="灵敏度观测噪声标准差"
            className="workbench-input text-xs"
            value={form.noiseStd}
            onChange={(e) => updateForm({ noiseStd: e.target.value })}
          />
        </Field>
        <Field label="联合诊断类型">
          <select
            aria-label="联合诊断类型"
            className="workbench-input text-xs"
            value={form.jointKind}
            onChange={(e) =>
              updateForm({ jointKind: e.target.value as JointRequest['joint_kind'] })
            }
          >
            <option value="multiwindow">脉冲/余辉多窗口</option>
            <option value="multiband">双波段联合</option>
          </select>
        </Field>
        <div className="flex items-end">
          <label className="flex items-center gap-2 text-xs text-slate-700">
            <input
              type="checkbox"
              aria-label="归档本次耦合 CR 运行"
              checked={form.saveArtifact}
              onChange={(e) => updateForm({ saveArtifact: e.target.checked })}
            />
            归档本次运行
          </label>
        </div>
      </div>

      <div className="workbench-card flex flex-wrap items-center gap-2 text-xs text-slate-600">
        <InfoBadge tone={form.preset !== 'synthetic_two_level' ? 'ok' : 'warn'}>
          {activePresetLabel}
        </InfoBadge>
        <span>
          当前预设：<span className="font-mono">{form.preset}</span>
          {activePresetInfo?.state_count ? `；状态数 ${String(activePresetInfo.state_count)}` : ''}
          {typeof activePresetInfo?.evidence_label === 'string'
            ? `；${activePresetInfo.evidence_label}`
            : '；全部为理论/合成结果，不代表实验验证'}
        </span>
      </div>

      <div className="flex flex-wrap items-center gap-2">
        <button
          type="button"
          className="rounded-md bg-[#184b54] px-3 py-2 text-xs font-medium text-white disabled:opacity-50"
          disabled={requestStatus === 'pending'}
          onClick={() => void run('simulate')}
        >
          运行合成模拟
        </button>
        <button
          type="button"
          className="workbench-secondary text-xs"
          disabled={requestStatus === 'pending'}
          onClick={() => void run('scan')}
        >
          运行参数扫描
        </button>
        <button
          type="button"
          className="workbench-secondary text-xs"
          disabled={requestStatus === 'pending'}
          onClick={() => void run('sensitivity')}
        >
          运行灵敏度分析
        </button>
        <button
          type="button"
          className="workbench-secondary text-xs"
          disabled={requestStatus === 'pending' || form.preset !== 'synthetic_two_level'}
          title={form.preset === 'synthetic_two_level' ? undefined : '联合反演当前仅支持三能级测试夹具'}
          onClick={() => void run('joint')}
        >
          运行联合反演（三能级夹具）
        </button>
        {requestStatus === 'pending' && (
          <button type="button" className="workbench-secondary text-xs" onClick={cancel}>
            取消请求
          </button>
        )}
        {requestStatus === 'pending' && <span role="status" className="text-xs">正在计算…</span>}
        {requestStatus === 'stale' && (
          <span role="status" className="text-xs text-amber-700">
            耦合 CR 结果已过期，请重新运行。
          </span>
        )}
        {requestStatus === 'cancelled' && (
          <span role="status" className="text-xs text-slate-600">请求已取消，旧响应将被忽略。</span>
        )}
      </div>

      {requestStatus === 'valid' && result?.kind === 'simulate' && (
        <div className="workbench-card space-y-3">
          <div className="flex flex-wrap items-center gap-2">
            <h3 className="text-sm font-semibold text-slate-900">合成观测结果</h3>
            <InfoBadge tone="ok">{result.data.evidence_level ?? 'E3'}</InfoBadge>
            <InfoBadge>{result.data.preset ?? 'synthetic_two_level'}</InfoBadge>
            {result.data.run_id && <InfoBadge>run {result.data.run_id}</InfoBadge>}
          </div>
          <div className="grid gap-3 sm:grid-cols-3">
            <MetricCard label="工况" value={result.data.mode} />
            <MetricCard label="实验身份" value={result.data.experiment_id} />
            <MetricCard label="像素数" value={String(result.data.expected_counts.length)} />
          </div>
          <p className="break-all font-mono text-[11px] text-slate-500">
            {result.data.spec_identity_sha256}
          </p>
          {result.data.state_ids && result.data.populations_m3 && (
            <div className="overflow-auto rounded border border-slate-200 bg-slate-50 p-2">
              <p className="mb-1 text-[11px] text-slate-600">
                后端返回的末态布居原始值（m⁻³，未在前端二次计算）
              </p>
              <table className="w-full text-left text-[11px]">
                <thead>
                  <tr className="text-slate-500">
                    <th className="pr-3">状态</th>
                    <th>布居密度</th>
                  </tr>
                </thead>
                <tbody>
                  {result.data.state_ids.map((stateId, index) => {
                    const rows = result.data.populations_m3 ?? []
                    const finalRow = rows.length > 0 ? (rows[rows.length - 1] ?? []) : []
                    return (
                      <tr key={stateId}>
                        <td className="pr-3 font-mono">{stateId}</td>
                        <td className="font-mono">{String(finalRow[index] ?? '')}</td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
          )}
          <pre className="max-h-52 overflow-auto rounded border border-slate-200 bg-slate-50 p-2 text-[11px]">
            {JSON.stringify({
              pixel_centers_nm: result.data.pixel_centers_nm.slice(0, 6),
              expected_counts: result.data.expected_counts.slice(0, 6),
              sampled_counts: result.data.sampled_counts.slice(0, 6),
              sample_times_s: result.data.sample_times_s,
              state_ids: result.data.state_ids,
            }, null, 2)}
          </pre>
        </div>
      )}

      {requestStatus === 'valid' && result?.kind === 'scan' && (
        <div className="workbench-card space-y-3">
          <div className="flex flex-wrap items-center gap-2">
            <h3 className="text-sm font-semibold text-slate-900">参数扫描结果</h3>
            <InfoBadge tone="ok">E3</InfoBadge>
            <InfoBadge>{result.data.preset ?? 'synthetic_two_level'}</InfoBadge>
            {result.data.run_id && <InfoBadge>run {result.data.run_id}</InfoBadge>}
          </div>
          <MetricCard label="扫描轴" value={`${result.data.axis_name} (${result.data.axis_unit})`} />
          <p className="break-all font-mono text-[11px] text-slate-500">
            dataset {result.data.dataset_id}
          </p>
          <ul className="space-y-1 text-xs">
            {result.data.axis_values.map((value, index) => (
              <li key={`${value}-${index}`}>
                {String(value)}：{result.data.success_mask[index] ? '成功' : '失败'}
                {result.data.failure_reasons[index] ? ` — ${result.data.failure_reasons[index]}` : ''}
              </li>
            ))}
          </ul>
        </div>
      )}

      {requestStatus === 'valid' && result?.kind === 'sensitivity' && (
        <div className="workbench-card space-y-3">
          <div className="flex flex-wrap items-center gap-2">
            <h3 className="text-sm font-semibold text-slate-900">灵敏度与不确定度</h3>
            <InfoBadge tone="ok">E3</InfoBadge>
            <InfoBadge>{result.data.preset ?? 'synthetic_two_level'}</InfoBadge>
            {result.data.run_id && <InfoBadge>run {result.data.run_id}</InfoBadge>}
          </div>
          <div className="grid gap-3 sm:grid-cols-4">
            <MetricCard label="有效秩" value={`${result.data.effective_rank} / ${result.data.parameter_names.length}`} />
            <MetricCard label="局部满秩" value={result.data.is_data_locally_full_rank ? '是' : '否'} />
            <MetricCard label="条件数" value={result.data.condition_number_finite ? String(result.data.condition_number) : 'inf'} />
            <MetricCard label="观测噪声" value={result.data.observation_noise_status} />
          </div>
          <div className="flex flex-wrap gap-2 text-xs">
            {result.data.line_coverage_status.map((item, index) => (
              <InfoBadge key={`${item}-${index}`} tone={item === 'covered' ? 'ok' : 'warn'}>
                {result.data.line_transition_ids[index]}: {item}
              </InfoBadge>
            ))}
          </div>
          <ul className="space-y-1 text-xs">
            {Object.entries(result.data.uncertainty_sources).map(([name, source]) => (
              <li key={name}>
                {name}：{source.status}（{source.method}）
              </li>
            ))}
          </ul>
          <p className="text-xs text-slate-600">{result.data.locality_caveat}</p>
        </div>
      )}

      {requestStatus === 'valid' && result?.kind === 'joint' && (
        <div className="workbench-card space-y-3">
          <div className="flex flex-wrap items-center gap-2">
            <h3 className="text-sm font-semibold text-slate-900">多时域联合诊断</h3>
            <InfoBadge tone="ok">E3</InfoBadge>
            {result.data.run_id && <InfoBadge>run {result.data.run_id}</InfoBadge>}
          </div>
          <div className="grid gap-3 sm:grid-cols-4">
            <MetricCard label="联合类型" value={result.data.joint_kind} />
            <MetricCard label="联合接受" value={result.data.joint.accepted ? '是' : '否'} />
            <MetricCard label="联合诊断结论" value={result.data.joint.verdict} />
            <MetricCard label="联合有效秩" value={String(result.data.joint.data_effective_rank)} />
          </div>
          <pre className="max-h-52 overflow-auto rounded border border-slate-200 bg-slate-50 p-2 text-[11px]">
            {JSON.stringify({
              estimated_physical: result.data.joint.estimated_physical,
              rejection_reasons: result.data.joint.rejection_reasons,
              singles: Object.fromEntries(Object.entries(result.data.singles).map(([id, item]) => [
                id, { accepted: item.accepted, verdict: item.verdict, rank: item.data_effective_rank },
              ])),
              temporal_overlap_caveat: result.data.temporal_overlap_caveat,
            }, null, 2)}
          </pre>
        </div>
      )}

      <div className="workbench-card space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="text-sm font-semibold text-slate-900">耦合 CR 归档与重放</h3>
          <button type="button" className="workbench-secondary text-xs" onClick={() => void refreshRuns()}>
            刷新归档
          </button>
        </div>
        {runs && runs.runs.length > 0 ? (
          <ul className="space-y-1 text-xs">
            {runs.runs.map((entry) => (
              <li key={entry.run_id} className="flex flex-wrap items-center justify-between gap-2">
                <span>
                  <InfoBadge>{entry.kind}</InfoBadge>{' '}
                  <span className="font-mono">{entry.run_id}</span>{' '}
                  {entry.archived_at}
                </span>
                <button
                  type="button"
                  className="workbench-secondary text-xs"
                  onClick={() => void replayRun(entry.run_id)}
                >
                  重放校验
                </button>
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-xs text-slate-500">尚无已归档的合成耦合 CR 运行。</p>
        )}
        {replay && (
          <div role="status" className="text-xs">
            <InfoBadge tone={replay.replay_matched ? 'ok' : 'blocked'}>
              {replay.replay_matched ? '确定性重放一致' : '重放摘要不一致'}
            </InfoBadge>{' '}
            <span className="font-mono">{replay.run_id}</span>
          </div>
        )}
        {runs && (
          <p className="font-mono text-[11px] text-slate-500">{runs.root_relative_path}</p>
        )}
      </div>
    </div>
  )
}
