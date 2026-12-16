export const WORKSPACES = [
  { id: 'simulation', label: '科学模拟', views: [{ id: 'source', label: '模型与源谱' }] },
  {
    id: 'analysis', label: '光谱分析', views: [
      { id: 'diagnostics', label: '识别与物理反演' },
      { id: 'line-fit', label: '单线拟合' },
      { id: 'molecular-inversion', label: '分子带反演' },
    ],
  },
  {
    id: 'virtual-experiments', label: '虚拟实验', views: [
      { id: 'instrument', label: '仪器与观测' },
      { id: 'parameter-sweep', label: '参数扫描' },
      { id: 'experiment-design', label: '实验设计' },
    ],
  },
  {
    id: 'results', label: '数据与结果', views: [
      { id: 'run-results', label: '运行与重放' },
      { id: 'intake', label: '数据接入' },
      { id: 'archive', label: '历史归档' },
    ],
  },
  {
    id: 'system', label: '实验与系统', views: [
      { id: 'hardware', label: '设备与标定' },
      { id: 'portals', label: '兼容门户' },
    ],
  },
] as const

export type Workspace = (typeof WORKSPACES)[number]
export type WorkspaceView = Workspace['views'][number]['id']
