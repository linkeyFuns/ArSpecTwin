import { useEffect, useState } from 'react'
import type { PortalInfo, PortalListResponse } from '../types'

export function Portals() {
  const [data, setData] = useState<PortalListResponse | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    fetch('/api/portals')
      .then((r) => (r.ok ? r.json() : Promise.reject(new Error(`后端返回 ${r.status}`))))
      .then((d) => setData(d as PortalListResponse))
      .catch((err) => setError(err instanceof Error ? err.message : String(err)))
  }, [])

  const groups = (data?.portals ?? []).reduce<Record<string, PortalInfo[]>>((acc, p) => {
    ;(acc[p.category] ??= []).push(p)
    return acc
  }, {})

  const labels: Record<string, string> = {
    M1: 'M1 · 曝光 / 恢复 / 分析门户',
    M2: 'M2 · CR 光谱 / 检索 / 机制门户',
  }

  return (
    <div className="space-y-6">
      <section className="rounded border border-slate-200 bg-white p-5">
        <h2 className="mb-1 text-base font-medium">M1/M2 门户导航</h2>
        <p className="mb-4 text-xs text-slate-500">
          遗留门户（Python 标准库 HTTP 服务）索引，逐步整合进本工作台；启动命令见各门户脚本。
        </p>
        {error && <p className="text-sm text-red-600">错误：{error}</p>}
        {!data && !error && <p className="text-sm text-slate-400">加载中…</p>}
      </section>

      {Object.entries(groups).map(([category, portals]) => (
        <section key={category} className="rounded border border-slate-200 bg-white p-5">
          <h3 className="mb-3 text-sm font-medium text-slate-700">
            {labels[category] ?? category}
            <span className="ml-2 text-xs font-normal text-slate-400">（{portals.length} 个）</span>
          </h3>
          <div className="grid grid-cols-1 gap-2 md:grid-cols-2">
            {portals.map((p) => (
              <div key={p.name} className="rounded border border-slate-100 bg-slate-50 p-3">
                <div className="mb-1 font-mono text-sm text-slate-800">{p.name}</div>
                <div className="mb-1 text-xs text-slate-500">{p.description}</div>
                <div className="font-mono text-[11px] text-slate-400">{p.script}</div>
              </div>
            ))}
          </div>
        </section>
      ))}
    </div>
  )
}
