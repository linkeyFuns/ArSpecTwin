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
    key: 'core',
    label: '合成与分析',
    tabs: [
      { key: 'sceneLab', label: '虚拟光谱实验室' },
      { key: 'diagnostics', label: '科学诊断引擎' },
      { key: 'transientMolecular', label: '瞬态与分子工作台' },
      { key: 'broadband', label: 'Ar 放电光谱模拟' },
      { key: 'm1sim', label: 'M1 公开库模拟' },
      { key: 'm2sim', label: 'M2 CR 公开库模拟' },
      { key: 'm1recovsim', label: '模拟反演与可辨识性' },
      { key: 'preview', label: '光谱预览' },
      { key: 'run', label: '合成运行' },
      { key: 'fit', label: '谱线拟合' },
    ],
  },
  {
    key: 'm1',
    label: 'M1',
    tabs: [
      { key: 'demo', label: 'Demo Hub' },
      { key: 'm1research', label: '研究总览' },
      { key: 'exposure', label: '曝光' },
      { key: 'prediction', label: '冻结预测' },
      { key: 'm1recovery', label: '恢复结果' },
    ],
  },
  {
    key: 'm2',
    label: 'M2',
    tabs: [
      { key: 'retrieval', label: '检索' },
      { key: 'mechanism', label: '机制' },
      { key: 'mixing', label: '混合' },
      { key: 'nodes', label: '节点' },
      { key: 'm2reports', label: '报告' },
    ],
  },
  {
    key: 'ops',
    label: '接入与运维',
    tabs: [
      { key: 'experiment', label: '实验数据接口' },
      { key: 'portals', label: '门户启动' },
      { key: 'm2matrix', label: '接入总览' },
    ],
  },
]

function App() {
  const [health, setHealth] = useState<'checking' | 'ok' | 'down'>('checking')
  const [tab, setTab] = useState<Tab>('m1sim')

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
