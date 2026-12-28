import { useMemo, useState } from 'react'
import type { CRResearchResult } from '../../types/crResearch.ts'

type LineRow = NonNullable<CRResearchResult['lines']>[number]

interface CRLineTableProps {
  result: CRResearchResult
  limit?: number
  title?: string
}

export function CRLineTable({ result, limit = 60, title = '谱线识别与强度表' }: CRLineTableProps) {
  const [query, setQuery] = useState('')
  const [minWavelength, setMinWavelength] = useState(() => (
    typeof result.input.min_nm === 'number' ? String(result.input.min_nm) : ''
  ))
  const [maxWavelength, setMaxWavelength] = useState(() => (
    typeof result.input.max_nm === 'number' ? String(result.input.max_nm) : ''
  ))
  const [minRadiance, setMinRadiance] = useState('')
  const [sortKey, setSortKey] = useState<'radiance' | 'wavelength' | 'transition'>('radiance')
  const [page, setPage] = useState(0)

  const lines = useMemo<LineRow[]>(() => result.lines ?? [], [result.lines])
  const filtered = useMemo(() => {
    const needle = query.trim().toLowerCase()
    const lo = Number(minWavelength)
    const hi = Number(maxWavelength)
    const minR = Number(minRadiance)
    const rows = lines.filter((line) => {
      if (needle && !`${line.transition_id} ${line.upper_level_id} ${line.lower_level_id}`.toLowerCase().includes(needle)) return false
      if (minWavelength.trim() && Number.isFinite(lo) && line.wavelength_nm < lo) return false
      if (maxWavelength.trim() && Number.isFinite(hi) && line.wavelength_nm > hi) return false
      if (minRadiance.trim() && Number.isFinite(minR) && line.radiance_W_m2_sr < minR) return false
      return true
    })
    return rows.sort((a, b) => {
      if (sortKey === 'wavelength') return a.wavelength_nm - b.wavelength_nm
      if (sortKey === 'transition') return a.transition_id.localeCompare(b.transition_id)
      return b.radiance_W_m2_sr - a.radiance_W_m2_sr
    })
  }, [lines, query, minWavelength, maxWavelength, minRadiance, sortKey])

  const pageSize = limit
  const totalPages = Math.max(1, Math.ceil(filtered.length / pageSize))
  const current = Math.min(page, totalPages - 1)
  const visible = filtered.slice(current * pageSize, (current + 1) * pageSize)

  return (
    <div className="space-y-2" data-testid="cr-line-table">
      <h3 className="text-xs font-semibold text-slate-800">{title}（{filtered.length} / {lines.length} 条）</h3>
      <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-5">
        <label className="text-[11px] text-slate-600">
          谱线/能级查询
          <input
            value={query}
            onChange={(event) => { setQuery(event.target.value); setPage(0) }}
            placeholder="跃迁 ID 或能级"
            className="workbench-input mt-1 block w-full py-1.5 text-xs"
          />
        </label>
        <label className="text-[11px] text-slate-600">
          波长下限 (nm)
          <input
            type="number"
            step="any"
            value={minWavelength}
            onChange={(event) => { setMinWavelength(event.target.value); setPage(0) }}
            className="workbench-input mt-1 block w-full py-1.5 text-xs"
          />
        </label>
        <label className="text-[11px] text-slate-600">
          波长上限 (nm)
          <input
            type="number"
            step="any"
            value={maxWavelength}
            onChange={(event) => { setMaxWavelength(event.target.value); setPage(0) }}
            className="workbench-input mt-1 block w-full py-1.5 text-xs"
          />
        </label>
        <label className="text-[11px] text-slate-600">
          最小辐射亮度 (W m⁻² sr⁻¹)
          <input
            type="number"
            step="any"
            value={minRadiance}
            onChange={(event) => { setMinRadiance(event.target.value); setPage(0) }}
            className="workbench-input mt-1 block w-full py-1.5 text-xs"
          />
        </label>
        <label className="text-[11px] text-slate-600">
          排序
          <select
            value={sortKey}
            onChange={(event) => { setSortKey(event.target.value as typeof sortKey); setPage(0) }}
            className="workbench-input mt-1 block w-full py-1.5 text-xs"
          >
            <option value="radiance">辐射亮度由强到弱</option>
            <option value="wavelength">真空波长由短到长</option>
            <option value="transition">跃迁 ID</option>
          </select>
        </label>
      </div>
      {lines.length === 1000 && (
        <p className="text-[11px] text-slate-500">
          返回谱线数达到 1000 条上限：当前展示的是模型返回的前 1000 条记录，导出 CSV 亦同；完整记录请使用结果 JSON。
        </p>
      )}
      <div className="max-h-72 overflow-auto rounded border border-slate-200">
        <table className="w-full border-collapse text-left text-[11px]">
          <thead className="sticky top-0 bg-slate-50 text-slate-500">
            <tr>
              <th className="px-2 py-1.5">跃迁 ID</th>
              <th className="px-2 py-1.5">上态 / 下态</th>
              <th className="px-2 py-1.5">真空波长 (nm)</th>
              <th className="px-2 py-1.5">A (s⁻¹)</th>
              <th className="px-2 py-1.5">辐射亮度 (W m⁻² sr⁻¹)</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100 font-mono">
            {visible.map((line) => (
              <tr key={line.transition_id} className="hover:bg-slate-50">
                <td className="px-2 py-1.5">{line.transition_id}</td>
                <td className="px-2 py-1.5 text-[10px]">{line.upper_level_id} → {line.lower_level_id}</td>
                <td className="px-2 py-1.5">{line.wavelength_nm.toFixed(4)}</td>
                <td className="px-2 py-1.5">{line.einstein_a_s.toExponential(3)}</td>
                <td className="px-2 py-1.5">{line.radiance_W_m2_sr.toExponential(4)}</td>
              </tr>
            ))}
          </tbody>
        </table>
        {visible.length === 0 && <p className="p-3 text-xs text-slate-500">没有满足筛选条件的谱线。</p>}
      </div>
      {filtered.length > 0 && (
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <button type="button" className="workbench-secondary text-xs" disabled={current === 0} onClick={() => setPage(current - 1)}>
            上一页
          </button>
          <span>第 {current + 1} / {totalPages} 页</span>
          <button type="button" className="workbench-secondary text-xs" disabled={current + 1 >= totalPages} onClick={() => setPage(current + 1)}>
            下一页
          </button>
        </div>
      )}
    </div>
  )
}
