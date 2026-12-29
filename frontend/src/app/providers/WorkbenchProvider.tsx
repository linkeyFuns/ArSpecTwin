import { useEffect, useMemo, useSyncExternalStore, type ReactNode } from 'react'
import { WorkbenchContext } from '../../hooks/useWorkbench.ts'
import {
  createInitialWorkbenchState,
  createWorkbenchController,
  workbenchReducer,
  type WorkbenchAction,
  type WorkbenchState,
} from '../../hooks/workbenchState.ts'

function createWorkbenchStore() {
  let state: WorkbenchState = createInitialWorkbenchState()
  const listeners = new Set<() => void>()
  const dispatch = (action: WorkbenchAction) => {
    state = workbenchReducer(state, action)
    listeners.forEach((listener) => listener())
  }
  const getSnapshot = () => state
  const subscribe = (listener: () => void) => {
    listeners.add(listener)
    return () => {
      listeners.delete(listener)
    }
  }
  const controller = createWorkbenchController(getSnapshot, dispatch)
  return { getSnapshot, subscribe, controller }
}

export function WorkbenchProvider({ children }: { children: ReactNode }) {
  const store = useMemo(() => createWorkbenchStore(), [])
  const state = useSyncExternalStore(store.subscribe, store.getSnapshot, store.getSnapshot)

  useEffect(() => {
    void store.controller.bootstrap()
    void store.controller.loadCRCatalog()
    void store.controller.loadCRRuns()
  }, [store])

  const value = useMemo(() => ({ state, controller: store.controller }), [state, store])
  return <WorkbenchContext.Provider value={value}>{children}</WorkbenchContext.Provider>
}
