export type WorkspaceId =
  | 'cr-simulation'
  | 'scan-compare'
  | 'analysis'
  | 'results'
  | 'system'

export interface WorkspaceDefinition {
  readonly id: WorkspaceId
  readonly label: string
  readonly summary: string
}

/** R3.1 five-workspace research navigation: default CR simulation plus scan/compare, analysis, results and advanced/system. */
export const WORKSPACES: readonly WorkspaceDefinition[] = [
  {
    id: 'cr-simulation',
    label: '氩 CR 模拟',
    summary: '基于受控模型注册表执行 Ar I / Ar II 耦合 CR 理论计算，检查科学适用条件并导出定量光谱。',
  },
  {
    id: 'scan-compare',
    label: '参数扫描与模型对照',
    summary: '在相同工况下对照多个已登记模型，并通过真实研究计算服务执行 Te / ne 参数扫描。',
  },
  {
    id: 'analysis',
    label: '光谱分析',
    summary: '复用共享 CR 理论结果进行峰值与谱线查询，并保留谱线识别、单线拟合与 N₂ 转动温度诊断。',
  },
  {
    id: 'results',
    label: '数据与结果',
    summary: '保存、导出、复算核验 CR 研究运行，并查看运行归档、历史科研归档与实验数据接入核查。',
  },
  {
    id: 'system',
    label: '系统与高级功能',
    summary: '系统状态与实验门禁，以及高级源谱合成、旧虚拟实验和合成 CR 测试夹具等兼容入口。',
  },
] as const
