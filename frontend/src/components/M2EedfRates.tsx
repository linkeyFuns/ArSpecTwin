import { useState } from 'react'

export interface M2EedfRateResponse {
  distribution: {
    description: string
    point_count: number
    max_energy_eV: number
    represented_probability: number
    omitted_probability: number
    sha256: string
  }
  source_bindings: { role: string; path: string; sha256: string }[]
  rows: {
    family: 'ground' | 'stepwise' | 'mixing'
    process_id: string
    lower_level_id: string
    upper_level_id: string
    threshold_eV: number
    rate_coefficient_m3_s: number
    integration_min_eV: number
    integration_max_eV: number
    uncovered_probability: number
  }[]
}

export interface M2EedfCrResponse {
  simulation_assumption_only: boolean
  experimental_validation: boolean
  review_status: string
  energy_gap_convention: 'atomic_gap' | 'nominal_threshold'
  formula_version: string
  scientific_scope_note: string
  atomic_snapshot_id: string
  distribution: M2EedfRateResponse['distribution']
  source_bindings: { role: string; path: string; sha256: string }[]
  solver: {
    state_count: number
    active_process_count: number
    col_conservation_error: number
    normalization_rel_error: number
    relative_residual: number
    min_population_m3: number
    condition_number: number
  }
  rows: {
    family: 'ground' | 'stepwise' | 'mixing'
    process_id: string
    lower_level_id: string
    upper_level_id: string
    energy_gap_convention: string
    energy_gap_eV: number
    atomic_gap_eV: number
    nominal_threshold_eV: number
    forward_rate_m3_s: number
    reverse_rate_m3_s: number
    formula_version: string
  }[]
  states: {
    state_id: string
    display_name: string
    role: string
    energy_eV: number
    degeneracy: number
    density_m3: number
    fraction: number
  }[]
}

const EXAMPLE = JSON.stringify({
  energy_eV: [0, 20, 40],
  probability_per_eV: [0, 0.05, 0],
  omitted_probability: 0,
  description: '合成三角分布（0–40 eV）',
}, null, 2)

const FAMILIES: Record<M2EedfRateResponse['rows'][number]['family'], string> = {
  ground: '基态激发',
  stepwise: '逐级激发',
  mixing: '4s 混合',
}

export function M2EedfRates({ readError }: { readError: (response: Response) => Promise<string> }) {
  const [input, setInput] = useState('')
  const [gapConvention, setGapConvention] = useState<'atomic_gap' | 'nominal_threshold'>('atomic_gap')
  const [electronDensity, setElectronDensity] = useState('1e16')
  const [argonDensity, setArgonDensity] = useState('1e21')
  const [beta1s4, setBeta1s4] = useState('0.01')
  const [beta1s2, setBeta1s2] = useState('0.1')
  const [result, setResult] = useState<M2EedfRateResponse | null>(null)
  const [crResult, setCrResult] = useState<M2EedfCrResponse | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function calculate(text: string) {
    setResult(null)
    setCrResult(null)
    setError(null)
    try {
      JSON.parse(text)
    } catch {
      setError('请输入有效的 JSON。')
      return
    }

    setBusy(true)
    try {
      const response = await fetch('/api/m2/simulator/eedf-rates', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: text,
      })
      if (!response.ok) throw new Error(await readError(response))
      setResult(await response.json() as M2EedfRateResponse)
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setBusy(false)
    }
  }

  async function calculateCr(text: string) {
    setResult(null)
    setCrResult(null)
    setError(null)
    let parsed: Record<string, unknown>
    try {
      parsed = JSON.parse(text) as Record<string, unknown>
    } catch {
      setError('请输入有效的 JSON。')
      return
    }

    const ne = Number(electronDensity)
    const nAr = Number(argonDensity)
    const b4 = Number(beta1s4)
    const b2 = Number(beta1s2)
    if (!Number.isFinite(ne) || !Number.isFinite(nAr) || !Number.isFinite(b4) || !Number.isFinite(b2)) {
      setError('请输入有效的等离子体参数（ne、nAr、beta_1s4、beta_1s2）。')
      return
    }

    setBusy(true)
    try {
      const response = await fetch('/api/m2/simulator/eedf-cr', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          ...parsed,
          energy_gap_convention: gapConvention,
          electron_density_m3: ne,
          neutral_argon_density_m3: nAr,
          beta_1s4: b4,
          beta_1s2: b2,
        }),
      })
      if (!response.ok) throw new Error(await readError(response))
      setCrResult(await response.json() as M2EedfCrResponse)
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className="rounded border border-slate-200 bg-white p-5" aria-labelledby="m2-eedf-title">
      <h2 id="m2-eedf-title" className="text-base font-semibold">M2 电子能量分布（EEDF）速率诊断</h2>
      <p className="mt-2 text-sm text-slate-600">
        输入从零开始的能量网格（eV）、概率密度（eV⁻¹）和网格外概率。诊断仅计算前向碰撞速率，逐级激发和 4s 混合采用零起始假设。当前逐级通道覆盖 40 对候选 4s→4p 跃迁中的 34 对；阈值区间无数据的过程不外推，也不补零。
      </p>
      <form className="mt-4 space-y-3" onSubmit={(event) => {
        event.preventDefault()
        if (!busy) void calculate(input)
      }}>
        <label className="block text-sm font-medium" htmlFor="m2-eedf-input">分布参数（JSON）</label>
        <textarea
          id="m2-eedf-input"
          rows={7}
          spellCheck={false}
          className="block w-full rounded border border-slate-300 p-3 font-mono text-sm"
          value={input}
          onChange={(event) => setInput(event.target.value)}
          disabled={busy}
        />
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
          <label className="text-xs">
            可逆能隙口径
            <select
              value={gapConvention}
              onChange={(event) => setGapConvention(event.target.value as 'atomic_gap' | 'nominal_threshold')}
              disabled={busy}
              className="mt-1 block w-full rounded border border-slate-300 px-2 py-1.5 text-xs"
            >
              <option value="atomic_gap">atomic_gap（原子能隙）</option>
              <option value="nominal_threshold">nominal_threshold（名义阈值）</option>
            </select>
          </label>
          <label className="text-xs">
            电子密度 ne (m⁻³)
            <input type="text" value={electronDensity} onChange={(e) => setElectronDensity(e.target.value)}
              disabled={busy} className="mt-1 block w-full rounded border border-slate-300 px-2 py-1.5 font-mono text-xs" />
          </label>
          <label className="text-xs">
            中性氩密度 nAr (m⁻³)
            <input type="text" value={argonDensity} onChange={(e) => setArgonDensity(e.target.value)}
              disabled={busy} className="mt-1 block w-full rounded border border-slate-300 px-2 py-1.5 font-mono text-xs" />
          </label>
          <label className="text-xs">
            β₁ₛ₄
            <input type="text" value={beta1s4} onChange={(e) => setBeta1s4(e.target.value)}
              disabled={busy} className="mt-1 block w-full rounded border border-slate-300 px-2 py-1.5 font-mono text-xs" />
          </label>
          <label className="text-xs">
            β₁ₛ₂
            <input type="text" value={beta1s2} onChange={(e) => setBeta1s2(e.target.value)}
              disabled={busy} className="mt-1 block w-full rounded border border-slate-300 px-2 py-1.5 font-mono text-xs" />
          </label>
        </div>
        <div className="flex flex-wrap gap-3">
          <button type="submit" disabled={busy || !input.trim()}
            className="rounded bg-sky-700 px-3 py-2 text-sm font-medium text-white disabled:opacity-50">
            {busy ? '计算中…' : '计算前向速率'}
          </button>
          <button type="button" disabled={busy || !input.trim()} onClick={() => void calculateCr(input)}
            className="rounded bg-emerald-700 px-3 py-2 text-sm font-medium text-white disabled:opacity-50">
            {busy ? '计算中…' : '计算正逆速率与 CR 布居'}
          </button>
          <button type="button" onClick={() => setInput(EXAMPLE)} disabled={busy}
            className="rounded border border-slate-300 px-3 py-2 text-sm disabled:opacity-50">
            填入合成示例
          </button>
        </div>
      </form>
      {error && <p role="alert" className="mt-4 break-words rounded bg-red-50 p-3 text-sm text-red-800">{error}</p>}
      {result && (
        <div className="mt-5 space-y-3">
          <p role="status" className="break-words text-sm text-slate-700">
            {result.distribution.description} · {result.rows.length} 个通道 ·{' '}
            {result.distribution.point_count} 个能量点 · 0–{result.distribution.max_energy_eV} eV
          </p>
          <div role="region" aria-label="EEDF 前向速率账本" tabIndex={0} className="max-h-96 overflow-auto">
            <table className="w-full whitespace-nowrap text-left text-xs">
              <thead className="sticky top-0 bg-slate-100 text-slate-700">
                <tr>
                  <th scope="col" className="p-2">通道类型</th>
                  <th scope="col" className="p-2">状态与过程 ID</th>
                  <th scope="col" className="p-2">阈值（eV）</th>
                  <th scope="col" className="p-2">积分区间（eV）</th>
                  <th scope="col" className="p-2">速率系数（m³/s）</th>
                  <th scope="col" className="p-2">未覆盖概率</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {result.rows.map((row) => (
                  <tr key={`${row.family}/${row.process_id}`}>
                    <td className="p-2">{FAMILIES[row.family]}</td>
                    <td className="p-2">
                      {row.lower_level_id} → {row.upper_level_id}
                      <div className="font-mono text-slate-500">{row.process_id}</div>
                    </td>
                    <td className="p-2 tabular-nums">{row.threshold_eV}</td>
                    <td className="p-2 tabular-nums">{row.integration_min_eV}–{row.integration_max_eV}</td>
                    <td className="p-2 tabular-nums">{row.rate_coefficient_m3_s.toExponential(6)}</td>
                    <td className="p-2 tabular-nums">{row.uncovered_probability.toExponential(3)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <details className="text-xs text-slate-700">
            <summary className="cursor-pointer font-medium">分布与数据来源</summary>
            <p className="mt-2">网格内概率 {result.distribution.represented_probability} · 网格外概率 {result.distribution.omitted_probability}</p>
            <p className="mt-1 break-all font-mono">{result.distribution.sha256}</p>
            <ul className="mt-2 space-y-1">
              {result.source_bindings.map((source) => (
                <li key={`${source.role}/${source.path}`} className="break-all">
                  {source.path} <span className="font-mono">{source.sha256}</span>
                </li>
              ))}
            </ul>
          </details>
        </div>
      )}
      {crResult && (
        <div className="mt-5 space-y-4">
          <p role="status" className="break-words text-sm text-slate-700">
            {crResult.distribution.description} · {crResult.solver.state_count} 态 / {crResult.solver.active_process_count} 过程 ·
            口径 {crResult.energy_gap_convention} · 审查状态 {crResult.review_status} ·{' '}
            列守恒误差 {crResult.solver.col_conservation_error.toExponential(2)} · 相对残差 {crResult.solver.relative_residual.toExponential(2)}
          </p>
          <p className="text-xs text-amber-800">{crResult.scientific_scope_note}</p>
          <div role="region" aria-label="EEDF 正逆速率账本" tabIndex={0} className="max-h-80 overflow-auto">
            <table className="w-full whitespace-nowrap text-left text-xs">
              <thead className="sticky top-0 bg-slate-100 text-slate-700">
                <tr>
                  <th scope="col" className="p-2">通道类型</th>
                  <th scope="col" className="p-2">状态与过程 ID</th>
                  <th scope="col" className="p-2">能隙（eV）</th>
                  <th scope="col" className="p-2">前向速率（m³/s）</th>
                  <th scope="col" className="p-2">逆向速率（m³/s）</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {crResult.rows.map((row) => (
                  <tr key={`${row.family}/${row.process_id}`}>
                    <td className="p-2">{FAMILIES[row.family]}</td>
                    <td className="p-2">
                      {row.lower_level_id} ↔ {row.upper_level_id}
                      <div className="font-mono text-slate-500">{row.process_id}</div>
                    </td>
                    <td className="p-2 tabular-nums">{row.energy_gap_eV.toFixed(6)}</td>
                    <td className="p-2 tabular-nums">{row.forward_rate_m3_s.toExponential(6)}</td>
                    <td className="p-2 tabular-nums">{row.reverse_rate_m3_s.toExponential(6)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div role="region" aria-label="15 态 EEDF CR 稳态布居" tabIndex={0} className="max-h-72 overflow-auto">
            <table className="w-full whitespace-nowrap text-left text-xs">
              <thead className="sticky top-0 bg-slate-100 text-slate-700">
                <tr>
                  <th scope="col" className="p-2">能级</th>
                  <th scope="col" className="p-2">类别</th>
                  <th scope="col" className="p-2">能量（eV）</th>
                  <th scope="col" className="p-2">布居密度（m⁻³）</th>
                  <th scope="col" className="p-2">占比</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {crResult.states.map((st) => (
                  <tr key={st.state_id}>
                    <td className="p-2">{st.display_name} <span className="font-mono text-slate-500">({st.state_id})</span></td>
                    <td className="p-2">{st.role}</td>
                    <td className="p-2 tabular-nums">{st.energy_eV.toFixed(6)}</td>
                    <td className="p-2 tabular-nums">{st.density_m3.toExponential(6)}</td>
                    <td className="p-2 tabular-nums">{st.fraction.toExponential(4)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </section>
  )
}
