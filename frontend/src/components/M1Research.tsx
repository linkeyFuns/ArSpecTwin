import { useCallback, useEffect, useState } from 'react'
import type { ResearchCatalog, ResearchReport } from '../types'

function ReportTable({ table }: { table: Record<string, unknown> }) {
  const columns = Array.isArray(table.columns) ? (table.columns as string[]) : []
  const rows = Array.isArray(table.rows) ? (table.rows as unknown[][]) : []
  if (!columns.length) return null
  return (
    <div className="mt-3 overflow-x-auto">
      <table className="w-full border-collapse text-xs">
        <thead>
          <tr className="border-b border-slate-200 text-left text-slate-500">
            {columns.map((column) => <th key={column} className="whitespace-nowrap p-2 font-mono">{column}</th>)}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, index) => (
            <tr key={index} className="border-b border-slate-100">
              {row.map((value, cell) => (
                <td key={cell} className="whitespace-nowrap p-2 font-mono">
                  {value === null || value === undefined ? '—' : String(value)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function ReportCard({ report, snapshot }: { report: ResearchReport; snapshot: string }) {
  const base = `/api/m1/research/artifacts/${encodeURIComponent(snapshot)}/${encodeURIComponent(report.key)}/`
  return (
    <article className="rounded border border-slate-200 bg-white p-4">
      <div className="mb-1 flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-sm font-medium">
          {report.key} · {report.family}
        </h3>
        <span className="text-xs text-slate-500">
          {report.study_status} · {report.creation_status} · {report.file_count} 文件
        </span>
      </div>
      <p className="text-xs text-slate-500">
        {report.study_id} · sources {report.source_bindings}
      </p>
      <ReportTable table={report.table} />
      <div className="mt-3 grid grid-cols-1 gap-3 md:grid-cols-2">
        {report.figures.map((figure) => (
          <figure key={figure.name} className="rounded border border-slate-100 p-2">
            <img src={base + encodeURIComponent(figure.name) + '.png'} alt={figure.name} className="w-full" />
            <figcaption className="mt-1 font-mono text-[11px] text-slate-400">{figure.name}</figcaption>
          </figure>
        ))}
      </div>
      <div className="mt-3 flex flex-wrap gap-2">
        {Object.entries(report.documents).map(([lang, name]) => (
          <a key={lang} href={base + encodeURIComponent(name)} target="_blank" rel="noreferrer" className="rounded border border-slate-300 px-2 py-1 text-xs">
            文档 {lang}
          </a>
        ))}
        {report.downloads.map((download) => (
          <a key={download.name} href={base + encodeURIComponent(download.name)} download={download.name} className="rounded border border-slate-300 px-2 py-1 text-xs hover:bg-slate-50">
            {download.name}
          </a>
        ))}
      </div>
    </article>
  )
}

export function M1Research() {
  const [available, setAvailable] = useState<boolean | null>(null)
  const [message, setMessage] = useState<string | null>(null)
  const [catalog, setCatalog] = useState<ResearchCatalog | null>(null)
  const [error, setError] = useState<string | null>(null)

  const read = useCallback(async <T,>(path: string): Promise<T> => {
    const res = await fetch(path)
    const value = (await res.json()) as T & { detail?: string }
    if (!res.ok) throw new Error(value.detail ?? `后端返回 ${res.status}`)
    return value
  }, [])

  useEffect(() => {
    void (async () => {
      const state = await read<{ available: boolean; message: string | null }>('/api/m1/research/status')
      setAvailable(state.available)
      setMessage(state.message)
      if (!state.available) return
      setCatalog(await read<ResearchCatalog>('/api/m1/research/catalog'))
    })().catch((err) => setError(err instanceof Error ? err.message : String(err)))
  }, [read])

  if (available === false) {
    return (
      <section className="rounded border border-amber-200 bg-amber-50 p-5">
        <h2 className="mb-2 text-base font-medium text-amber-900">M1 研究总览暂不可用</h2>
        <p className="mb-2 text-sm text-amber-800">
          React 页面与 REST API 已迁入，但 5 个研究总览报告缺失，按原有只读来源边界拒绝加载。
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
        <h2 className="mb-1 text-base font-medium">M1 研究总览</h2>
        <p className="text-xs text-slate-500">
          五个保存的标量研究报告；只读，不拟合、不重算、不生成新科学调用。
        </p>
        {error && <p className="mt-3 text-sm text-red-600">错误：{error}</p>}
        {catalog && (
          <div className="mt-3 grid grid-cols-2 gap-2 text-xs md:grid-cols-4">
            <div className="rounded bg-slate-50 p-2"><div className="text-slate-500">overview</div><div className="font-mono">{catalog.overview_id}</div></div>
            <div className="rounded bg-slate-50 p-2"><div className="text-slate-500">唯一来源文件</div><div className="font-mono">{catalog.unique_source_files}</div></div>
            <div className="rounded bg-slate-50 p-2"><div className="text-slate-500">科学调用</div><div className="font-mono">{catalog.scientific_calls}</div></div>
            <div className="rounded bg-slate-50 p-2"><div className="text-slate-500">阵列解码</div><div className="font-mono">{catalog.array_decodes}</div></div>
          </div>
        )}
      </section>

      {catalog && (
        <section className="space-y-4">
          {catalog.reports.map((report) => (
            <ReportCard key={report.key} report={report} snapshot={catalog.snapshot_id} />
          ))}
        </section>
      )}
    </div>
  )
}
