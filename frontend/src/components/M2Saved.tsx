import { useCallback, useEffect, useState } from 'react'

type Row = Record<string, unknown>
type Metadata = Record<string, unknown> & {
  artifacts?: string[]
  supports_views?: boolean
  policies?: string[]
}

function ObjectTable({ rows, title }: { rows: Row[]; title?: string }) {
  if (!rows.length) return null
  const columns = Object.keys(rows[0]).filter((key) => typeof rows[0][key] !== 'object')
  return (
    <div className="mt-4">
      {title && <h4 className="mb-2 text-sm font-medium">{title}</h4>}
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
    </div>
  )
}

function MetadataView({ metadata }: { metadata: Metadata }) {
  const tables = Object.entries(metadata).filter(
    ([, value]) => Array.isArray(value) && value.length > 0 && typeof value[0] === 'object',
  ) as Array<[string, Row[]]>
  const scalars = Object.entries(metadata).filter(
    ([, value]) => !Array.isArray(value) && typeof value !== 'object',
  )
  return (
    <div>
      {scalars.length > 0 && (
        <div className="grid grid-cols-1 gap-2 text-xs md:grid-cols-3">
          {scalars.map(([key, value]) => (
            <div key={key} className="flex justify-between rounded bg-slate-50 p-2">
              <span className="text-slate-500">{key}</span>
              <span className="font-mono">{String(value)}</span>
            </div>
          ))}
        </div>
      )}
      {tables.map(([key, rows]) => (
        <ObjectTable key={key} rows={rows} title={key} />
      ))}
    </div>
  )
}

export function M2Saved({ kind, title }: { kind: string; title: string }) {
  const [available, setAvailable] = useState<boolean | null>(null)
  const [message, setMessage] = useState<string | null>(null)
  const [metadata, setMetadata] = useState<Metadata | null>(null)
  const [policy, setPolicy] = useState('zero_onset')
  const [view, setView] = useState<Record<string, unknown> | null>(null)
  const [error, setError] = useState<string | null>(null)

  const read = useCallback(async <T,>(path: string): Promise<T> => {
    const res = await fetch(path)
    const value = (await res.json()) as T & { detail?: string }
    if (!res.ok) throw new Error(value.detail ?? `后端返回 ${res.status}`)
    return value
  }, [])

  useEffect(() => {
    let cancelled = false
    void (async () => {
      const state = await read<{ available: boolean; message: string | null }>(
        `/api/m2/saved/${kind}/status`,
      )
      if (cancelled) return
      setAvailable(state.available)
      setMessage(state.message)
      setError(null)
      if (!state.available) {
        setMetadata(null)
        setView(null)
        return
      }
      const meta = await read<Metadata>(`/api/m2/saved/${kind}/metadata`)
      if (!cancelled) setMetadata(meta)
    })().catch((err) => {
      if (!cancelled) setError(err instanceof Error ? err.message : String(err))
    })
    return () => {
      cancelled = true
    }
  }, [kind, read])

  useEffect(() => {
    if (!metadata?.supports_views) return
    let cancelled = false
    void read<Record<string, unknown>>(`/api/m2/saved/${kind}/views/${policy}`)
      .then((value) => {
        if (!cancelled) setView(value)
      })
      .catch((err) => {
        if (!cancelled) setError(err instanceof Error ? err.message : String(err))
      })
    return () => {
      cancelled = true
    }
  }, [kind, metadata?.supports_views, policy, read])

  if (available === false) {
    return (
      <section className="rounded border border-amber-200 bg-amber-50 p-5">
        <h2 className="mb-2 text-base font-medium text-amber-900">{title} 暂不可用</h2>
        <p className="mb-2 text-sm text-amber-800">
          React 页面与 REST API 已迁入，但所需保存报告缺失，按原有来源边界拒绝加载。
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
        <h2 className="mb-1 text-base font-medium">{title}</h2>
        <p className="mb-4 text-xs text-slate-500">保存报告只读视图；不求解、不重算、不伪造。</p>
        {error && <p className="text-sm text-red-600">错误：{error}</p>}
        {metadata?.supports_views && (
          <div className="flex flex-wrap gap-2">
            {(metadata.policies ?? ['zero_onset', 'clipped_table']).map((name) => (
              <button
                key={name}
                type="button"
                onClick={() => setPolicy(name)}
                className={`rounded border px-3 py-1.5 text-sm font-mono ${
                  policy === name
                    ? 'border-blue-600 bg-blue-600 text-white'
                    : 'border-slate-300 text-slate-600 hover:bg-slate-50'
                }`}
              >
                {name}
              </button>
            ))}
          </div>
        )}
      </section>

      {metadata && (
        <section className="rounded border border-slate-200 bg-white p-5">
          <h3 className="mb-2 text-sm font-medium">元数据</h3>
          <MetadataView metadata={metadata} />
        </section>
      )}

      {view && (
        <section className="rounded border border-slate-200 bg-white p-5">
          <h3 className="mb-2 text-sm font-medium">策略视图：{policy}</h3>
          {Array.isArray(view.groups) ? (
            (view.groups as Array<{ domain?: string; mode?: string; rows?: Row[] }>).map(
              (group, index) => (
                <ObjectTable
                  key={index}
                  rows={group.rows ?? []}
                  title={`${group.domain ?? 'group'} · ${group.mode ?? ''}`}
                />
              ),
            )
          ) : (
            <MetadataView metadata={view as Metadata} />
          )}
        </section>
      )}

      {metadata?.artifacts && metadata.artifacts.length > 0 && (
        <section className="rounded border border-slate-200 bg-white p-5">
          <h3 className="mb-3 text-sm font-medium">保存图表与原始文件</h3>
          <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
            {metadata.artifacts
              .filter((name) => name.endsWith('.png'))
              .map((name) => (
                <figure key={name} className="rounded border border-slate-200 p-2">
                  <img
                    src={`/api/m2/saved/${kind}/download/${encodeURIComponent(name)}`}
                    alt={name}
                    className="w-full"
                  />
                  <figcaption className="mt-1 font-mono text-[11px] text-slate-400">{name}</figcaption>
                </figure>
              ))}
          </div>
          <div className="mt-4 flex flex-wrap gap-2">
            {metadata.artifacts.map((name) => (
              <a
                key={name}
                href={`/api/m2/saved/${kind}/download/${encodeURIComponent(name)}`}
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
