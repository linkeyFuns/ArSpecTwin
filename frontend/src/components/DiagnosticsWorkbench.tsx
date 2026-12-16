import { DiagnosticsForm } from '../workspaces/analysis/DiagnosticsForm'
import { DiagnosticsResults } from '../workspaces/analysis/DiagnosticsResults'
import { useDiagnosticsStudy, type DiagnosticsTask } from '../workspaces/analysis/useDiagnosticsStudy'

export function DiagnosticsWorkbench({ task = 'analysis' }: { task?: DiagnosticsTask }) {
  const { status, statusError, form, result, lineIdResult } = useDiagnosticsStudy(task)

  return (
    <div className="space-y-5">
      <section className="rounded-lg border border-slate-200 bg-white p-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-base font-semibold text-slate-900">
              {task === 'design' ? '虚拟仪器方案比较' : '谱线识别与合成反演'}
            </h2>
            <p className="mt-1 text-xs text-slate-600">
              所有结果由后端核心诊断库计算，证据等级 E3（仅合成假设，不构成真实实验标定或实测验证）。
            </p>
          </div>
          {status && (
            <span
              className={`rounded px-2.5 py-1 text-xs font-medium ${
                status.available
                  ? 'bg-emerald-50 text-emerald-700'
                  : 'bg-amber-50 text-amber-800'
              }`}
            >
              {status.available
                ? `源表就绪：${status.registered_source_rows} 行 / ${status.computable_transitions} 条可计算线`
                : '本地 NIST 真空源表缺失'}
            </span>
          )}
        </div>
        {statusError && (
          <p className="mt-3 rounded bg-red-50 px-3 py-2 text-xs text-red-700">{statusError}</p>
        )}
        {status && !status.available && (
          <div className="mt-3 rounded border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">
            <p className="font-medium">{status.message ?? '缺少本地原始数据表'}</p>
            {status.missing.length > 0 && (
              <p className="mt-1 font-mono text-[11px]">缺失：{status.missing.join(', ')}</p>
            )}
          </div>
        )}
      </section>
      <DiagnosticsForm {...form} />
      {result && <DiagnosticsResults result={result} lineIdResult={lineIdResult} />}
    </div>
  )
}
