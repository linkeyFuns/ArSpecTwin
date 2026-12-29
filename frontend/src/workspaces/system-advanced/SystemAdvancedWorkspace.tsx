import { InfoBadge } from '../../components/shared/StatusBanner.tsx'
import { CoupledCRWorkbench } from '../virtual-experiments/CoupledCRWorkbench.tsx'
import { VirtualExperimentsWorkspace } from '../virtual-experiments/VirtualExperimentsWorkspace.tsx'
import { SimulationWorkspace } from '../simulation/SimulationWorkspace.tsx'
import { SystemWorkspace } from '../system/SystemWorkspace.tsx'

export type AdvancedTab = 'system-status' | 'source-synthesis' | 'virtual-experiments' | 'coupled-fixture'

export function SystemAdvancedWorkspace({
  tab,
  onTabChange,
}: {
  tab: AdvancedTab
  onTabChange: (tab: AdvancedTab) => void
}) {
  const tabs: Array<{ id: AdvancedTab; label: string }> = [
    { id: 'system-status', label: '系统状态与实验门禁' },
    { id: 'source-synthesis', label: '高级源谱合成（ScientificModelSpec）' },
    { id: 'virtual-experiments', label: '虚拟实验（高级）' },
    { id: 'coupled-fixture', label: '合成 CR 测试夹具' },
  ]

  return (
    <div className="space-y-4">
      <div className="workbench-card space-y-3 p-3.5">
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <InfoBadge tone="warn">高级与历史兼容入口</InfoBadge>
          <span className="text-slate-600">
            正式氩 CR 科研请使用默认工作区“氩 CR 模拟”；本区保留系统状态、旧 ScientificModelSpec 源谱合成、旧虚拟实验与合成测试夹具。
          </span>
        </div>
        <nav aria-label="系统与高级功能任务" className="flex flex-wrap gap-1.5">
          {tabs.map((item) => (
            <button
              key={item.id}
              type="button"
              aria-pressed={tab === item.id}
              onClick={() => onTabChange(item.id)}
              className="workbench-task text-xs"
            >
              {item.label}
            </button>
          ))}
        </nav>
      </div>

      {tab === 'system-status' && <SystemWorkspace />}
      {tab === 'source-synthesis' && (
        <div className="space-y-3">
          <p className="rounded-md border border-slate-200 bg-slate-50 px-3 py-2 text-xs text-slate-600">
            高级源谱合成：基于旧 ScientificModelSpec 的仪器无关源谱工作流，保留用于既有参数化模型与 N₂ 等合成任务；不替代氩 CR 研究模型注册表。
          </p>
          <SimulationWorkspace onOpenVirtualExperiments={() => onTabChange('virtual-experiments')} />
        </div>
      )}
      {tab === 'virtual-experiments' && (
        <div className="space-y-3">
          <p className="rounded-md border border-slate-200 bg-slate-50 px-3 py-2 text-xs text-slate-600">
            高级虚拟实验：含虚拟仪器观测、双轴参数扫描与实验设计比较；CR 模型选择与真实理论光谱已统一移至默认“氩 CR 模拟”工作区。
          </p>
          <VirtualExperimentsWorkspace onOpenSimulation={() => onTabChange('source-synthesis')} />
        </div>
      )}
      {tab === 'coupled-fixture' && (
        <div className="space-y-3">
          <div className="rounded-md border border-amber-200 bg-amber-50 px-3 py-2 text-xs leading-5 text-amber-900">
            合成 CR 测试夹具：仅用于软件接口测试与历史兼容（三能级/参数化合成 E3 假设），不是正式科研模型，不接入真实动力学数据；正式氩 CR 研究模型与受控资产请返回“氩 CR 模拟”。
          </div>
          <CoupledCRWorkbench />
        </div>
      )}
    </div>
  )
}
