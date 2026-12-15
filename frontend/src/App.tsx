import { useEffect, useState } from 'react'
import { SpectrumPreview } from './components/SpectrumPreview'
import { BroadbandArISimulator } from './components/BroadbandArISimulator'
import { M1Simulator } from './components/M1Simulator'
import { M2Simulator } from './components/M2Simulator'
import { M1RecoverySim } from './components/M1RecoverySim'
import { ExperimentInterface } from './components/ExperimentInterface'
import { SyntheticRun } from './components/SyntheticRun'
import { LineFit } from './components/LineFit'
import { Portals } from './components/Portals'
import { M2Retrieval } from './components/M2Retrieval'
import { DemoHub } from './components/DemoHub'
import { Mechanism } from './components/Mechanism'
import { Mixing } from './components/Mixing'
import { Nodes } from './components/Nodes'
import { M2Reports } from './components/M2Reports'
import { M2Matrix } from './components/M2Matrix'
import { M1Research } from './components/M1Research'
import { Exposure } from './components/Exposure'
import { Prediction } from './components/Prediction'
import { M1Recovery } from './components/M1Recovery'
import { SceneLab } from './components/SceneLab'
import { DiagnosticsWorkbench } from './components/DiagnosticsWorkbench'
import { TransientMolecularWorkbench } from './components/TransientMolecularWorkbench'

type Tab =
  | 'sceneLab'
  | 'diagnostics'
  | 'transientMolecular'
  | 'broadband'
  | 'm1sim'
  | 'm2sim'
  | 'm1recovsim'
  | 'experiment'
  | 'preview'
  | 'run'
  | 'fit'
  | 'portals'
  | 'retrieval'
  | 'demo'
  | 'mechanism'
  | 'mixing'
  | 'nodes'
  | 'm2reports'
  | 'm2matrix'
  | 'm1research'
  | 'exposure'
  | 'prediction'
  | 'm1recovery'

const NAV: Array<{ key: string; label: string; tabs: Array<{ key: Tab; label: string }> }> = [
  {
    key: 'workflow',
    label: '科研工作台',
    tabs: [
      { key: 'sceneLab', label: '物理光谱与虚拟仪器' },
      { key: 'diagnostics', label: '光谱识别与反演诊断' },
      { key: 'transientMolecular', label: '瞬态动力学与分子带' },
      { key: 'broadband', label: 'Ar 放电宽波段（自吸收/连续谱）' },
      { key: 'm2sim', label: 'M2 速率与 EEDF 核查' },
    ],
  },
  {
    key: 'archives',
    label: '历史结果浏览器',
    tabs: [
      { key: 'demo', label: 'M1 Demo Hub' },
      { key: 'm1research', label: 'M1 研究总览' },
      { key: 'exposure', label: 'M1 曝光' },
      { key: 'prediction', label: 'M1 冻结预测' },
      { key: 'm1recovery', label: 'M1 恢复结果' },
      { key: 'retrieval', label: 'M2 检索' },
      { key: 'mechanism', label: 'M2 机制' },
      { key: 'mixing', label: 'M2 混合' },
      { key: 'nodes', label: 'M2 节点' },
      { key: 'm2reports', label: 'M2 报告' },
      { key: 'm2matrix', label: 'M2 接入总览' },
    ],
  },
  {
    key: 'ops',
    label: '兼容参考与实验接入',
    tabs: [
      { key: 'experiment', label: '实验数据接口' },
      { key: 'portals', label: '遗留门户启动' },
      { key: 'm1sim', label: 'M1 12 线参考' },
      { key: 'm1recovsim', label: 'M1 反演兼容' },
      { key: 'preview', label: 'D6 光谱预览' },
      { key: 'run', label: 'D6 合成运行' },
      { key: 'fit', label: '单线拟合兼容' },
    ],
  },
]

function App() {
  const [health, setHealth] = useState<'checking' | 'ok' | 'down'>('checking')
  const [tab, setTab] = useState<Tab>('sceneLab')

  useEffect(() => {
    fetch('/api/health')
      .then((r) => (r.ok ? setHealth('ok') : setHealth('down')))
      .catch(() => setHealth('down'))
  }, [])

  const group = NAV.find((item) => item.tabs.some((entry) => entry.key === tab)) ?? NAV[0]
  const groupClass = (active: boolean) =>
    `rounded px-3 py-1.5 text-sm font-semibold ${
      active ? 'bg-slate-900 text-white' : 'text-slate-600 hover:bg-slate-100'
    }`
  const tabClass = (active: boolean) =>
    `rounded px-3 py-1 text-sm ${
      active ? 'bg-blue-600 text-white' : 'text-slate-600 hover:bg-slate-100'
    }`

  const content = () => {
    switch (tab) {
      case 'sceneLab':
        return <SceneLab />
      case 'diagnostics':
        return <DiagnosticsWorkbench />
      case 'transientMolecular':
        return <TransientMolecularWorkbench />
      case 'broadband':
        return <BroadbandArISimulator />
      case 'm1sim':
        return <M1Simulator />
      case 'm2sim':
        return <M2Simulator />
      case 'm1recovsim':
        return <M1RecoverySim />
      case 'experiment':
        return <ExperimentInterface />
      case 'preview':
        return <SpectrumPreview />
      case 'run':
        return <SyntheticRun />
      case 'fit':
        return <LineFit />
      case 'portals':
        return <Portals />
      case 'retrieval':
        return <M2Retrieval />
      case 'demo':
        return <DemoHub />
      case 'mechanism':
        return <Mechanism />
      case 'mixing':
        return <Mixing />
      case 'nodes':
        return <Nodes />
      case 'm1research':
        return <M1Research />
      case 'exposure':
        return <Exposure />
      case 'prediction':
        return <Prediction />
      case 'm1recovery':
        return <M1Recovery />
      case 'm2reports':
        return <M2Reports />
      case 'm2matrix':
        return <M2Matrix />
      default:
        return null
    }
  }

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-6xl items-center justify-between px-6 py-3">
          <div>
            <h1 className="text-lg font-semibold">ArSpecTwin 全栈工作台</h1>
            <p className="text-xs text-slate-500">
              后端：
              {health === 'ok' ? (
                <span className="text-emerald-600">已连接</span>
              ) : health === 'down' ? (
                <span className="text-red-600">未连接</span>
              ) : (
                <span className="text-slate-400">检测中…</span>
              )}
            </p>
          </div>
          <nav className="flex flex-wrap gap-1">
            {NAV.map((item) => (
              <button
                key={item.key}
                type="button"
                className={groupClass(item.key === group.key)}
                onClick={() => setTab(item.tabs[0].key)}
              >
                {item.label}
              </button>
            ))}
          </nav>
        </div>
        <div className="mx-auto flex max-w-6xl flex-wrap gap-1 border-t border-slate-100 px-6 py-2">
          {group.tabs.map((entry) => (
            <button
              key={entry.key}
              type="button"
              className={tabClass(entry.key === tab)}
              onClick={() => setTab(entry.key)}
            >
              {entry.label}
            </button>
          ))}
        </div>
      </header>

      <main className="mx-auto max-w-6xl px-6 py-6">{content()}</main>
    </div>
  )
}

export default App
