import { createContext, useContext } from 'react'
import type { WorkbenchController, WorkbenchState } from './workbenchState.ts'

export interface WorkbenchContextValue {
  state: WorkbenchState
  controller: WorkbenchController
}

export const WorkbenchContext = createContext<WorkbenchContextValue | null>(null)

export function useWorkbench(): WorkbenchContextValue {
  const ctx = useContext(WorkbenchContext)
  if (!ctx) throw new Error('useWorkbench must be used inside WorkbenchProvider')
  return ctx
}
