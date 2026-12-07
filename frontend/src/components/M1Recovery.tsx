import { useCallback, useEffect, useState } from 'react'
import type { RecoveryCatalogM1, RecoveryViewM1 } from '../types'
import { SpectrumChart } from './SpectrumChart'

export function M1Recovery() {
  const [available, setAvailable] = useState<boolean | null>(null)
  const [message, setMessage] = useState<string | null>(null)
  const [catalog, setCatalog] = useState<RecoveryCatalogM1 | null>(null)
  const [key, setKey] = useState('')
  const [view, setView] = useState<RecoveryViewM1 | null>(null)
  const [error, setError] = useState<string | null>(null)

  const read = useCallback(async <T,>(path: string): Promise<T> => {
    const res = await fetch(path)
    const value = (await res.json()) as T & { detail?: string }
    if (!res.ok) throw new Error(value.detail ?? `后端返回 ${res.status}`)
    return value
  }, [])

  useEffect(() => {
    void (async () => {
      const state = await read<{ available: boolean; message: string | null }>('/api/m1/recovery/status')
      setAvailable(state.available)
      setMessage(state.message)
      if (!state.available) return
      const value = await read<RecoveryCatalogM1>('/api/m1/recovery/catalog')
      setCatalog(value)
      if (value.observations[0]) setKey(value.observations[0].observation_key)
    })().catch((err) => setError(err instanceof Error ? err.message : String(err)))
  }, [read])

  useEffect(() => {
    if (!key || !available) return
    let cancelled = false
    void read<RecoveryViewM1>(`/api/m1/recovery/views/${encodeURIComponent(key)}`)
      .then((value) => {
        if (!cancelled) setView(value)
      })
      .catch((err) => {
        if (!cancelled) setError(err instanceof Error ? err.message : String(err))
      })
    return () => {
      cancelled = true
    }
  }, [available, key, read])

  if (available === false) {
    return (
      <section className="rounded border border-amber-200 bg-amber-50 p-5">
        <h2 className="mb-2 text-base font-medium text-amber-900">M1 恢复结果暂不可用</h2>
        <p className="mb-2 text-sm text-amber-800">
          React 页面与 REST API 已迁入，但配对恢复结果缺失，按原有只读来源边界拒绝加载。
        </p>
        <pre className="overflow-auto whitespace-pre-wrap rounded bg-white p-3 text-xs text-slate-600">
          {message}
        </pre>
      </section>
    )
  }

  return (
    <div className="space-y-6">
      <section className="rounded border border-slate-200 bg-white p-5">
        <h2 className="mb-1 text-base font-medium">M1 恢复结果</h2>
        <p className="mb-4 text-xs text-slate-500">已保存的双模型恢复、SI 参数、残差与下载；只读。</p>
        {error && <p className="text-sm text-red-600">错误：{error}</p>}
        {catalog && (
          <div className="mb-3 grid grid-cols-2 gap-2 text-xs md:grid-cols-4">
            <div className="rounded bg-slate-50 p-2"><div className="text-slate-500">browser</div><div className="font-mono">{catalog.browser_id}</div></div>
            <div className="rounded bg-slate-50 p-2"><div className="text-slate-500">观测</div><div className="font-mono">{catalog.observations.length}</div></div>
            <div className="rounded bg-slate-50 p-2"><div className="text-slate-500">CPU 通过</div><div className="font-mono">{catalog.CPU_passing_records}</div></div>
            <div className="rounded bg-slate-50 p-2"><div className="text-slate-500">科学评估</div><div className="font-mono">{catalog.scientific_evaluations}</div></div>
          </div>
        )}
        <label className="flex flex-col gap-1 text-sm text-slate-700">
          <span>观测</span>
          <select value={key} onChange={(e) => setKey(e.target.value)} className="rounded border border-slate-300 px-2 py-1 font-mono text-sm">
            {catalog?.observations.map((observation) => (
              <option key={observation.observation_key} value={observation.observation_key}>
                {observation.observation_key} · {String(observation.job_key ?? '')} · {String(observation.noise_mode ?? '')}
              </option>
            ))}
          </select>
        </label>
      </section>

      {view && (
        <section className="rounded border border-slate-200 bg-white p-5">
          <p className="mb-3 text-sm text-slate-600">
            可用像素 {view.usable_pixels} · 分支 {view.branches.length} · 置信区间未计算
          </p>
          <SpectrumChart
            x={view.wavelength_m.map((value) => value * 1e9)}
            series={[
              { name: '观测', data: view.observed_counts, color: '#2563eb' },
              ...view.branches.map((branch, index) => ({
                name: branch.model ?? `分支 ${index + 1}`,
                data: branch.fitted_counts,
                color: index === 0 ? '#dc2626' : '#16a34a',
              })),
            ]}
          />
          <div className="mt-4 flex flex-wrap gap-2">
            {catalog?.downloads.map((name) => (
              <a key={name} href={`/api/m1/recovery/download/${encodeURIComponent(name)}`} download={name} className="rounded border border-slate-300 px-3 py-1 text-xs hover:bg-slate-50">
                {name}
              </a>
            ))}
          </div>
        </section>
      )}
    </div>
  )
}
