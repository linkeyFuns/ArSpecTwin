import { useEffect, useState } from 'react'
import { SpectrumPreview } from './components/SpectrumPreview'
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

type Tab =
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

function App() {
  const [health, setHealth] = useState<'checking' | 'ok' | 'down'>('checking')
  const [tab, setTab] = useState<Tab>('preview')

  useEffect(() => {
    fetch('/api/health')
      .then((r) => (r.ok ? setHealth('ok') : setHealth('down')))
      .catch(() => setHealth('down'))
  }, [])

  const tabClass = (active: boolean) =>
    `rounded px-4 py-1.5 text-sm font-medium ${
      active ? 'bg-blue-600 text-white' : 'text-slate-600 hover:bg-slate-100'
    }`

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      <header className="border-b border-slate-200 bg-white px-6 py-4">
        <div className="mx-auto flex max-w-5xl items-center justify-between">
          <div>
            <h1 className="text-lg font-semibold">ArSpecTwin 全栈工作台</h1>
            <p className="text-sm text-slate-500">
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
          <nav className="flex gap-2">
            <button type="button" className={tabClass(tab === 'preview')} onClick={() => setTab('preview')}>
              光谱预览
            </button>
            <button type="button" className={tabClass(tab === 'run')} onClick={() => setTab('run')}>
              合成运行
            </button>
            <button type="button" className={tabClass(tab === 'fit')} onClick={() => setTab('fit')}>
              谱线拟合
            </button>
            <button type="button" className={tabClass(tab === 'portals')} onClick={() => setTab('portals')}>
              M1/M2 门户
            </button>
            <button type="button" className={tabClass(tab === 'retrieval')} onClick={() => setTab('retrieval')}>
              M2 检索
            </button>
            <button type="button" className={tabClass(tab === 'demo')} onClick={() => setTab('demo')}>
              M1 Demo
            </button>
            <button type="button" className={tabClass(tab === 'm1research')} onClick={() => setTab('m1research')}>
              M1 研究
            </button>
            <button type="button" className={tabClass(tab === 'exposure')} onClick={() => setTab('exposure')}>
              M1 曝光
            </button>
            <button type="button" className={tabClass(tab === 'prediction')} onClick={() => setTab('prediction')}>
              M1 预测
            </button>
            <button type="button" className={tabClass(tab === 'm1recovery')} onClick={() => setTab('m1recovery')}>
              M1 恢复
            </button>
            <button type="button" className={tabClass(tab === 'mechanism')} onClick={() => setTab('mechanism')}>
              M2 机制
            </button>
            <button type="button" className={tabClass(tab === 'mixing')} onClick={() => setTab('mixing')}>
              M2 混合
            </button>
            <button type="button" className={tabClass(tab === 'nodes')} onClick={() => setTab('nodes')}>
              M2 节点
            </button>
            <button type="button" className={tabClass(tab === 'm2reports')} onClick={() => setTab('m2reports')}>
              M2 报告
            </button>
            <button type="button" className={tabClass(tab === 'm2matrix')} onClick={() => setTab('m2matrix')}>
              接入总览
            </button>
          </nav>
        </div>
      </header>

      <main className="mx-auto max-w-5xl px-6 py-6">
        {tab === 'preview' ? (
          <SpectrumPreview />
        ) : tab === 'run' ? (
          <SyntheticRun />
        ) : tab === 'fit' ? (
          <LineFit />
        ) : tab === 'portals' ? (
          <Portals />
        ) : tab === 'retrieval' ? (
          <M2Retrieval />
        ) : tab === 'demo' ? (
          <DemoHub />
        ) : tab === 'mechanism' ? (
          <Mechanism />
        ) : tab === 'mixing' ? (
          <Mixing />
        ) : tab === 'nodes' ? (
          <Nodes />
        ) : tab === 'm1research' ? (
          <M1Research />
        ) : tab === 'exposure' ? (
          <Exposure />
        ) : tab === 'prediction' ? (
          <Prediction />
        ) : tab === 'm1recovery' ? (
          <M1Recovery />
        ) : tab === 'm2reports' ? (
          <M2Reports />
        ) : (
          <M2Matrix />
        )}
      </main>
    </div>
  )
}

export default App
