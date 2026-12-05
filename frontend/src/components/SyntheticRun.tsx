import { useState } from 'react'
import type {
  RunArtifactResult,
  RunBackupResult,
  RunRestoreResult,
  RunResultResponse,
  SyntheticRunRequest,
} from '../types'
import { SpectrumChart } from './SpectrumChart'
import { ScanHeatmap } from './ScanHeatmap'

const DEFAULTS: SyntheticRunRequest = {
  seed: 0,
  wavelength_min_nm: 730,
  wavelength_max_nm: 770,
  sample_count: 401,
  line_center_nm: 750,
  line_sigma_pm: 150,
  tau_scale: 0.2,
  scan_center_count: 9,
  trigger_count: 3,
  repeat_count: 2,
  time_bin_count: 4,
  time_bin_width_s: 0.25,
  trigger_interval_s: 1.0,
}

function Row({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <label className="flex flex-col gap-1 text-sm text-slate-700">
      <span>{label}</span>
      {children}
    </label>
  )
}

export function SyntheticRun() {
  const [form, setForm] = useState<SyntheticRunRequest>(DEFAULTS)
  const [result, setResult] = useState<RunResultResponse | null>(null)
  const [triggerIndex, setTriggerIndex] = useState(0)
  const [artifact, setArtifact] = useState<RunArtifactResult | null>(null)
  const [backup, setBackup] = useState<RunBackupResult | null>(null)
  const [restore, setRestore] = useState<RunRestoreResult | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const set = (key: keyof SyntheticRunRequest) => (e: React.ChangeEvent<HTMLInputElement>) =>
    setForm({ ...form, [key]: Number(e.target.value) })

  const num = (key: keyof SyntheticRunRequest, step: string) => (
    <input
      type="number"
      step={step}
      value={form[key]}
      onChange={set(key)}
      className="rounded border border-slate-300 px-2 py-1 font-mono text-sm"
    />
  )

  const post = async <T,>(url: string, body: unknown): Promise<T> => {
    const res = await fetch(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    })
    if (!res.ok) throw new Error(`后端返回 ${res.status}`)
    return (await res.json()) as T
  }

  const run = async () => {
    setBusy(true)
    setError(null)
    setArtifact(null)
    setBackup(null)
    setRestore(null)
    try {
      setResult(await post<RunResultResponse>('/api/run/execute', form))
      setTriggerIndex(0)
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setBusy(false)
    }
  }

  const runId = result?.run_id ?? null

  const onValidate = async () => {
    if (!runId) return
    setArtifact(await post<RunArtifactResult>('/api/run/validate-artifact', { run_id: runId }))
  }
  const onBackup = async () => {
    if (!runId) return
    setBackup(await post<RunBackupResult>('/api/run/backup', { run_id: runId }))
  }
  const onRestore = async () => {
    if (!runId) return
    setRestore(await post<RunRestoreResult>('/api/run/restore', { run_id: runId }))
  }

  // Shape is read back from the artifact, not from the form: the form may have been edited
  // after the run, and the displayed shape must describe what was actually written.
  const scanShape =
    result && result.scan_counts.length > 0
      ? [
          result.scan_counts.length,
          result.scan_counts[0]?.length ?? 0,
          result.scan_counts[0]?.[0]?.length ?? 0,
          result.scan_counts[0]?.[0]?.[0]?.length ?? 0,
        ].join(' × ')
      : '—'

  const timeBinLabels = result ? result.scan_time_bins_s.map((t) => `${(t * 1000).toFixed(1)} ms`) : []
  const triggerLabels = result ? result.scan_trigger_times_s.map((t) => `${t.toFixed(2)} s`) : []
  // ``scan_accumulated_counts`` is authoritative (sum over repeats only). Show one trigger
  // slice as-is; never re-aggregate in the browser, or the chart would show a quantity the
  // receipt does not bind.
  const triggerCount = result?.scan_accumulated_counts.length ?? 0
  const selectedTrigger = triggerCount > 0 ? Math.min(triggerIndex, triggerCount - 1) : 0
  const accumulatedSlice = triggerCount > 0 ? result!.scan_accumulated_counts[selectedTrigger] : []

  return (
    <div className="space-y-6">
      <section className="rounded border border-slate-200 bg-white p-5">
        <h2 className="mb-1 text-base font-medium">合成运行（D6 · RunSpec）</h2>
        <p className="mb-4 text-xs text-slate-500">
          生成 synthetic run 产物（receipt / manifest / NPZ），可验证、便携备份与恢复；非科学验证。
        </p>
        <div className="grid grid-cols-2 gap-4 md:grid-cols-3">
          <Row label="随机种子 seed">{num('seed', '1')}</Row>
          <Row label="波长下限 / nm">{num('wavelength_min_nm', '1')}</Row>
          <Row label="波长上限 / nm">{num('wavelength_max_nm', '1')}</Row>
          <Row label="采样点数">{num('sample_count', '100')}</Row>
          <Row label="线中心 / nm">{num('line_center_nm', '1')}</Row>
          <Row label="线宽 σ / pm">{num('line_sigma_pm', '1')}</Row>
          <Row label="光学厚度 τ">{num('tau_scale', '0.01')}</Row>
          <Row label="扫描中心数">{num('scan_center_count', '1')}</Row>
          <Row label="触发数">{num('trigger_count', '1')}</Row>
          <Row label="重复数">{num('repeat_count', '1')}</Row>
          <Row label="时间箱数">{num('time_bin_count', '1')}</Row>
          <Row label="时间箱宽 / s">{num('time_bin_width_s', '0.05')}</Row>
          <Row label="触发间隔 / s">{num('trigger_interval_s', '0.1')}</Row>
        </div>
        <button
          type="button"
          onClick={run}
          disabled={busy}
          className="mt-4 rounded bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-50"
        >
          {busy ? '运行中…' : '运行 synthetic run'}
        </button>
        {error && <p className="mt-3 text-sm text-red-600">错误：{error}</p>}
      </section>

      {result && (
        <section className="rounded border border-slate-200 bg-white p-5">
          <h2 className="mb-2 text-base font-medium">结果</h2>
          <div className="mb-4 grid grid-cols-2 gap-2 text-sm md:grid-cols-4">
            <div className="rounded bg-slate-50 p-2">
              <div className="text-xs text-slate-500">状态</div>
              <div className={result.status === 'valid' ? 'text-emerald-600' : 'text-red-600'}>
                {result.status}
                {result.reason_code ? `（${result.reason_code}）` : ''}
              </div>
            </div>
            <div className="rounded bg-slate-50 p-2">
              <div className="text-xs text-slate-500">产物数</div>
              <div>{result.artifact_count}</div>
            </div>
            <div className="rounded bg-slate-50 p-2">
              <div className="text-xs text-slate-500">扫描形状</div>
              <div className="font-mono">{scanShape}</div>
            </div>
            <div className="rounded bg-slate-50 p-2">
              <div className="text-xs text-slate-500">透射保留率</div>
              <div className="font-mono">
                {result.forward_audit.transfer_retained_fraction?.toFixed(4) ?? '—'}
              </div>
            </div>
          </div>

          {result.wavelength_nm.length > 0 && (
            <>
              <SpectrumChart
                x={result.wavelength_nm}
                series={[
                  { name: '出射辐射', data: result.emergent_spectral_radiance, color: '#dc2626' },
                  { name: '光学厚度 τ', data: result.optical_depth, color: '#2563eb' },
                ]}
              />
              <p className="mt-2 text-xs text-slate-500">
                红线 = 出射辐射，蓝线 = 光学厚度（run_id {result.run_id}）
              </p>
            </>
          )}

          {accumulatedSlice.length > 0 && (
            <div className="mt-5 space-y-4">
              <div className="grid grid-cols-1 gap-2 text-sm md:grid-cols-2">
                <div className="rounded bg-slate-50 p-3">
                  <div className="mb-1 text-xs text-slate-500">触发时刻（trigger times）</div>
                  <div className="font-mono text-xs">{triggerLabels.join(' · ')}</div>
                </div>
                <div className="rounded bg-slate-50 p-3">
                  <div className="mb-1 text-xs text-slate-500">时间箱中心（time-bin centers）</div>
                  <div className="font-mono text-xs">{timeBinLabels.join(' · ')}</div>
                </div>
              </div>
              {triggerCount > 1 && (
                <label className="flex items-center gap-2 text-xs text-slate-600">
                  <span>显示触发</span>
                  <select
                    className="rounded border border-slate-300 bg-white px-2 py-1 font-mono"
                    value={selectedTrigger}
                    onChange={(event) => setTriggerIndex(Number(event.target.value))}
                  >
                    {Array.from({ length: triggerCount }, (_, index) => (
                      <option key={index} value={index}>
                        #{index} · {triggerLabels[index] ?? ''}
                      </option>
                    ))}
                  </select>
                </label>
              )}
              <ScanHeatmap
                x={result.scan_center_nm}
                y={timeBinLabels}
                matrix={accumulatedSlice}
                title={`累计计数（trigger #${selectedTrigger}，对 repeat 求和）· time-bin × 扫描中心`}
                xLabel="中心波长 / nm"
              />
            </div>
          )}

          <div className="mt-4 flex flex-wrap gap-2">
            <button
              type="button"
              onClick={onValidate}
              className="rounded border border-slate-300 px-3 py-1.5 text-sm hover:bg-slate-50"
            >
              验证产物
            </button>
            <button
              type="button"
              onClick={onBackup}
              className="rounded border border-slate-300 px-3 py-1.5 text-sm hover:bg-slate-50"
            >
              便携备份
            </button>
            <button
              type="button"
              onClick={onRestore}
              className="rounded border border-slate-300 px-3 py-1.5 text-sm hover:bg-slate-50"
            >
              恢复
            </button>
          </div>

          {artifact && (
            <p className="mt-3 text-sm text-slate-600">
              验证：{artifact.status}
              {artifact.reason_code ? `（${artifact.reason_code}）` : `，${artifact.artifact_count} 个产物`}
            </p>
          )}
          {backup && (
            <p className="mt-2 text-sm text-slate-600">
              备份：{backup.status}
              {backup.reason_code ? `（${backup.reason_code}）` : ''}
            </p>
          )}
          {restore && (
            <p className="mt-2 text-sm text-slate-600">
              恢复：{restore.status}
              {restore.reason_code ? `（${restore.reason_code}）` : ''}
            </p>
          )}
        </section>
      )}
    </div>
  )
}
