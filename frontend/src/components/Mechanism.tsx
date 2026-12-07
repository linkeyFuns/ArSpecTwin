import { useCallback, useEffect, useState } from 'react'
import type { MechanismLine, MechanismMetadata, MechanismRow } from '../types'

const labels: Record<string, string> = {
  residual: '积分谱线残差',
  upper: '上能级补给',
  donor: '供体账本',
  dominant_link: '主逐级链路',
  link_changes: '主逐级流量变化',
}

function DataTable({ rows, title }: { rows: MechanismRow[]; title: string }) {
  if (!rows.length) return null
  const columns = Object.keys(rows[0])
  return (
    <div className="mt-4">
      <h4 className="mb-2 text-sm font-medium">{title}</h4>
      <div className="overflow-x-auto">
        <table className="w-full border-collapse text-xs">
          <thead>
            <tr className="border-b border-slate-200 text-left text-slate-500">
              {columns.map((column) => (
                <th key={column} className="whitespace-nowrap p-2 font-mono">
                  {column}
                </th>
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
    </div>
  )
}

export function Mechanism() {
  const [available, setAvailable] = useState<boolean | null>(null)
  const [message, setMessage] = useState<string | null>(null)
  const [metadata, setMetadata] = useState<MechanismMetadata | null>(null)
  const [wavelength, setWavelength] = useState(811.5311)
  const [line, setLine] = useState<MechanismLine | null>(null)
  const [error, setError] = useState<string | null>(null)

  const read = useCallback(async <T,>(path: string): Promise<T> => {
    const res = await fetch(path)
    const value = (await res.json()) as T & { detail?: string }
    if (!res.ok) throw new Error(value.detail ?? `后端返回 ${res.status}`)
    return value
  }, [])

  useEffect(() => {
    void (async () => {
      const state = await read<{ available: boolean; message: string | null }>(
        '/api/m2/mechanism/status',
      )
      setAvailable(state.available)
      setMessage(state.message)
      if (!state.available) return
      const meta = await read<MechanismMetadata>('/api/m2/mechanism/metadata')
      setMetadata(meta)
      if (meta.wavelengths_nm[0]) setWavelength(meta.wavelengths_nm[0])
    })().catch((err) => setError(err instanceof Error ? err.message : String(err)))
  }, [read])

  useEffect(() => {
    if (!available) return
    let cancelled = false
    void read<MechanismLine>(`/api/m2/mechanism/lines/${wavelength}`)
      .then((value) => {
        if (!cancelled) setLine(value)
      })
      .catch((err) => {
        if (!cancelled) setError(err instanceof Error ? err.message : String(err))
      })
    return () => {
      cancelled = true
    }
  }, [available, read, wavelength])

  if (available === false) {
    return (
      <section className="rounded border border-amber-200 bg-amber-50 p-5">
        <h2 className="mb-2 text-base font-medium text-amber-900">M2 机制诊断暂不可用</h2>
        <p className="mb-2 text-sm text-amber-800">
          React 页面与 REST API 已迁入，但 3 个已保存机制报告缺失，按原有来源边界拒绝加载。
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
        <h2 className="mb-1 text-base font-medium">M2 谱线机制诊断</h2>
        <p className="mb-4 text-xs text-slate-500">
          沿保存结果查看：谱形残差 → 4p 上能级补给 → 已研究的 4s 供体；只读，不启动计算。
        </p>
        {error && <p className="text-sm text-red-600">错误：{error}</p>}
        {metadata && (
          <div className="flex flex-wrap gap-2">
            {metadata.wavelengths_nm.map((nm) => (
              <button
                key={nm}
                type="button"
                onClick={() => setWavelength(nm)}
                className={`rounded border px-3 py-1.5 text-sm font-mono ${
                  wavelength === nm
                    ? 'border-blue-600 bg-blue-600 text-white'
                    : 'border-slate-300 text-slate-600 hover:bg-slate-50'
                }`}
              >
                {nm} nm
              </button>
            ))}
          </div>
        )}
      </section>

      {line && (
        <section className="rounded border border-slate-200 bg-white p-5">
          <div className="mb-3 grid grid-cols-2 gap-2 text-sm md:grid-cols-4">
            <div className="rounded bg-slate-50 p-2">
              <div className="text-xs text-slate-500">波长</div>
              <div className="font-mono">{line.wavelength_nm} nm</div>
            </div>
            <div className="rounded bg-slate-50 p-2">
              <div className="text-xs text-slate-500">上能级</div>
              <div className="font-mono">{line.upper_level}</div>
            </div>
            <div className="rounded bg-slate-50 p-2">
              <div className="text-xs text-slate-500">跃迁</div>
              <div className="font-mono">{line.transition_id}</div>
            </div>
            <div className="rounded bg-slate-50 p-2">
              <div className="text-xs text-slate-500">供体</div>
              <div>{line.donor_available ? '已研究' : '未单独研究'}</div>
            </div>
          </div>

          <DataTable rows={line.residual} title={labels.residual} />
          <DataTable rows={line.upper} title={labels.upper} />
          {line.donor_available && (
            <>
              <DataTable rows={line.donor} title={labels.donor} />
              <DataTable rows={line.dominant_link} title={labels.dominant_link} />
              <DataTable rows={line.link_changes} title={labels.link_changes} />
            </>
          )}
          {!line.donor_available && (
            <p className="mt-3 text-xs text-amber-700">
              本谱线的供体尚未单独研究；不套用 811.5311 nm 账本。
            </p>
          )}
        </section>
      )}

      {metadata && (
        <section className="rounded border border-slate-200 bg-white p-5">
          <h3 className="mb-3 text-sm font-medium">保存图表与原始文件</h3>
          <div className="space-y-4">
            {Object.entries(metadata.figures).map(([group, names]) => (
              <div key={group}>
                <div className="mb-2 text-xs text-slate-500">{labels[group] ?? group}</div>
                <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                  {names.map((name) => (
                    <figure key={name} className="rounded border border-slate-200 p-2">
                      <img
                        src={`/api/m2/mechanism/download/${encodeURIComponent(name)}`}
                        alt={name}
                        className="w-full"
                      />
                      <figcaption className="mt-1 font-mono text-[11px] text-slate-400">
                        {name}
                      </figcaption>
                    </figure>
                  ))}
                </div>
              </div>
            ))}
          </div>
          <div className="mt-4 flex flex-wrap gap-2">
            {metadata.artifacts.map((name) => (
              <a
                key={name}
                href={`/api/m2/mechanism/download/${encodeURIComponent(name)}`}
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
