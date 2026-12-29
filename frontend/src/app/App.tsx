import { useEffect, useState } from 'react'
import { experimentApi } from '../api/services/experiment.ts'
import { WORKSPACES, type WorkspaceId } from './navigation/workspaces.ts'
import { WorkbenchProvider } from './providers/WorkbenchProvider.tsx'
import { AnalysisWorkspace } from '../workspaces/analysis/AnalysisWorkspace.tsx'
import { CRSimulationWorkspace } from '../workspaces/cr-simulation/CRSimulationWorkspace.tsx'
import { ResultsWorkspace } from '../workspaces/results/ResultsWorkspace.tsx'
import { ScanCompareWorkspace } from '../workspaces/scan-compare/ScanCompareWorkspace.tsx'
import { SystemAdvancedWorkspace, type AdvancedTab } from '../workspaces/system-advanced/SystemAdvancedWorkspace.tsx'

const HEALTH_LABELS = { checking: '正在连接后端', ok: '后端已连接', down: '后端未连接' }
const HEALTH_DOTS = { checking: 'bg-slate-400', ok: 'bg-emerald-600', down: 'bg-red-600' }

function WorkbenchShell() {
  const [health, setHealth] = useState<keyof typeof HEALTH_LABELS>('checking')
  const [workspaceId, setWorkspaceId] = useState<WorkspaceId>('cr-simulation')
  const [advancedTab, setAdvancedTab] = useState<AdvancedTab>('system-status')
  const current = WORKSPACES.find((w) => w.id === workspaceId) ?? WORKSPACES[0]

  const openAdvanced = (tab: AdvancedTab) => {
    setAdvancedTab(tab)
    setWorkspaceId('system')
  }

  useEffect(() => {
    const controller = new AbortController()
    experimentApi
      .getHealth({ signal: controller.signal })
      .then(() => {
        if (!controller.signal.aborted) setHealth('ok')
      })
      .catch(() => {
        if (!controller.signal.aborted) setHealth('down')
      })
    return () => controller.abort()
  }, [])

  return (
    <div className="min-h-screen bg-[#f6f8fa] text-slate-900">
      <header className="border-b border-slate-200 bg-white">
        <div className="workbench-shell flex flex-wrap items-center justify-between gap-3 py-3.5">
          <div className="flex items-center gap-3">
            <span
              className="flex h-8 w-8 items-center justify-center rounded border border-[#184b54] bg-[#184b54] text-xs font-semibold text-white"
              aria-hidden="true"
            >
              Ar
            </span>
            <div>
              <div className="text-sm font-semibold leading-5 tracking-tight text-slate-900">
                ArSpecTwin
              </div>
              <div className="text-xs text-slate-500">Ar I / Ar II 耦合 CR 科研工作台 · 等离子体光学发射光谱模拟与诊断</div>
            </div>
          </div>
          <span
            role="status"
            className="flex items-center gap-2 rounded border border-slate-200 bg-slate-50 px-2.5 py-1 text-xs text-slate-600"
          >
            <span className={`h-1.5 w-1.5 rounded-full ${HEALTH_DOTS[health]}`} aria-hidden="true" />
            {HEALTH_LABELS[health]}
          </span>
        </div>

        <nav aria-label="科研工作区" className="workbench-shell flex flex-wrap gap-x-2 border-t border-slate-100">
          {WORKSPACES.map((ws) => (
            <button
              key={ws.id}
              type="button"
              onClick={() => setWorkspaceId(ws.id)}
              className="workbench-navigation"
              aria-current={workspaceId === ws.id ? 'page' : undefined}
            >
              {ws.label}
            </button>
          ))}
        </nav>
      </header>

      <main className="workbench-shell space-y-4 py-4">
        <div className="flex flex-wrap items-end justify-between gap-2 border-b border-slate-200 pb-2.5">
          <div>
            <h1 className="text-lg font-semibold tracking-tight text-slate-900">{current.label}</h1>
            <p className="mt-0.5 text-xs text-slate-600">{current.summary}</p>
          </div>
        </div>

        <section aria-label={current.label}>
          {workspaceId === 'cr-simulation' && (
            <CRSimulationWorkspace
              onOpenAnalysis={() => setWorkspaceId('analysis')}
              onOpenCompare={() => setWorkspaceId('scan-compare')}
              onOpenResults={() => setWorkspaceId('results')}
            />
          )}
          {workspaceId === 'scan-compare' && (
            <ScanCompareWorkspace
              onOpenCRSimulation={() => setWorkspaceId('cr-simulation')}
              onOpenAnalysis={() => setWorkspaceId('analysis')}
            />
          )}
          {workspaceId === 'analysis' && <AnalysisWorkspace />}
          {workspaceId === 'results' && (
            <ResultsWorkspace
              onOpenSimulation={() => openAdvanced('source-synthesis')}
              onOpenCRSimulation={() => setWorkspaceId('cr-simulation')}
            />
          )}
          {workspaceId === 'system' && (
            <SystemAdvancedWorkspace tab={advancedTab} onTabChange={setAdvancedTab} />
          )}
        </section>
      </main>
    </div>
  )
}

export function App() {
  return (
    <WorkbenchProvider>
      <WorkbenchShell />
    </WorkbenchProvider>
  )
}

export default App
