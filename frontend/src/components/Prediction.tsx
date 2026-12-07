import { useCallback, useEffect, useState } from 'react'
import type { PredictionCatalog, PredictionSpectrum, PredictionView } from '../types'
import { TraceChart } from './TraceChart'

function KeyValue({ value }: { value: Record<string, unknown> }) {
  return (
    <div className="grid grid-cols-1 gap-2 text-xs md:grid-cols-2">
      {Object.entries(value).map(([key, item]) => (
        <div key={key} className="flex justify-between gap-2 rounded bg-slate-50 p-2">
          <span className="text-slate-500">{key}</span>
          <span className="truncate font-mono" title={typeof item === 'object' ? JSON.stringify(item) : String(item)}>
            {item === null || item === undefined ? '—' : typeof item === 'object' ? JSON.stringify(item) : String(item)}
          </span>
        </div>
      ))}
    </div>
  )
}

export function Prediction() {
  const [available, setAvailable] = useState<boolean | null>(null)
  const [message, setMessage] = useState<string | null>(null)
  const [catalog, setCatalog] = useState<PredictionCatalog | null>(null)
  const [index, setIndex] = useState(0)
  const [modelId, setModelId] = useState('')
  const [view, setView] = useState<PredictionView | null>(null)
  const [spectrum, setSpectrum] = useState<PredictionSpectrum | null>(null)
  const [error, setError] = useState<string | null>(null)

  const read = useCallback(async <T,>(path: string): Promise<T> => {
    const res = await fetch(path)
    const value = (await res.json()) as T & { detail?: string }
    if (!res.ok) throw new Error(value.detail ?? `后端返回 ${res.status}`)
    return value
  }, [])

  useEffect(() => {
    void (async () => {
      const state = await read<{ available: boolean; message: string | null }>('/api/m1/prediction/status')
      setAvailable(state.available)
      setMessage(state.message)
      if (!state.available) return
      const value = await read<PredictionCatalog>('/api/m1/prediction/catalog')
      setCatalog(value)
      const model = value.models.find((item) => item.available) ?? value.models[0]
      if (model) setModelId(model.model_id)
    })().catch((err) => setError(err instanceof Error ? err.message : String(err)))
  }, [read])

  useEffect(() => {
    if (!available || !modelId) return
    let cancelled = false
    void read<PredictionView>(`/api/m1/prediction/views/${index}/${encodeURIComponent(modelId)}`)
      .then((value) => {
        if (!cancelled) setView(value)
      })
      .catch((err) => {
        if (!cancelled) setError(err instanceof Error ? err.message : String(err))
      })
    return () => {
      cancelled = true
    }
  }, [available, index, modelId, read])

  useEffect(() => {
    if (!available) return
    let cancelled = false
    void read<PredictionSpectrum>(`/api/m1/prediction/spectra/${index}`)
      .then((value) => {
        if (!cancelled) setSpectrum(value)
      })
      .catch((err) => {
        if (!cancelled) setError(err instanceof Error ? err.message : String(err))
      })
    return () => {
      cancelled = true
    }
  }, [available, index, read])

  if (available === false) {
    return (
      <section className="rounded border border-amber-200 bg-amber-50 p-5">
        <h2 className="mb-2 text-base font-medium text-amber-900">M1 冻结预测暂不可用</h2>
        <p className="mb-2 text-sm text-amber-800">
          React 页面与只读 REST API 已迁入，但冻结训练目录缺失，按原有来源边界拒绝加载。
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
        <h2 className="mb-1 text-base font-medium">M1 冻结预测浏览器</h2>
        <p className="mb-4 text-xs text-slate-500">
          读取冻结特征的已保存预测与原生光谱；不训练、不重算、不做单行推理。
        </p>
        {error && <p className="text-sm text-red-600">错误：{error}</p>}
        <div className="flex flex-wrap items-end gap-3">
          <label className="flex min-w-56 flex-col gap-1 text-sm text-slate-700">
            <span>模型</span>
            <select value={modelId} onChange={(e) => setModelId(e.target.value)} className="rounded border border-slate-300 px-2 py-1 font-mono text-sm">
              {catalog?.models.map((model) => (
                <option key={model.model_id} value={model.model_id} disabled={!model.available}>
                  {model.model_id} · {model.available ? `alpha=${model.alpha}` : '不可用'}
                </option>
              ))}
            </select>
          </label>
          {catalog && (
            <p className="text-xs text-slate-500">
              {catalog.observations.length} 观测 · {catalog.models.length} 模型 · labels_used={String(catalog.labels_used)}
            </p>
          )}
        </div>
      </section>

      {catalog && (
        <section className="rounded border border-slate-200 bg-white p-5">
          <h3 className="mb-2 text-sm font-medium">观测</h3>
          <div className="max-h-80 overflow-auto">
            <table className="w-full border-collapse text-xs">
              <thead className="sticky top-0 bg-white">
                <tr className="border-b border-slate-200 text-left text-slate-500">
                  <th className="p-2">#</th>
                  <th className="p-2">profile</th>
                  <th className="p-2">partition</th>
                  <th className="p-2">exposure / s</th>
                </tr>
              </thead>
              <tbody>
                {catalog.observations.map((row, rowIndex) => (
                  <tr
                    key={rowIndex}
                    onClick={() => setIndex(rowIndex)}
                    className={`cursor-pointer border-b border-slate-100 ${index === rowIndex ? 'bg-blue-50' : 'hover:bg-slate-50'}`}
                  >
                    <td className="p-2 font-mono">{rowIndex}</td>
                    <td className="p-2 font-mono">{String(row.profile_id ?? '—')}</td>
                    <td className="p-2">{String(row.partition ?? '—')}</td>
                    <td className="p-2 font-mono">{String(row.exposure_s ?? '—')}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {spectrum && (
        <section className="rounded border border-slate-200 bg-white p-5">
          <h3 className="mb-2 text-sm font-medium">原生光谱 · #{index}</h3>
          <TraceChart
            x={spectrum.pixel_centers_m.map((value) => (value === null ? Number.NaN : value * 1e9))}
            traces={[{ slot: 'observed', counts: spectrum.observed_counts }]}
          />
          <p className="mt-2 text-xs text-slate-500">
            {spectrum.wavelength_medium} · exposure {spectrum.exposure_s} s
          </p>
        </section>
      )}

      {view && (
        <section className="rounded border border-slate-200 bg-white p-5">
          <h3 className="mb-2 text-sm font-medium">保存预测 · {modelId}</h3>
          <KeyValue value={view.saved_result} />
        </section>
      )}
    </div>
  )
}
