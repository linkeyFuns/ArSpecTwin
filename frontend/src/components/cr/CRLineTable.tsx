import { useDeferredValue, useMemo, useState } from 'react'
import type { CRResearchResult } from '../../types/crResearch.ts'
import { slabTransfer } from '../../utils/crResearch.ts'

type LineRow = NonNullable<CRResearchResult['lines']>[number]

interface CRLineTableProps {
  result: CRResearchResult
  limit?: number
  title?: string
}

interface LineFilterState {
  key: string
  query: string
  minWavelength: string
  maxWavelength: string
  minRadiance: string
  sortKey: 'radiance' | 'wavelength' | 'transition'
  page: number
}

function defaultFilters(key: string, result: CRResearchResult): LineFilterState {
  return {
    key,
    query: '',
    minWavelength: typeof result.input.min_nm === 'number' ? String(result.input.min_nm) : '',
    maxWavelength: typeof result.input.max_nm === 'number' ? String(result.input.max_nm) : '',
    minRadiance: '',
    sortKey: 'radiance',
    page: 0,
  }
}

export function CRLineTable({ result, limit = 60, title = '模型跃迁表' }: CRLineTableProps) {
  const slab = slabTransfer(result)
  const lineRadianceLabel = slab === 'uniform_slab_isolated_v1' ? '孤立线出射辐亮度' : '光学薄辐亮度'
  const emissionLabel = slab === 'uniform_slab_isolated_v1' && !result.forward?.emissivity_basis
    ? '出射辐亮度 / 光程（旧归档）'
    : '本征体发射系数'
  const filterKey = `${result.observation_identity}:${result.input.min_nm ?? ''}:${result.input.max_nm ?? ''}`
  const [storedFilters, setStoredFilters] = useState<LineFilterState>(() => defaultFilters(filterKey, result))
  const filters = storedFilters.key === filterKey ? storedFilters : defaultFilters(filterKey, result)
  const updateFilters = (patch: Partial<LineFilterState>) => {
    setStoredFilters({ ...filters, ...patch, key: filterKey })
  }
  const deferredQuery = useDeferredValue(filters.query)
  const lines = useMemo<LineRow[]>(() => result.lines ?? [], [result.lines])
  const linesAvailable = result.lines !== null && result.lines !== undefined
  const filtered = useMemo(() => {
    const needle = deferredQuery.trim().toLowerCase()
    const lo = Number(filters.minWavelength)
    const hi = Number(filters.maxWavelength)
    const minR = Number(filters.minRadiance)
    const rows = lines.filter((line) => {
      if (needle && !`${line.transition_id} ${line.upper_level_id} ${line.lower_level_id}`.toLowerCase().includes(needle)) return false
      if (filters.minWavelength.trim() && Number.isFinite(lo) && line.wavelength_nm < lo) return false
      if (filters.maxWavelength.trim() && Number.isFinite(hi) && line.wavelength_nm > hi) return false
      if (filters.minRadiance.trim() && Number.isFinite(minR) && line.radiance_W_m2_sr < minR) return false
      return true
    })
    return rows.sort((a, b) => {
      if (filters.sortKey === 'wavelength') return a.wavelength_nm - b.wavelength_nm
      if (filters.sortKey === 'transition') return a.transition_id.localeCompare(b.transition_id)
      return b.radiance_W_m2_sr - a.radiance_W_m2_sr
    })
  }, [lines, deferredQuery, filters.minWavelength, filters.maxWavelength, filters.minRadiance, filters.sortKey])

  const pageSize = limit
  const totalPages = Math.max(1, Math.ceil(filtered.length / pageSize))
  const current = Math.min(filters.page, totalPages - 1)
  const visible = filtered.slice(current * pageSize, (current + 1) * pageSize)

  if (!linesAvailable) {
    return (
      <div className="space-y-2 rounded border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900" data-testid="cr-line-table-unavailable">
        <h3 className="font-semibold">本次运行未请求完整模型跃迁表（include_lines=false）</h3>
        <p className="leading-5">
          模型返回的 <code>lines</code> 为 null，不能据此认为模型没有谱线；本次结果仍包含 <strong>{result.line_count}</strong> 条模型总跃迁计数。
          如需在此浏览、筛选或导出完整模型跃迁表，请重新运行并勾选“返回完整谱线表”（include_lines=true）。
        </p>
      </div>
    )
  }

  return (
    <div className="space-y-2" data-testid="cr-line-table">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-xs font-semibold text-slate-800">{title}（筛选 {filtered.length} / 返回 {lines.length} 条；模型总跃迁 {result.line_count}）</h3>
        <button
          type="button"
          className="workbench-secondary px-2 py-0.5 text-[11px]"
          onClick={() => updateFilters({ minWavelength: '', maxWavelength: '', minRadiance: '', query: '', page: 0 })}
        >
          清除筛选
        </button>
      </div>
      <p className="text-[11px] leading-5 text-slate-500">
        这里是后端随模型返回的跃迁/辐射亮度表，不是独立的 NIST 峰位识别结果。默认按结果波段预筛选，可清除筛选查看全部返回谱线。
      </p>
      <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-5">
        <label className="text-[11px] text-slate-600">
          谱线/能级查询
          <input
            value={filters.query}
            onChange={(event) => updateFilters({ query: event.target.value, page: 0 })}
            placeholder="跃迁 ID 或能级"
            className="workbench-input mt-1 block w-full py-1.5 text-xs"
          />
        </label>
        <label className="text-[11px] text-slate-600">
          波长下限 (nm)
          <input
            type="number"
            step="any"
            value={filters.minWavelength}
            onChange={(event) => updateFilters({ minWavelength: event.target.value, page: 0 })}
            className="workbench-input mt-1 block w-full py-1.5 text-xs"
          />
        </label>
        <label className="text-[11px] text-slate-600">
          波长上限 (nm)
          <input
            type="number"
            step="any"
            value={filters.maxWavelength}
            onChange={(event) => updateFilters({ maxWavelength: event.target.value, page: 0 })}
            className="workbench-input mt-1 block w-full py-1.5 text-xs"
          />
        </label>
        <label className="text-[11px] text-slate-600">
          最小辐射亮度 (W m⁻² sr⁻¹)
          <input
            type="number"
            step="any"
            value={filters.minRadiance}
            onChange={(event) => updateFilters({ minRadiance: event.target.value, page: 0 })}
            className="workbench-input mt-1 block w-full py-1.5 text-xs"
          />
        </label>
        <label className="text-[11px] text-slate-600">
          排序
          <select
            value={filters.sortKey}
            onChange={(event) => updateFilters({ sortKey: event.target.value as LineFilterState['sortKey'], page: 0 })}
            className="workbench-input mt-1 block w-full py-1.5 text-xs"
          >
            <option value="radiance">辐射亮度由强到弱</option>
            <option value="wavelength">目录波长由短到长</option>
            <option value="transition">跃迁 ID</option>
          </select>
        </label>
      </div>
      <div className="max-h-72 overflow-auto rounded border border-slate-200">
        <table className="w-full border-collapse text-left text-[11px]">
          <thead className="sticky top-0 bg-slate-50 text-slate-500">
            <tr>
              <th className="px-2 py-1.5">跃迁 ID</th>
              <th className="px-2 py-1.5">上态 / 下态</th>
              <th className="px-2 py-1.5">目录波长 (nm) / 介质</th>
              <th className="px-2 py-1.5">A (s⁻¹)</th>
              <th className="px-2 py-1.5">{lineRadianceLabel} (W m⁻² sr⁻¹)</th>
              {result.forward && <th className="px-2 py-1.5">{emissionLabel} (W m⁻³ sr⁻¹)</th>}
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100 font-mono">
            {visible.map((line) => (
              <tr key={line.transition_id} className="hover:bg-slate-50">
                <td className="px-2 py-1.5">{line.transition_id}</td>
                <td className="px-2 py-1.5 text-[10px]">{line.upper_level_id} → {line.lower_level_id}</td>
                <td className="px-2 py-1.5">{line.wavelength_nm.toFixed(4)} / {line.wavelength_medium === 'vacuum' ? '真空' : '空气'}</td>
                <td className="px-2 py-1.5">{line.einstein_a_s.toExponential(3)}</td>
                <td className="px-2 py-1.5">{line.radiance_W_m2_sr.toExponential(4)}</td>
                {result.forward && <td className="px-2 py-1.5">{line.emission_W_m3_sr?.toExponential(4) ?? '—'}</td>}
              </tr>
            ))}
          </tbody>
        </table>
        {visible.length === 0 && <p className="p-3 text-xs text-slate-500">{lines.length === 0 ? '模型返回的完整跃迁表为空列表。' : '没有满足筛选条件的谱线；可点击“清除筛选”查看全部返回谱线。'}</p>}
      </div>
      {filtered.length > 0 && (
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <button type="button" className="workbench-secondary text-xs" disabled={current === 0} onClick={() => updateFilters({ page: current - 1 })}>
            上一页
          </button>
          <span>第 {current + 1} / {totalPages} 页（每页 {pageSize} 条）</span>
          <button type="button" className="workbench-secondary text-xs" disabled={current + 1 >= totalPages} onClick={() => updateFilters({ page: current + 1 })}>
            下一页
          </button>
        </div>
      )}
    </div>
  )
}
