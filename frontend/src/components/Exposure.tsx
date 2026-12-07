import { useCallback, useEffect, useState } from 'react'
import type { ExposureCatalog, ExposureView } from '../types'
import { TraceChart } from './TraceChart'

export function Exposure() {
  const [available, setAvailable] = useState<boolean | null>(null)
  const [message, setMessage] = useState<string | null>(null)
  const [catalog, setCatalog] = useState<ExposureCatalog | null>(null)
  const [key, setKey] = useState('')
  const [view, setView] = useState<ExposureView | null>(null)
  const [error, setError] = useState<string | null>(null)

  const read = useCallback(async <T,>(path: string): Promise<T> => {
    const res = await fetch(path)
    const value = (await res.json()) as T & { detail?: string }
    if (!res.ok) throw new Error(value.detail ?? `后端返回 ${res.status}`)
    return value
  }, [])

  useEffect(() => {
    void (async () => {
      const state = await read<{ available: boolean; message: string | null }>('/api/m1/exposure/status')
      setAvailable(state.available)
      setMessage(state.message)
      if (!state.available) return
      const value = await read<ExposureCatalog>('/api/m1/exposure/catalog')
      setCatalog(value)
      if (value.rows[0]) setKey(value.rows[0].job_key)
    })().catch((err) => setError(err instanceof Error ? err.message : String(err)))
  }, [read])

  useEffect(() => {
    if (!key || !available) return
    let cancelled = false
    void read<ExposureView>(`/api/m1/exposure/views/${encodeURIComponent(key)}`)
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
        <h2 className="mb-2 text-base font-medium text-amber-900">M1 曝光浏览器暂不可用</h2>
        <p className="mb-2 text-sm text-amber-800">
          React 页面与 REST API 已迁入，但曝光 bundle manifest 缺失，按原有来源边界拒绝加载。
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
        <h2 className="mb-1 text-base font-medium">M1 曝光浏览器</h2>
        <p className="mb-4 text-xs text-slate-500">
          读取准备后的曝光任务与已保存原生像素观测；不自动执行、不重算。
        </p>
        {error && <p className="text-sm text-red-600">错误：{error}</p>}
        {catalog && (
          <p className="text-xs text-slate-500">
            {catalog.browser_id} · {catalog.rows.length} 行 · busy={String(catalog.busy)} · automatic_execution=
            {String(catalog.automatic_execution)}
          </p>
        )}
      </section>

      {catalog && (
        <section className="rounded border border-slate-200 bg-white p-5">
          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-xs">
              <thead>
                <tr className="border-b border-slate-200 text-left text-slate-500">
                  <th className="p-2">任务</th><th className="p-2">源点</th><th className="p-2">策略</th>
                  <th className="p-2">准备</th><th className="p-2">当前</th><th className="p-2">可运行</th>
                </tr>
              </thead>
              <tbody>
                {catalog.rows.map((row) => (
                  <tr
                    key={row.job_key}
                    onClick={() => setKey(row.job_key)}
                    className={`cursor-pointer border-b border-slate-100 ${key === row.job_key ? 'bg-blue-50' : 'hover:bg-slate-50'}`}
                  >
                    <td className="p-2 font-mono">{row.job_key}</td>
                    <td className="p-2">{row.point_index}</td>
                    <td className="p-2 font-mono">{row.policy_id}</td>
                    <td className="p-2">{row.preparation_status}</td>
                    <td className="p-2">{row.status}</td>
                    <td className="p-2">{String(row.can_run)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {view && (
        <section className="rounded border border-slate-200 bg-white p-5">
          <h3 className="mb-2 text-sm font-medium">
            {view.job_key} · {view.status} · {view.traces.length} 条观测
          </h3>
          {view.wavelength_m.length > 0 ? (
            <TraceChart x={view.wavelength_m.map((value) => value * 1e9)} traces={view.traces} />
          ) : (
            <p className="text-sm text-slate-500">该任务暂无已保存观测数组。</p>
          )}
          {view.error?.message && <p className="mt-2 text-xs text-red-600">{view.error.message}</p>}
          <div className="mt-4 flex flex-wrap gap-2">
            {view.downloads.map((name) => (
              <a
                key={name}
                href={`/api/m1/exposure/downloads/${encodeURIComponent(view.job_key)}/${encodeURIComponent(name)}`}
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
