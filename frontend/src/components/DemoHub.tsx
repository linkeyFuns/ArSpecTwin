import { useCallback, useEffect, useState } from 'react'
import type {
  DemoHubOverview,
  DemoHubStatus,
  DemoSimulation,
  RecoveryCatalog,
  RecoveryView,
} from '../types'
import { SpectrumChart } from './SpectrumChart'
import { StepSpectrum } from './StepSpectrum'

type Section = 'overview' | 'simulation' | 'recovery'

const stateLabels: Record<string, string> = {
  completed: '已完成',
  queued: '待运行（只读）',
  plan_blocked: '无解规划（保留）',
  failed: '失败（保留）',
  failed_catalog: '来源检查失败（保留）',
  ready: '可用',
}

export function DemoHub() {
  const [status, setStatus] = useState<DemoHubStatus | null>(null)
  const [overview, setOverview] = useState<DemoHubOverview | null>(null)
  const [recovery, setRecovery] = useState<RecoveryCatalog | null>(null)
  const [section, setSection] = useState<Section>('overview')
  const [simulationKey, setSimulationKey] = useState('')
  const [simulation, setSimulation] = useState<DemoSimulation | null>(null)
  const [recoveryKey, setRecoveryKey] = useState('')
  const [recoveryView, setRecoveryView] = useState<RecoveryView | null>(null)
  const [error, setError] = useState<string | null>(null)

  const read = useCallback(async <T,>(path: string): Promise<T> => {
    const res = await fetch(path)
    const value = (await res.json()) as T & { detail?: string }
    if (!res.ok) throw new Error(value.detail ?? `后端返回 ${res.status}`)
    return value
  }, [])

  const load = useCallback(async () => {
    const state = await read<DemoHubStatus>('/api/m1/demo/status')
    setStatus(state)
    if (!state.available) return
    const [meta, catalog] = await Promise.all([
      read<DemoHubOverview>('/api/m1/demo/overview'),
      read<RecoveryCatalog>('/api/m1/demo/recovery/catalog'),
    ])
    setOverview(meta)
    setRecovery(catalog)
    if (!simulationKey && meta.ideal_observations[0]) setSimulationKey(meta.ideal_observations[0].observation_key)
    if (!recoveryKey && catalog.observations[0]) setRecoveryKey(catalog.observations[0].observation_key)
  }, [read, recoveryKey, simulationKey])

  useEffect(() => {
    let cancelled = false
    void (async () => {
      if (cancelled) return
      await load()
    })().catch((err) => {
      if (!cancelled) setError(err instanceof Error ? err.message : String(err))
    })
    return () => {
      cancelled = true
    }
  }, [load])

  useEffect(() => {
    if (!simulationKey || !status?.available) return
    let cancelled = false
    void read<DemoSimulation>(`/api/m1/demo/simulation/${encodeURIComponent(simulationKey)}`)
      .then((value) => {
        if (!cancelled) setSimulation(value)
      })
      .catch((err) => {
        if (!cancelled) setError(err instanceof Error ? err.message : String(err))
      })
    return () => {
      cancelled = true
    }
  }, [read, simulationKey, status?.available])

  useEffect(() => {
    if (!recoveryKey || !status?.available) return
    let cancelled = false
    void read<RecoveryView>(`/api/m1/demo/recovery/observations/${encodeURIComponent(recoveryKey)}`)
      .then((value) => {
        if (!cancelled) setRecoveryView(value)
      })
      .catch((err) => {
        if (!cancelled) setError(err instanceof Error ? err.message : String(err))
      })
    return () => {
      cancelled = true
    }
  }, [read, recoveryKey, status?.available])

  if (status && !status.available) {
    return (
      <section className="rounded border border-amber-200 bg-amber-50 p-5">
        <h2 className="mb-2 text-base font-medium text-amber-900">M1 Demo Hub 暂不可用</h2>
        <p className="mb-2 text-sm text-amber-800">
          React 页面与 REST API 已迁入，但保存的曝光/恢复产物缺失，按原有只读来源边界拒绝加载。
        </p>
        <pre className="overflow-auto whitespace-pre-wrap rounded bg-white p-3 text-xs text-slate-600">
          {status.message}
        </pre>
        <p className="mt-2 text-xs text-amber-700">config: {status.config}</p>
      </section>
    )
  }

  const tabClass = (active: boolean) =>
    `rounded px-4 py-1.5 text-sm font-medium ${active ? 'bg-blue-600 text-white' : 'text-slate-600 hover:bg-slate-100'}`

  return (
    <div className="space-y-6">
      <section className="rounded border border-slate-200 bg-white p-5">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-base font-medium">M1 Demo Hub</h2>
            <p className="text-xs text-slate-500">保存模拟谱、曝光状态与恢复结果；全部只读，不执行新科学计算。</p>
          </div>
          <div className="flex gap-2">
            <button type="button" className={tabClass(section === 'overview')} onClick={() => setSection('overview')}>总览</button>
            <button type="button" className={tabClass(section === 'simulation')} onClick={() => setSection('simulation')}>保存模拟谱</button>
            <button type="button" className={tabClass(section === 'recovery')} onClick={() => setSection('recovery')}>反演结果</button>
          </div>
        </div>
        {error && <p className="text-sm text-red-600">错误：{error}</p>}
      </section>

      {section === 'overview' && overview && (
        <section className="rounded border border-slate-200 bg-white p-5">
          <div className="mb-4 grid grid-cols-2 gap-2 md:grid-cols-4">
            {[
              ['完成曝光任务', overview.counts.completed_tasks],
              ['保存观测', overview.counts.observations],
              ['模型分支', overview.counts.branches],
              ['保留无解规划', overview.counts.retained_plan_blocks],
            ].map(([label, value]) => (
              <div key={label} className="rounded bg-slate-50 p-3">
                <div className="text-xs text-slate-500">{label}</div>
                <div className="text-lg font-semibold">{value}</div>
              </div>
            ))}
          </div>
          <h3 className="mb-2 text-sm font-medium">曝光任务状态</h3>
          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-sm">
              <thead>
                <tr className="border-b border-slate-200 text-left text-xs text-slate-500">
                  <th className="p-2">任务</th><th className="p-2">源点</th><th className="p-2">策略</th>
                  <th className="p-2">状态</th><th className="p-2">曝光 / s</th><th className="p-2">原因</th>
                </tr>
              </thead>
              <tbody>
                {overview.exposure_rows.map((row) => (
                  <tr key={row.job_key} className="border-b border-slate-100">
                    <td className="p-2 font-mono">{row.job_key}</td>
                    <td className="p-2">{row.point_index}</td>
                    <td className="p-2 font-mono">{row.policy_id}</td>
                    <td className="p-2">{stateLabels[row.status] ?? row.status}</td>
                    <td className="p-2 font-mono">{row.plan?.selected_exposure_s ?? '—'}</td>
                    <td className="p-2 text-xs text-slate-500">{row.error?.message ?? '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {section === 'simulation' && (
        <section className="rounded border border-slate-200 bg-white p-5">
          <label className="flex flex-col gap-1 text-sm text-slate-700">
            <span>保存的理想均值</span>
            <select value={simulationKey} onChange={(e) => setSimulationKey(e.target.value)} className="rounded border border-slate-300 px-2 py-1 font-mono text-sm">
              {overview?.ideal_observations.map((observation) => (
                <option key={observation.observation_key} value={observation.observation_key}>
                  {observation.job_key} / {observation.observation_key} · {stateLabels[observation.status] ?? observation.status}
                </option>
              ))}
            </select>
          </label>
          {simulation && (
            <div className="mt-4 space-y-4">
              <p className="text-xs text-slate-500">
                {simulation.observation.job_key} / {simulation.observation.observation_key} · off ·{' '}
                {simulation.observation.exposure_s ?? '—'} s · {simulation.wavelength_m.length} 原生像素
              </p>
              <StepSpectrum centersNm={simulation.wavelength_m.map((v) => v * 1e9)} edgesNm={simulation.pixel_edges_m.map((v) => v * 1e9)} counts={simulation.observed_counts} />
              <StepSpectrum
                centersNm={simulation.wavelength_m.map((v) => v * 1e9)}
                edgesNm={simulation.pixel_edges_m.map((v) => v * 1e9)}
                counts={simulation.observed_counts}
                boundsNm={simulation.focus_wavelength_bounds_m.map((v) => v * 1e9) as [number, number]}
                color="#dc2626"
              />
            </div>
          )}
        </section>
      )}

      {section === 'recovery' && (
        <section className="rounded border border-slate-200 bg-white p-5">
          <label className="flex flex-col gap-1 text-sm text-slate-700">
            <span>保存观测</span>
            <select value={recoveryKey} onChange={(e) => setRecoveryKey(e.target.value)} className="rounded border border-slate-300 px-2 py-1 font-mono text-sm">
              {recovery?.observations.map((observation) => (
                <option key={observation.observation_key} value={observation.observation_key}>
                  {observation.job_key} / {observation.observation_key} · {observation.noise_mode}
                </option>
              ))}
            </select>
          </label>
          {recoveryView && (
            <div className="mt-4 space-y-4">
              <p className="text-sm text-slate-600">
                可用像素 {recoveryView.usable_pixels} · 分支 {recoveryView.branches.length} · 置信区间未计算
              </p>
              <SpectrumChart
                x={recoveryView.wavelength_m.map((v) => v * 1e9)}
                series={[
                  { name: '观测', data: recoveryView.observed_counts, color: '#2563eb' },
                  ...recoveryView.branches.map((branch, index) => ({
                    name: branch.model ?? `分支 ${index + 1}`,
                    data: branch.fitted_counts,
                    color: index === 0 ? '#dc2626' : '#16a34a',
                  })),
                ]}
              />
              <div className="flex flex-wrap gap-2">
                {recovery?.downloads.map((name) => (
                  <a key={name} href={`/api/m1/demo/recovery/download/${encodeURIComponent(name)}`} download={name} className="rounded border border-slate-300 px-3 py-1 text-xs hover:bg-slate-50">
                    {name}
                  </a>
                ))}
              </div>
            </div>
          )}
        </section>
      )}
    </div>
  )
}
