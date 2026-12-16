import { useEffect, useState, type FormEvent } from 'react'
import { requestJson } from '../api/client'
import type { ApiResponse } from '../types/api.generated'
import type { ObservationResult } from '../types/instrument'
import type { SourceResult } from '../types/simulation'

const REPLAY = 'POST /api/scene-lab/virtual/runs/{run_id}/replay'
const REPLAY_SWEEP = 'POST /api/scene-lab/virtual/sweeps/{run_id}/replay'
const INDEX = 'GET /api/run/workbench-index'
type RunKind = ApiResponse<typeof INDEX>['runs'][number]['kind']
const RUN_LABELS: Record<RunKind, string> = {
  source: '源谱', observation: '虚拟观测', analysis: '光谱分析', broadband: '宽波段辐射',
  sweep: '参数扫描',
}

interface RunManagerProps {
  source: SourceResult | null
  observation: ObservationResult | null
}

export function RunManager({ source, observation }: RunManagerProps) {
  const [archive, setArchive] = useState<ApiResponse<typeof INDEX> | null>(null)
  const [archiveError, setArchiveError] = useState<string | null>(null)
  const [runId, setRunId] = useState('')
  const [replayKind, setReplayKind] = useState<'spectrum' | 'sweep'>('spectrum')
  const [pending, setPending] = useState(false)
  const [result, setResult] = useState<ApiResponse<typeof REPLAY | typeof REPLAY_SWEEP> | null>(null)
  const [error, setError] = useState<string | null>(null)
  const current = [
    { name: '物理源谱', run: source },
    { name: '虚拟观测', run: observation },
  ]

  useEffect(() => {
    const controller = new AbortController()
    requestJson(INDEX, { signal: controller.signal })
      .then(setArchive)
      .catch((cause: unknown) => {
        if (!controller.signal.aborted) {
          setArchiveError(cause instanceof Error ? cause.message : String(cause))
        }
      })
    return () => controller.abort()
  }, [])

  async function replay(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setPending(true)
    setResult(null)
    setError(null)
    try {
      const endpoint = replayKind === 'sweep' ? REPLAY_SWEEP : REPLAY
      setResult(await requestJson(endpoint, { params: { run_id: runId.trim() } }))
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setPending(false)
    }
  }

  return (
    <div className="workbench-card space-y-4">
      <h2 className="text-sm font-semibold">科研运行</h2>
      <dl className="grid gap-3 sm:grid-cols-2">
        {current.map(({ name, run }) => (
          <div key={name} className="rounded-md bg-slate-50 p-3 text-sm">
            <dt className="font-medium">{name}</dt>
            <dd className="mt-1 text-xs text-slate-600">
              {run?.run_id || (run ? '本次结果仅保存在当前会话' : '暂无结果')}
            </dd>
          </div>
        ))}
      </dl>
      {archive?.runs.length ? (
        <div className="space-y-2">
          <h3 className="text-sm font-semibold">最近归档运行</h3>
          {archive.runs.length === archive.limit && (
            <p className="text-xs text-slate-600">显示最近 {archive.limit} 条归档。</p>
          )}
          <ul className="divide-y divide-slate-100 text-xs">
            {archive.runs.map((entry) => (
              <li key={entry.kind + entry.run_id} className="flex flex-wrap items-center gap-x-3 gap-y-1 py-2">
                <span className="font-medium">{RUN_LABELS[entry.kind]}</span>
                {entry.kind === 'source' || entry.kind === 'observation' || entry.kind === 'sweep' ? (
                  <button type="button" onClick={() => {
                    setRunId(entry.run_id)
                    setReplayKind(entry.kind === 'sweep' ? 'sweep' : 'spectrum')
                  }} className="font-mono text-[#184b54] underline">
                    {entry.run_id}
                  </button>
                ) : <span className="font-mono">{entry.run_id}</span>}
                <time dateTime={entry.archived_at} className="text-slate-600">
                  {new Date(entry.archived_at).toLocaleString()}
                </time>
                {Object.entries(entry.artifacts).map(([label, href]) => (
                  <a key={label} href={href} download className="text-[#184b54] underline">{label}</a>
                ))}
              </li>
            ))}
          </ul>
        </div>
      ) : archive && (
        <p className="text-xs text-slate-600">受管目录暂无归档运行。</p>
      )}
      {!archive && !archiveError && <p role="status" className="text-xs text-slate-600">正在读取归档…</p>}
      {archiveError && <p role="alert" className="text-sm text-red-700">{archiveError}</p>}
      {!!archive?.unavailable_stores?.length && (
        <p role="status" className="text-xs text-amber-800">部分运行目录暂不可读。</p>
      )}
      <form onSubmit={replay} className="flex flex-wrap items-end gap-2">
        <label className="grid gap-1.5 text-sm" htmlFor="replay-kind">
          重放类型
          <select id="replay-kind" className="workbench-input" value={replayKind} disabled={pending}
            onChange={(event) => setReplayKind(event.target.value as typeof replayKind)}>
            <option value="spectrum">源谱或虚拟观测</option>
            <option value="sweep">参数扫描</option>
          </select>
        </label>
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
          {result.run_id} · {result.replay_matched ? '重放匹配' : '重放不匹配'}
          {'five_part_identity_matched' in result && (result.five_part_identity_matched
            ? ' · 五类运行身份一致' : ' · 五类运行身份存在差异')}
        </p>
      )}
    </div>
  )
}
