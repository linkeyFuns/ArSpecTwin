import { useState } from 'react'
import type { LineFitRequest, LineFitResponse } from '../types'
import { SpectrumChart } from './SpectrumChart'

const DEFAULTS: LineFitRequest = {
  line_center_nm: 750,
  line_sigma_pm: 150,
  amplitude: 0.001,
  tau_scale: 0.2,
  noise_scale: 0.05,
  initial_center_nm: 752,
  initial_sigma_pm: 180,
  max_evaluations: 200,
  sample_count: 201,
}

export function LineFit() {
  const [form, setForm] = useState<LineFitRequest>(DEFAULTS)
  const [result, setResult] = useState<LineFitResponse | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const set = (key: keyof LineFitRequest) => (e: React.ChangeEvent<HTMLInputElement>) =>
    setForm({ ...form, [key]: Number(e.target.value) })

  const num = (key: keyof LineFitRequest, step: string) => (
    <input
      type="number"
      step={step}
      value={form[key]}
      onChange={set(key)}
      className="rounded border border-slate-300 px-2 py-1 font-mono text-sm"
    />
  )

  const run = async () => {
    setBusy(true)
    setError(null)
    try {
      const res = await fetch('/api/fit/line', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(form),
      })
      if (!res.ok) throw new Error(`后端返回 ${res.status}`)
      setResult((await res.json()) as LineFitResponse)
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="space-y-6">
      <section className="rounded border border-slate-200 bg-white p-5">
        <h2 className="mb-1 text-base font-medium">谱线拟合（D5 · bounded WLS）</h2>
        <p className="mb-4 text-xs text-slate-500">
          从合成含噪光谱恢复谱线中心与线宽（Gaussian），演示有界拟合与硬预算。
        </p>
        <div className="grid grid-cols-2 gap-4 md:grid-cols-3">
          <label className="flex flex-col gap-1 text-sm text-slate-700">
            <span>真值中心 / nm</span>
            {num('line_center_nm', '1')}
          </label>
          <label className="flex flex-col gap-1 text-sm text-slate-700">
            <span>真值线宽 σ / pm</span>
            {num('line_sigma_pm', '1')}
          </label>
          <label className="flex flex-col gap-1 text-sm text-slate-700">
            <span>振幅</span>
            {num('amplitude', '0.0001')}
          </label>
          <label className="flex flex-col gap-1 text-sm text-slate-700">
            <span>光学厚度 τ</span>
            {num('tau_scale', '0.01')}
          </label>
          <label className="flex flex-col gap-1 text-sm text-slate-700">
            <span>噪声比例</span>
            {num('noise_scale', '0.01')}
          </label>
          <label className="flex flex-col gap-1 text-sm text-slate-700">
            <span>采样点数</span>
            {num('sample_count', '100')}
          </label>
          <label className="flex flex-col gap-1 text-sm text-slate-700">
            <span>初始中心 / nm</span>
            {num('initial_center_nm', '1')}
          </label>
          <label className="flex flex-col gap-1 text-sm text-slate-700">
            <span>初始线宽 σ / pm</span>
            {num('initial_sigma_pm', '1')}
          </label>
          <label className="flex flex-col gap-1 text-sm text-slate-700">
            <span>最大评估数</span>
            {num('max_evaluations', '10')}
          </label>
        </div>
        <button
          type="button"
          onClick={run}
          disabled={busy}
          className="mt-4 rounded bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-50"
        >
          {busy ? '拟合中…' : '运行拟合'}
        </button>
        {error && <p className="mt-3 text-sm text-red-600">错误：{error}</p>}
      </section>

      {result && (
        <section className="rounded border border-slate-200 bg-white p-5">
          <h2 className="mb-2 text-base font-medium">拟合结果</h2>
          <div className="mb-4 grid grid-cols-2 gap-2 text-sm md:grid-cols-4">
            <div className="rounded bg-slate-50 p-2">
              <div className="text-xs text-slate-500">中心 / nm</div>
              <div className={result.status === 'fitted' ? 'text-emerald-600' : 'text-red-600'}>
                {result.fitted_center_nm?.toFixed(3) ?? '—'}
                <span className="ml-1 text-slate-400">（真值 {result.true_center_nm}）</span>
              </div>
            </div>
            <div className="rounded bg-slate-50 p-2">
              <div className="text-xs text-slate-500">线宽 σ / pm</div>
              <div className={result.status === 'fitted' ? 'text-emerald-600' : 'text-red-600'}>
                {result.fitted_sigma_pm?.toFixed(1) ?? '—'}
                <span className="ml-1 text-slate-400">（真值 {result.true_sigma_pm}）</span>
              </div>
            </div>
            <div className="rounded bg-slate-50 p-2">
              <div className="text-xs text-slate-500">评估数</div>
              <div className="font-mono">{result.evaluations}</div>
            </div>
            <div className="rounded bg-slate-50 p-2">
              <div className="text-xs text-slate-500">目标函数</div>
              <div className="font-mono">{result.objective?.toFixed(2) ?? '—'}</div>
            </div>
          </div>

          {result.fitted.length > 0 && (
            <>
              <SpectrumChart
                x={result.wavelength_nm}
                series={[
                  { name: '观测（含噪）', data: result.observed, color: '#2563eb' },
                  { name: '拟合', data: result.fitted, color: '#dc2626' },
                ]}
              />
              <p className="mt-2 text-xs text-slate-500">蓝线 = 观测（含噪），红线 = 拟合曲线</p>
            </>
          )}

          {result.attempts.length > 0 && (
            <div className="mt-4">
              <div className="mb-1 text-xs text-slate-500">尝试记录</div>
              {result.attempts.map((a) => (
                <p key={a.start_index} className="text-xs text-slate-600">
                  #{a.start_index} · {a.status} · 评估 {a.evaluations} · 目标{' '}
                  {a.objective?.toFixed(2) ?? '—'}
                </p>
              ))}
            </div>
          )}
        </section>
      )}
    </div>
  )
}
