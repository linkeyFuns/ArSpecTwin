import { useState, type FormEvent } from 'react'
import { requestJson } from '../api/client'
import type { ApiResponse } from '../types/api.generated'
import type { ObservationResult } from '../types/instrument'
import type { SourceResult } from '../types/simulation'

const REPLAY = 'POST /api/scene-lab/virtual/runs/{run_id}/replay'

interface RunManagerProps {
  source: SourceResult | null
  observation: ObservationResult | null
}

export function RunManager({ source, observation }: RunManagerProps) {
  const [runId, setRunId] = useState('')
  const [pending, setPending] = useState(false)
  const [result, setResult] = useState<ApiResponse<typeof REPLAY> | null>(null)
  const [error, setError] = useState<string | null>(null)
  const current = [
    { name: '物理源谱', run: source },
    { name: '虚拟观测', run: observation },
  ]

  async function replay(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setPending(true)
    setResult(null)
    setError(null)
    try {
      setResult(await requestJson(REPLAY, { params: { run_id: runId.trim() } }))
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setPending(false)
    }
  }

  return (
    <div className="workbench-card space-y-4">
      <h2 className="text-sm font-semibold">虚拟实验运行</h2>
      <dl className="grid gap-3 sm:grid-cols-2">
        {current.map(({ name, run }) => (
          <div key={name} className="rounded-md bg-slate-50 p-3 text-sm">
            <dt className="font-medium">{name}</dt>
            <dd className="mt-1 text-xs text-slate-600">
              {run?.run_id ? (
                <button type="button" className="font-mono text-[#184b54] underline" onClick={() => setRunId(run.run_id ?? '')}>
                  {run.run_id}
                </button>
              ) : run ? '本次结果仅保存在当前会话' : '暂无结果'}
            </dd>
            {run?.artifacts && (
              <dd className="mt-2 flex flex-wrap gap-2 text-xs">
                {Object.entries(run.artifacts).map(([label, href]) => (
                  <a key={label} href={href} download className="text-[#184b54] underline">{label}</a>
                ))}
              </dd>
            )}
          </div>
        ))}
      </dl>
      <form onSubmit={replay} className="flex flex-wrap items-end gap-2">
        <label className="grid gap-1.5 text-sm" htmlFor="replay-run-id">
          已归档运行 ID
          <input id="replay-run-id" className="workbench-input font-mono" value={runId} required
            onChange={(event) => setRunId(event.target.value)} disabled={pending} />
        </label>
        <button type="submit" className="workbench-secondary disabled:opacity-50" disabled={pending}>
          {pending ? '正在核验…' : '重放并核验'}
        </button>
      </form>
      {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
      {result && (
        <p role="status" className="text-sm text-slate-700">
          {result.run_id} · {result.replay_matched ? '重放匹配' : '重放不匹配'} ·
          {result.five_part_identity_matched ? ' 五类运行身份一致' : ' 五类运行身份存在差异'}
        </p>
      )}
    </div>
  )
}
