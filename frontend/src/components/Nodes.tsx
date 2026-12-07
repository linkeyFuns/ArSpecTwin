import { useCallback, useEffect, useState } from 'react'
import type { MechanismRow, NodeMetadata, NodeView } from '../types'
import { SpectrumChart } from './SpectrumChart'

const temperatures = ['2.25', '2.5', '2.75']
const policies = ['zero_onset', 'clipped_table']

function LinesTable({ rows }: { rows: MechanismRow[] }) {
  if (!rows.length) return null
  const preferred = ['transition_id', 'wavelength_nm', 'upper_level_id', 'onset_policy', 'temperature_eV']
  const columns = preferred.filter((key) => key in rows[0]).concat(
    Object.keys(rows[0]).filter((key) => !preferred.includes(key)).slice(0, 5),
  )
  return (
    <div className="overflow-x-auto">
      <table className="w-full border-collapse text-xs">
        <thead>
          <tr className="border-b border-slate-200 text-left text-slate-500">
            {columns.map((column) => (
              <th key={column} className="whitespace-nowrap p-2 font-mono">{column}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, index) => (
            <tr key={index} className="border-b border-slate-100">
              {columns.map((column) => (
                <td key={column} className="whitespace-nowrap p-2 font-mono">
                  {row[column] === null || row[column] === undefined ? '—' : String(row[column])}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

export function Nodes() {
  const [available, setAvailable] = useState<boolean | null>(null)
  const [message, setMessage] = useState<string | null>(null)
  const [metadata, setMetadata] = useState<NodeMetadata | null>(null)
  const [temperature, setTemperature] = useState('2.5')
  const [policy, setPolicy] = useState('zero_onset')
  const [view, setView] = useState<NodeView | null>(null)
  const [error, setError] = useState<string | null>(null)

  const read = useCallback(async <T,>(path: string): Promise<T> => {
    const res = await fetch(path)
    const value = (await res.json()) as T & { detail?: string }
    if (!res.ok) throw new Error(value.detail ?? `后端返回 ${res.status}`)
    return value
  }, [])

  useEffect(() => {
    void (async () => {
      const state = await read<{ available: boolean; message: string | null }>('/api/m2/nodes/status')
      setAvailable(state.available)
      setMessage(state.message)
      if (!state.available) return
      setMetadata(await read<NodeMetadata>('/api/m2/nodes/metadata'))
    })().catch((err) => setError(err instanceof Error ? err.message : String(err)))
  }, [read])

  useEffect(() => {
    if (!available) return
    let cancelled = false
    void read<NodeView>(`/api/m2/nodes/views/${temperature}/${policy}`)
      .then((value) => {
        if (!cancelled) setView(value)
      })
      .catch((err) => {
        if (!cancelled) setError(err instanceof Error ? err.message : String(err))
      })
    return () => {
      cancelled = true
    }
  }, [available, policy, read, temperature])

  if (available === false) {
    return (
      <section className="rounded border border-amber-200 bg-amber-50 p-5">
        <h2 className="mb-2 text-base font-medium text-amber-900">M2 节点 / 直接温度暂不可用</h2>
        <p className="mb-2 text-sm text-amber-800">
          React 页面与 REST API 已迁入，但保存的直接温度报告缺失，按原有来源边界拒绝加载。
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
        <h2 className="mb-1 text-base font-medium">M2 节点 / 直接温度</h2>
        <p className="mb-4 text-xs text-slate-500">
          读取 2.25 / 2.5 / 2.75 eV 的六个直接正演节点；不平均、不求解、不插值。
        </p>
        {error && <p className="text-sm text-red-600">错误：{error}</p>}
        <div className="flex flex-wrap gap-2">
          {temperatures.map((value) => (
            <button
              key={value}
              type="button"
              onClick={() => setTemperature(value)}
              className={`rounded border px-3 py-1.5 text-sm font-mono ${
                temperature === value
                  ? 'border-blue-600 bg-blue-600 text-white'
                  : 'border-slate-300 text-slate-600 hover:bg-slate-50'
              }`}
            >
              {value} eV
            </button>
          ))}
          <span className="mx-2 self-center text-slate-300">|</span>
          {policies.map((value) => (
            <button
              key={value}
              type="button"
              onClick={() => setPolicy(value)}
              className={`rounded border px-3 py-1.5 text-sm font-mono ${
                policy === value
                  ? 'border-blue-600 bg-blue-600 text-white'
                  : 'border-slate-300 text-slate-600 hover:bg-slate-50'
              }`}
            >
              {value}
            </button>
          ))}
        </div>
      </section>

      {view && (
        <section className="rounded border border-slate-200 bg-white p-5">
          <div className="mb-3 grid grid-cols-2 gap-2 text-sm md:grid-cols-4">
            <div className="rounded bg-slate-50 p-2">
              <div className="text-xs text-slate-500">温度</div>
              <div className="font-mono">{view.temperature_eV} eV</div>
            </div>
            <div className="rounded bg-slate-50 p-2">
              <div className="text-xs text-slate-500">策略</div>
              <div className="font-mono">{view.policy}</div>
            </div>
            <div className="rounded bg-slate-50 p-2">
              <div className="text-xs text-slate-500">报告</div>
              <div className="font-mono">{view.report}</div>
            </div>
            <div className="rounded bg-slate-50 p-2">
              <div className="text-xs text-slate-500">谱线数</div>
              <div className="font-mono">{view.lines.length}</div>
            </div>
          </div>

          <SpectrumChart
            x={view.wavelength_nm}
            series={[{ name: '期望计数', data: view.counts, color: '#2563eb' }]}
          />

          <div className="mt-4 grid grid-cols-1 gap-2 text-xs md:grid-cols-2">
            {Object.entries(view.summary).map(([key, value]) => (
              <div key={key} className="flex justify-between rounded bg-slate-50 p-2">
                <span className="text-slate-500">{key}</span>
                <span className="font-mono">{String(value)}</span>
              </div>
            ))}
          </div>

          <h3 className="mt-5 mb-2 text-sm font-medium">29 条保存光分支</h3>
          <LinesTable rows={view.lines} />
        </section>
      )}

      {metadata && (
        <section className="rounded border border-slate-200 bg-white p-5">
          <h3 className="mb-3 text-sm font-medium">保存图表与原始文件</h3>
          <div className="flex flex-wrap gap-2">
            {metadata.artifacts.map((name) => (
              <a
                key={name}
                href={`/api/m2/nodes/download/${encodeURIComponent(name)}`}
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
