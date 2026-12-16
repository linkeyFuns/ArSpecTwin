import { lazy, Suspense, useEffect, useState } from 'react'
import { requestJson } from './api/client'
import { VirtualInstrumentLab, type VirtualLabView } from './components/VirtualInstrumentLab'
import { WORKSPACES, type WorkspaceView } from './workspaces/navigation'

const BroadbandArISimulator = lazy(() => import('./components/BroadbandArISimulator').then((module) => ({ default: module.BroadbandArISimulator })))
const DiagnosticsWorkbench = lazy(() => import('./components/DiagnosticsWorkbench').then((module) => ({ default: module.DiagnosticsWorkbench })))
const ExperimentInterface = lazy(() => import('./components/ExperimentInterface').then((module) => ({ default: module.ExperimentInterface })))
const LineFit = lazy(() => import('./components/LineFit').then((module) => ({ default: module.LineFit })))
const Portals = lazy(() => import('./components/Portals').then((module) => ({ default: module.Portals })))
const TransientMolecularWorkbench = lazy(() => import('./components/TransientMolecularWorkbench').then((module) => ({ default: module.TransientMolecularWorkbench })))
const ResearchArchive = lazy(() => import('./legacy/ResearchArchive'))

const LAB_VIEW: Partial<Record<WorkspaceView, VirtualLabView>> = {
  source: 'source',
  instrument: 'instrument',
  'parameter-sweep': 'sweep',
  'run-results': 'results',
}
const HEALTH_LABELS = { checking: '正在连接', ok: '后端已连接', down: '后端未连接' }
const HEALTH_COLORS = { checking: 'bg-slate-400', ok: 'bg-emerald-600', down: 'bg-red-600' }

function App() {
  const [health, setHealth] = useState<keyof typeof HEALTH_LABELS>('checking')
  const [selected, setSelected] = useState<WorkspaceView>('source')
  const [broadband, setBroadband] = useState(false)
  const workspace = WORKSPACES.find((entry) => entry.views.some(({ id }) => id === selected)) ?? WORKSPACES[0]
  const currentView = workspace.views.find(({ id }) => id === selected)
  const virtualView = LAB_VIEW[selected] ?? 'hidden'

  useEffect(() => {
    const controller = new AbortController()
    requestJson('GET /api/health', { signal: controller.signal })
      .then(() => { if (!controller.signal.aborted) setHealth('ok') })
      .catch(() => { if (!controller.signal.aborted) setHealth('down') })
    return () => controller.abort()
  }, [])

  const openSource = () => {
    setBroadband(false)
    setSelected('source')
  }

  return (
    <div className="min-h-screen bg-[#f5f7f9] text-slate-900">
      <header className="border-b border-slate-200 bg-white">
        <div className="workbench-shell flex flex-wrap items-center justify-between gap-3 py-4">
          <div className="flex items-center gap-3">
            <span className="flex h-9 w-9 items-center justify-center rounded-lg bg-[#183449] text-sm font-semibold text-white" aria-hidden="true">Ar</span>
            <div>
              <div className="text-base font-semibold leading-5 tracking-tight">ArSpecTwin</div>
              <div className="text-xs text-slate-600">光学发射光谱科研工作台</div>
            </div>
          </div>
          <span role="status" className="flex items-center gap-2 rounded-full border border-slate-200 px-3 py-1 text-xs text-slate-600">
            <span className={'h-1.5 w-1.5 rounded-full ' + HEALTH_COLORS[health]} aria-hidden="true" />
            {HEALTH_LABELS[health]}
          </span>
        </div>
        <nav aria-label="科研工作区" className="workbench-shell flex flex-wrap gap-x-2 border-t border-slate-100">
          {WORKSPACES.map(({ id, label, views }) => (
            <button key={id} type="button" onClick={() => setSelected(views[0].id)}
              className="workbench-navigation" aria-current={workspace.id === id ? 'page' : undefined}>
              {label}
            </button>
          ))}
        </nav>
      </header>

      <main className="workbench-shell space-y-5 py-6 sm:py-8">
        <div className="space-y-3">
          <h1 className="text-2xl font-semibold tracking-tight text-[#183449]">{workspace.label}</h1>
          {workspace.views.length > 1 && (
            <nav aria-label={workspace.label + '任务'} className="flex flex-wrap gap-2">
              {workspace.views.map(({ id, label }) => (
                <button key={id} type="button" className="workbench-task" aria-pressed={selected === id} onClick={() => setSelected(id)}>
                  {label}
                </button>
              ))}
            </nav>
          )}
        </div>

        <section aria-label={currentView?.label}>
          <VirtualInstrumentLab view={virtualView} broadband={broadband} setBroadband={setBroadband}
            openSource={openSource} openInstrument={() => setSelected('instrument')} openResults={() => setSelected('run-results')} />
          <Suspense fallback={<p role="status" className="text-sm text-slate-500">正在加载工作区…</p>}>
            {selected === 'source' && broadband && <div className="mt-4"><BroadbandArISimulator /></div>}
            {selected === 'diagnostics' && <DiagnosticsWorkbench />}
            {selected === 'experiment-design' && <DiagnosticsWorkbench key="design" task="design" />}
            {selected === 'line-fit' && <LineFit />}
            {selected === 'molecular-inversion' && <TransientMolecularWorkbench />}
            {selected === 'intake' && <ExperimentInterface mode="intake" />}
            {selected === 'hardware' && <ExperimentInterface mode="system" />}
            {selected === 'archive' && <ResearchArchive />}
            {selected === 'portals' && <Portals />}
          </Suspense>
        </section>
      </main>
    </div>
  )
}

export default App
