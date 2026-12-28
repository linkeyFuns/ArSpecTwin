import { useState } from 'react'
import { useWorkbench } from '../../hooks/useWorkbench.ts'
import { CRComparisonPanel } from './CRComparisonPanel.tsx'
import { CRScanPanel } from './CRScanPanel.tsx'
import { CR_MODE_LABELS, modelById } from '../../utils/crResearch.ts'

type CompareTab = 'compare' | 'scan'

export function ScanCompareWorkspace({
  onOpenCRSimulation,
  onOpenAnalysis,
}: {
  onOpenCRSimulation: () => void
  onOpenAnalysis: () => void
}) {
  const { state } = useWorkbench()
  const cr = state.crResearch
  const model = modelById(cr.catalog, cr.selected_model_id)
  const [tab, setTab] = useState<CompareTab>('compare')

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <nav aria-label="对照与扫描任务" className="flex flex-wrap gap-1.5">
          <button type="button" aria-pressed={tab === 'compare'} onClick={() => setTab('compare')} className="workbench-task">同工况模型对照</button>
          <button type="button" aria-pressed={tab === 'scan'} onClick={() => setTab('scan')} className="workbench-task">Te / ne 参数扫描</button>
        </nav>
        <button type="button" className="workbench-secondary px-2 py-1 text-[11px]" onClick={onOpenCRSimulation}>返回氩 CR 模拟</button>
      </div>

      <div className="flex flex-wrap items-center gap-2 rounded-md border border-slate-200 bg-white px-3 py-2 text-[11px] text-slate-600">
        <span className="font-medium text-slate-800">共享草稿</span>
        <span>模型：{model?.version_label ?? '未选择'}（{model ? model.model_scope : '—'}）</span>
        <span>{CR_MODE_LABELS[cr.draft.mode]}</span>
        <span>Te {cr.draft.te_eV || '—'} eV</span>
        <span>{cr.draft.mode === 'fixed_ne' ? `ne ${cr.draft.ne_m3 || '—'} m⁻³` : 'ne 由后端结果给出'}</span>
        <span>总氩/固定 Ar II 密度 {cr.draft.total_ar_m3 || '—'} m⁻³</span>
        <span>波段 {cr.draft.min_nm || '—'}–{cr.draft.max_nm || '—'} nm</span>
        <span className="text-slate-400">修改条件请返回“氩 CR 模拟”参数面板；本页只读共享草稿，不静默改动条件。</span>
      </div>

      {tab === 'compare' && <CRComparisonPanel onOpenCRSimulation={onOpenCRSimulation} onOpenAnalysis={onOpenAnalysis} />}
      {tab === 'scan' && <CRScanPanel onOpenCRSimulation={onOpenCRSimulation} />}
    </div>
  )
}
