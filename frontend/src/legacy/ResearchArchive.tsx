import { lazy, Suspense, useState } from 'react'

const V07Reference = lazy(() => import('../components/TransientMolecularWorkbench').then(
  ({ TransientMolecularWorkbench }) => ({ default: () => <TransientMolecularWorkbench compatibility /> }),
))

const archives = [
  { id: 'demo', label: 'M1 参考结果总览', category: 'archive', View: lazy(() => import('../components/DemoHub').then(({ DemoHub }) => ({ default: DemoHub }))) },
  { id: 'm1research', label: 'M1 研究总览', category: 'archive', View: lazy(() => import('../components/M1Research').then(({ M1Research }) => ({ default: M1Research }))) },
  { id: 'exposure', label: 'M1 曝光', category: 'archive', View: lazy(() => import('../components/Exposure').then(({ Exposure }) => ({ default: Exposure }))) },
  { id: 'prediction', label: 'M1 冻结预测', category: 'archive', View: lazy(() => import('../components/Prediction').then(({ Prediction }) => ({ default: Prediction }))) },
  { id: 'm1recovery', label: 'M1 恢复结果', category: 'archive', View: lazy(() => import('../components/M1Recovery').then(({ M1Recovery }) => ({ default: M1Recovery }))) },
  { id: 'retrieval', label: 'M2 检索', category: 'compatibility', View: lazy(() => import('../components/M2Retrieval').then(({ M2Retrieval }) => ({ default: M2Retrieval }))) },
  { id: 'mechanism', label: 'M2 机制', category: 'archive', View: lazy(() => import('../components/Mechanism').then(({ Mechanism }) => ({ default: Mechanism }))) },
  { id: 'mixing', label: 'M2 混合', category: 'archive', View: lazy(() => import('../components/Mixing').then(({ Mixing }) => ({ default: Mixing }))) },
  { id: 'nodes', label: 'M2 节点', category: 'archive', View: lazy(() => import('../components/Nodes').then(({ Nodes }) => ({ default: Nodes }))) },
  { id: 'm2reports', label: 'M2 报告与已存运行', category: 'archive', View: lazy(() => import('../components/M2Reports').then(({ M2Reports }) => ({ default: M2Reports }))) },
  { id: 'm2matrix', label: 'M2 接入总览', category: 'archive', View: lazy(() => import('../components/M2Matrix').then(({ M2Matrix }) => ({ default: M2Matrix }))) },
  { id: 'sceneLab', label: '场景参考与旧版导出', category: 'compatibility', View: lazy(() => import('../components/SceneLab').then(({ SceneLab }) => ({ default: SceneLab }))) },
  { id: 'transientMolecular', label: '分子带与瞬态门控参考', category: 'compatibility', View: V07Reference },
  { id: 'm1sim', label: 'M1 12 线参考', category: 'compatibility', View: lazy(() => import('../components/M1Simulator').then(({ M1Simulator }) => ({ default: M1Simulator }))) },
  { id: 'm2sim', label: 'M2 速率与 EEDF 核查', category: 'compatibility', View: lazy(() => import('../components/M2Simulator').then(({ M2Simulator }) => ({ default: M2Simulator }))) },
  { id: 'm1recovsim', label: 'M1 反演兼容', category: 'compatibility', View: lazy(() => import('../components/M1RecoverySim').then(({ M1RecoverySim }) => ({ default: M1RecoverySim }))) },
  { id: 'preview', label: 'D6 光谱预览', category: 'compatibility', View: lazy(() => import('../components/SpectrumPreview').then(({ SpectrumPreview }) => ({ default: SpectrumPreview }))) },
  { id: 'run', label: 'D6 合成运行', category: 'compatibility', View: lazy(() => import('../components/SyntheticRun').then(({ SyntheticRun }) => ({ default: SyntheticRun }))) },
] as const

export default function ResearchArchive() {
  const [selected, setSelected] = useState<string>('demo')
  const { View } = archives.find((entry) => entry.id === selected) ?? archives[0]

  return (
    <div className="space-y-4">
      <label className="workbench-card flex flex-wrap items-center gap-3 text-sm font-medium">
        历史研究与兼容工具
        <select className="workbench-input max-w-full" value={selected} onChange={(event) => setSelected(event.target.value)}>
          <optgroup label="历史研究结果">
            {archives.filter((entry) => entry.category === 'archive').map(({ id, label }) => (
              <option key={id} value={id}>{label}</option>
            ))}
          </optgroup>
          <optgroup label="兼容计算与旧版导出">
            {archives.filter((entry) => entry.category === 'compatibility').map(({ id, label }) => (
              <option key={id} value={id}>{label}</option>
            ))}
          </optgroup>
        </select>
      </label>
      <Suspense fallback={<p role="status" className="text-sm text-slate-500">正在加载归档…</p>}>
        <View />
      </Suspense>
    </div>
  )
}
