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
  const [result, setResult] = useState<M2EedfRateResponse | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function calculate(text: string) {
    setResult(null)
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
        <div className="flex flex-wrap gap-3">
          <button type="submit" disabled={busy || !input.trim()}
            className="rounded bg-sky-700 px-3 py-2 text-sm font-medium text-white disabled:opacity-50">
            {busy ? '计算中…' : '计算前向速率'}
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
    </section>
  )
}
