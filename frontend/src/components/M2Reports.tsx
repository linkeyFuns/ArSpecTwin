import { useState } from 'react'
import { M2Saved } from './M2Saved'

const reports = [
  { kind: 'comparison', title: 'M2 五温度比较' },
  { kind: 'inversion', title: 'M2 反演诊断' },
  { kind: 'node_comparison', title: 'M2 节点对比' },
  { kind: 'pixel_residuals', title: 'M2 像素残差' },
]

export function M2Reports() {
  const [kind, setKind] = useState(reports[0].kind)
  const current = reports.find((item) => item.kind === kind) ?? reports[0]
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap gap-2 rounded border border-slate-200 bg-white p-3">
        {reports.map((item) => (
          <button
            key={item.kind}
            type="button"
            onClick={() => setKind(item.kind)}
            className={`rounded px-3 py-1.5 text-sm font-medium ${
              kind === item.kind
                ? 'bg-blue-600 text-white'
                : 'text-slate-600 hover:bg-slate-100'
            }`}
          >
            {item.title}
          </button>
        ))}
      </div>
      <M2Saved key={kind} kind={kind} title={current.title} />
    </div>
  )
}
