export type WorkspaceId =
  | 'simulation'
  | 'analysis'
  | 'virtual-experiments'
  | 'results'
  | 'system'

export interface WorkspaceDefinition {
  readonly id: WorkspaceId
  readonly label: string
  readonly summary: string
}

/** Authoritative V0.9.1 five-workspace navigation (zero M1/M2/D5/D6 stage labels). */
export const WORKSPACES: readonly WorkspaceDefinition[] = [
  {
    id: 'simulation',
    label: '科学模拟',
    summary: '基于统一 ScientificModelSpec 合成仪器无关的物理源谱。',
  },
  {
    id: 'analysis',
    label: '光谱分析',
    summary: '谱线识别、单线拟合、原子参数反演与分子转动温度诊断。',
  },
  {
    id: 'virtual-experiments',
    label: '虚拟实验',
    summary: '复用缓存源谱执行多类虚拟仪器观测、双轴参数扫描与实验设计比较。',
  },
  {
    id: 'results',
    label: '数据与结果',
    summary: '统一运行归档、确定性重放、实验数据接入核查与只读历史科研归档。',
  },
  {
    id: 'system',
    label: '实验与系统',
    summary: '后端健康状态、科学能力目录与真实仪器标定门禁状态。',
  },
] as const
