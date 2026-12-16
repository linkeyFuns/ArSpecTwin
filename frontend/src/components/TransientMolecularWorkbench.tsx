import { NitrogenAnalysis } from '../workspaces/molecular/NitrogenAnalysis'
import { MixedReference } from '../workspaces/molecular/MixedReference'
import { TransientReference } from '../workspaces/molecular/TransientReference'
import { useMolecularWorkbench } from '../workspaces/molecular/useMolecularWorkbench'

export function TransientMolecularWorkbench({ compatibility = false }: { compatibility?: boolean }) {
  const { status, error, subView, setSubView, setError, n2, mixed, transient } = useMolecularWorkbench()
  return (
    <div className="space-y-4">
      <div className="rounded-lg border border-amber-300 bg-amber-50 p-3 text-xs text-amber-900">
        <div className="font-semibold">
          {compatibility ? '瞬态与分子光谱兼容参考' : 'N₂ 分子带跨模型反演'}
        </div>
        <div className="mt-1">
          合成研究 · 真实标定和独立实测验证仍受门禁阻塞。
        </div>
        {status && (
          <div className="mt-1 flex flex-wrap gap-3 text-[11px] text-amber-800">
            <span>N₂ 目录：{status.n2_catalog_available ? '可用' : '缺失'}（{status.n2_catalog_path}）</span>
            <span>M2 瞬态 CR：{status.transient_m2_available ? '可用' : `受阻（${status.transient_m2_reason ?? '无本地公开数据'}）`}</span>
            <span>证据级别：{status.evidence_level}</span>
          </div>
        )}
      </div>

      {compatibility && (
      <div className="flex flex-wrap gap-2">
        <button
          type="button"
          onClick={() => {
            setSubView('n2')
            setError(null)
          }}
          className={`rounded px-3 py-1.5 text-sm font-medium ${
            subView === 'n2' ? 'bg-blue-600 text-white' : 'bg-white text-slate-700 border border-slate-300'
          }`}
        >
          N₂ 分子带与转动温度诊断
        </button>
        <button
          type="button"
          onClick={() => {
            setSubView('mixed')
            setError(null)
          }}
          className={`rounded px-3 py-1.5 text-sm font-medium ${
            subView === 'mixed' ? 'bg-blue-600 text-white' : 'bg-white text-slate-700 border border-slate-300'
          }`}
        >
          Ar I + N₂ 混合谱叠加
        </button>
        <button
          type="button"
          onClick={() => {
            setSubView('transient')
            setError(null)
          }}
          className={`rounded px-3 py-1.5 text-sm font-medium ${
            subView === 'transient' ? 'bg-blue-600 text-white' : 'bg-white text-slate-700 border border-slate-300'
          }`}
        >
          HiPIMS 瞬态动力学与 SR430 门控
        </button>
      </div>
      )}

      {error && (
        <div className="rounded border border-rose-300 bg-rose-50 p-3 text-sm text-rose-800">
          {error}
        </div>
      )}


      {subView === 'n2' && <NitrogenAnalysis {...n2} />}
      {subView === 'mixed' && compatibility && <MixedReference {...mixed} />}
      {subView === 'transient' && compatibility && <TransientReference {...transient} />}
    </div>
  )
}
