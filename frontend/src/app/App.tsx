import { useEffect, useState } from 'react'
import { experimentApi } from '../api/services/experiment.ts'
import { WORKSPACES, type WorkspaceId } from './navigation/workspaces.ts'
import { WorkbenchProvider } from './providers/WorkbenchProvider.tsx'
import { AnalysisWorkspace } from '../workspaces/analysis/AnalysisWorkspace.tsx'
import { ResultsWorkspace } from '../workspaces/results/ResultsWorkspace.tsx'
import { SimulationWorkspace } from '../workspaces/simulation/SimulationWorkspace.tsx'
import { SystemWorkspace } from '../workspaces/system/SystemWorkspace.tsx'
import { VirtualExperimentsWorkspace } from '../workspaces/virtual-experiments/VirtualExperimentsWorkspace.tsx'

const HEALTH_LABELS = { checking: '正在连接后端', ok: '后端已连接', down: '后端未连接' }
const HEALTH_DOTS = { checking: 'bg-slate-400', ok: 'bg-emerald-600', down: 'bg-red-600' }

function WorkbenchShell() {
  const [health, setHealth] = useState<keyof typeof HEALTH_LABELS>('checking')
  const [workspaceId, setWorkspaceId] = useState<WorkspaceId>('simulation')
  const current = WORKSPACES.find((w) => w.id === workspaceId) ?? WORKSPACES[0]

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
              <div className="text-xs text-slate-500">等离子体光学发射光谱模拟与诊断平台</div>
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

      <main className="workbench-shell space-y-5 py-6">
        <div className="border-b border-slate-200 pb-3">
          <h1 className="text-xl font-semibold tracking-tight text-slate-900">{current.label}</h1>
          <p className="mt-1 text-xs text-slate-600">{current.summary}</p>
        </div>

        <section aria-label={current.label}>
          {workspaceId === 'simulation' && (
            <SimulationWorkspace onOpenVirtualExperiments={() => setWorkspaceId('virtual-experiments')} />
          )}
          {workspaceId === 'analysis' && <AnalysisWorkspace />}
          {workspaceId === 'virtual-experiments' && (
            <VirtualExperimentsWorkspace onOpenSimulation={() => setWorkspaceId('simulation')} />
          )}
          {workspaceId === 'results' && <ResultsWorkspace onOpenSimulation={() => setWorkspaceId('simulation')} />}
          {workspaceId === 'system' && <SystemWorkspace />}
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
