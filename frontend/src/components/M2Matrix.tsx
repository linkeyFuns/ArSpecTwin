import { useEffect, useState } from 'react'
import type { PortalListResponse } from '../types'

const migrated: Record<string, string> = {
  m1_demo_hub: 'React · M1 Demo Hub',
  m1_research_overview: 'React · M1 研究总览',
  exposure_browser: 'React · M1 曝光浏览器',
  frozen_predictions: 'React · M1 冻结预测',
  recovery_results: 'React · M1 恢复结果',
  m2_retrieval_platform: 'React · M2 检索',
  m2_mechanism_platform: 'React · M2 机制',
  m2_mixing_platform: 'React · M2 混合',
  m2_node_platform: 'React · M2 节点',
  m2_comparison_platform: 'React · M2 报告 / 五温度比较',
  m2_inversion_platform: 'React · M2 报告 / 反演诊断',
  m2_node_comparison: 'React · M2 报告 / 节点对比',
  m2_pixel_residuals: 'React · M2 报告 / 像素残差',
}

export function M2Matrix() {
  const [portals, setPortals] = useState<PortalListResponse['portals']>([])
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    void fetch('/api/portals')
      .then((res) => (res.ok ? res.json() : Promise.reject(new Error(`后端返回 ${res.status}`))))
      .then((value: PortalListResponse) => setPortals(value.portals))
      .catch((err) => setError(err instanceof Error ? err.message : String(err)))
  }, [])

  const reactCount = portals.filter((portal) => migrated[portal.name]).length
  const m1Count = portals.filter((portal) => portal.category === 'M1').length
  const m2Count = portals.filter((portal) => portal.category === 'M2').length

  return (
    <div className="space-y-6">
      <section className="rounded border border-slate-200 bg-white p-5">
        <h2 className="mb-1 text-base font-medium">门户接入总览</h2>
        <p className="text-xs text-slate-500">
          共 {portals.length} 个门户（M1 {m1Count} / M2 {m2Count}）：{reactCount} 个已迁入 React，
          其余保留统一启动/iframe 回退；不伪造数据可用性。
        </p>
        {error && <p className="mt-3 text-sm text-red-600">错误：{error}</p>}
      </section>

      <section className="rounded border border-slate-200 bg-white p-5">
        <div className="overflow-x-auto">
          <table className="w-full border-collapse text-sm">
            <thead>
              <tr className="border-b border-slate-200 text-left text-xs text-slate-500">
                <th className="p-2">门户</th><th className="p-2">用途</th><th className="p-2">接入状态</th><th className="p-2">运行状态</th>
              </tr>
            </thead>
            <tbody>
              {portals.map((portal) => (
                <tr key={portal.name} className="border-b border-slate-100">
                  <td className="p-2 font-mono text-xs">{portal.name}</td>
                  <td className="p-2 text-xs text-slate-600">{portal.description}</td>
                  <td className="p-2 text-xs">
                    {migrated[portal.name] ? (
                      <span className="text-emerald-700">{migrated[portal.name]}</span>
                    ) : (
                      <span className="text-slate-500">统一启动 / iframe</span>
                    )}
                  </td>
                  <td className="p-2 text-xs">{portal.running ? `运行中 · ${portal.pid}` : '未启动'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  )
}
