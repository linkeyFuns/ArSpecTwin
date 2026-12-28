import { useState } from 'react'
import type { CRResearchResult } from '../../types/crResearch.ts'

export function CRPopulationTable({ result }: { result: CRResearchResult }) {
  const entries = Object.entries(result.populations_m3)
  const [query, setQuery] = useState('')
  const [page, setPage] = useState(0)
  const filtered = entries.filter(([id]) => id.toLowerCase().includes(query.trim().toLowerCase()))
  const pageSize = 20
  return (
    <details className="rounded-md border border-slate-200 bg-slate-50/60 p-2">
      <summary className="cursor-pointer text-xs font-medium text-slate-800">能级布居（{entries.length} 态）</summary>
      <div className="mt-2 space-y-2">
        <label className="block text-[11px] text-slate-600">
          按能级 ID 筛选
          <input
            className="workbench-input mt-1 block w-full py-1 text-xs"
            value={query}
            onChange={(event) => { setQuery(event.target.value); setPage(0) }}
          />
        </label>
        <div className="max-h-64 overflow-auto rounded border border-slate-200 bg-white">
          <table className="w-full text-left text-[11px]">
            <thead className="sticky top-0 bg-slate-50 text-slate-500">
              <tr><th className="px-2 py-1.5">能级 ID</th><th className="px-2 py-1.5">数密度（m⁻³）</th></tr>
            </thead>
            <tbody className="divide-y divide-slate-100 font-mono">
              {filtered.slice(page * pageSize, (page + 1) * pageSize).map(([id, density]) => (
                <tr key={id}><td className="px-2 py-1">{id}</td><td className="px-2 py-1">{density.toExponential(6)}</td></tr>
              ))}
            </tbody>
          </table>
        </div>
        {filtered.length === 0 ? <p className="text-xs text-slate-500">没有匹配的能级。</p> : (
          <div className="flex items-center gap-2 text-xs">
            <button type="button" className="workbench-secondary text-xs" disabled={page === 0} onClick={() => setPage(page - 1)}>上一页</button>
            <span>第 {page + 1} / {Math.max(1, Math.ceil(filtered.length / pageSize))} 页</span>
            <button type="button" className="workbench-secondary text-xs" disabled={(page + 1) * pageSize >= filtered.length} onClick={() => setPage(page + 1)}>下一页</button>
          </div>
        )}
      </div>
    </details>
  )
}
