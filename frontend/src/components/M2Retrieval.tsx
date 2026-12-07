import { useCallback, useEffect, useState } from 'react'
import type {
  RetrievalCatalog,
  RetrievalJobView,
  RetrievalStatus,
} from '../types'

const statusLabels: Record<string, string> = {
  queued: '排队中',
  running: '检索中',
  completed: '已完成',
  failed: '失败',
}

export function M2Retrieval() {
  const [status, setStatus] = useState<RetrievalStatus | null>(null)
  const [catalog, setCatalog] = useState<RetrievalCatalog | null>(null)
  const [sourceId, setSourceId] = useState('')
  const [jobId, setJobId] = useState('')
  const [job, setJob] = useState<RetrievalJobView | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const loadStatus = useCallback(async () => {
    const res = await fetch('/api/m2/retrieval/status')
    if (!res.ok) throw new Error(`后端返回 ${res.status}`)
    const value = (await res.json()) as RetrievalStatus
    setStatus(value)
    return value
  }, [])

  const loadCatalog = useCallback(async () => {
    const res = await fetch('/api/m2/retrieval/catalog')
    const value = (await res.json()) as RetrievalCatalog & { detail?: string }
    if (!res.ok) throw new Error(value.detail ?? `后端返回 ${res.status}`)
    setCatalog(value)
    if (!sourceId && value.sources[0]) setSourceId(value.sources[0].source_id)
    if (!jobId && value.runs.at(-1)) setJobId(value.runs.at(-1)!.job_id)
  }, [jobId, sourceId])

  const loadJob = useCallback(async (id: string) => {
    if (!id) return
    const res = await fetch(`/api/m2/retrieval/jobs/${encodeURIComponent(id)}`)
    const value = (await res.json()) as RetrievalJobView & { detail?: string }
    if (!res.ok) throw new Error(value.detail ?? `后端返回 ${res.status}`)
    setJob(value)
  }, [])

  useEffect(() => {
    let cancelled = false
    void (async () => {
      const value = await loadStatus()
      if (!cancelled && value.available) await loadCatalog()
    })().catch((err) => {
      if (!cancelled) setError(err instanceof Error ? err.message : String(err))
    })
    return () => {
      cancelled = true
    }
  }, [loadCatalog, loadStatus])

  useEffect(() => {
    if (!jobId) return
    let cancelled = false
    void (async () => {
      if (!cancelled) await loadJob(jobId)
    })().catch((err) => {
      if (!cancelled) setError(err instanceof Error ? err.message : String(err))
    })
    return () => {
      cancelled = true
    }
  }, [jobId, loadJob])

  useEffect(() => {
    if (!job || !['queued', 'running'].includes(job.status)) return
    const timer = window.setTimeout(() => {
      void loadJob(job.job_id).catch((err) =>
        setError(err instanceof Error ? err.message : String(err)),
      )
    }, 2500)
    return () => window.clearTimeout(timer)
  }, [job, loadJob])

  const submit = async () => {
    if (!sourceId) return
    setBusy(true)
    setError(null)
    try {
      const res = await fetch(
        `/api/m2/retrieval/jobs?source_id=${encodeURIComponent(sourceId)}`,
        { method: 'POST' },
      )
      const value = (await res.json()) as { job_id: string; detail?: string }
      if (!res.ok) throw new Error(value.detail ?? `后端返回 ${res.status}`)
      setJobId(value.job_id)
      await loadCatalog()
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setBusy(false)
    }
  }

  if (status && !status.available) {
    return (
      <section className="rounded border border-amber-200 bg-amber-50 p-5">
        <h2 className="mb-2 text-base font-medium text-amber-900">M2 检索暂不可用</h2>
        <p className="mb-2 text-sm text-amber-800">
          React 页面与 REST API 已迁入，但本地候选库/保存模拟缺失，按原有数据边界拒绝启动。
        </p>
        <pre className="overflow-auto whitespace-pre-wrap rounded bg-white p-3 text-xs text-slate-600">
          {status.message}
        </pre>
        <p className="mt-2 text-xs text-amber-700">reports_root: {status.reports_root}</p>
      </section>
    )
  }

  return (
    <div className="space-y-6">
      <section className="rounded border border-slate-200 bg-white p-5">
        <h2 className="mb-1 text-base font-medium">M2 模拟光谱检索</h2>
        <p className="mb-4 text-xs text-slate-500">
          选择已完成模拟，联合各曝光检索候选库；SSE 不是概率或置信度，仅十线窗口参与评分。
        </p>
        <div className="flex flex-wrap items-end gap-3">
          <label className="flex min-w-80 flex-col gap-1 text-sm text-slate-700">
            <span>模拟任务</span>
            <select
              value={sourceId}
              onChange={(e) => setSourceId(e.target.value)}
              className="rounded border border-slate-300 px-2 py-1 font-mono text-sm"
            >
              {catalog?.sources.map((source) => (
                <option key={source.source_id} value={source.source_id} disabled={source.status !== 'completed'}>
                  {source.source_id} · {source.status}
                </option>
              ))}
            </select>
          </label>
          <button
            type="button"
            onClick={() => void submit()}
            disabled={busy || !sourceId || catalog?.busy}
            className="rounded bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-50"
          >
            {busy ? '提交中…' : '运行检索'}
          </button>
          <button
            type="button"
            onClick={() => void loadCatalog().catch((err) => setError(String(err)))}
            className="rounded border border-slate-300 px-3 py-2 text-sm hover:bg-slate-50"
          >
            刷新任务
          </button>
        </div>
        {error && <p className="mt-3 text-sm text-red-600">错误：{error}</p>}
      </section>

      {catalog && catalog.runs.length > 0 && (
        <section className="rounded border border-slate-200 bg-white p-5">
          <label className="flex flex-col gap-1 text-sm text-slate-700">
            <span>检索任务</span>
            <select
              value={jobId}
              onChange={(e) => setJobId(e.target.value)}
              className="rounded border border-slate-300 px-2 py-1 font-mono text-sm"
            >
              {catalog.runs.map((run) => (
                <option key={run.job_id} value={run.job_id}>
                  {run.job_id} · {statusLabels[run.status] ?? run.status}
                </option>
              ))}
            </select>
          </label>
          {job && (
            <p className="mt-3 text-sm text-slate-600">
              {job.job_id} · {statusLabels[job.status] ?? job.status}
              {job.error?.message ? ` · ${job.error.message}` : ''}
            </p>
          )}
        </section>
      )}

      {job?.status === 'completed' && job.selected && job.temperature_ranking && (
        <section className="rounded border border-slate-200 bg-white p-5">
          <h2 className="mb-3 text-base font-medium">所选参数</h2>
          <dl className="mb-5 grid grid-cols-2 gap-2 text-sm md:grid-cols-4">
            {[
              ['Te / eV', job.selected.temperature_eV],
              ['ne / m⁻³', job.selected.density_m3],
              ['β1s4', job.selected.beta_1s4],
              ['β1s2', job.selected.beta_1s2],
              ['Brightness', job.selected.brightness_scale],
              ['Weighted SSE', job.selected.weighted_sse],
              ['测量 / 独立像素', `${job.usable_measurements} / ${job.unique_usable_pixels}`],
            ].map(([label, value]) => (
              <div key={label} className="rounded bg-slate-50 p-2">
                <dt className="text-xs text-slate-500">{label}</dt>
                <dd className="font-mono">{value}</dd>
              </div>
            ))}
          </dl>

          <h3 className="mb-2 text-sm font-medium">各温度最低加权 SSE</h3>
          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-sm">
              <thead>
                <tr className="border-b border-slate-200 text-left text-xs text-slate-500">
                  <th className="p-2">Te / eV</th>
                  <th className="p-2">SSE</th>
                  <th className="p-2">ne / m⁻³</th>
                  <th className="p-2">β1s4</th>
                  <th className="p-2">β1s2</th>
                </tr>
              </thead>
              <tbody>
                {job.temperature_ranking.map((row) => (
                  <tr key={row.temperature_eV} className="border-b border-slate-100">
                    <td className="p-2 font-mono">{row.temperature_eV}</td>
                    <td className="p-2 font-mono">{row.weighted_sse}</td>
                    <td className="p-2 font-mono">{row.density_m3}</td>
                    <td className="p-2 font-mono">{row.beta_1s4}</td>
                    <td className="p-2 font-mono">{row.beta_1s2}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <img
            src={`/api/m2/retrieval/jobs/${encodeURIComponent(job.job_id)}/artifacts/retrieval.png`}
            alt="M2 检索结果"
            className="mt-4 max-w-full rounded border border-slate-200"
          />
          <div className="mt-4 flex flex-wrap gap-2">
            {job.artifacts.map((name) => (
              <a
                key={name}
                href={`/api/m2/retrieval/jobs/${encodeURIComponent(job.job_id)}/artifacts/${encodeURIComponent(name)}`}
                download={name}
                className="rounded border border-slate-300 px-3 py-1 text-xs hover:bg-slate-50"
              >
                {name}
              </a>
            ))}
          </div>
        </section>
      )}
    </div>
  )
}
