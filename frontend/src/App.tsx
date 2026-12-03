import { useEffect, useState } from 'react'

interface SpectrumPreviewResponse {
  wavelength_nm: number[]
  source_spectral_density: number[]
  emergent_spectral_radiance: number[]
  optical_depth: number[]
  source_integral: number
  emergent_integral: number
  transfer_retained_fraction: number | null
  synthetic_test_only: boolean
}

interface FormState {
  center_wavelength_nm: number
  gaussian_sigma_pm: number
  lorentz_hwhm_pm: number
  integrated_radiance: number
  tau_scale: number
  sample_count: number
}

const DEFAULTS: FormState = {
  center_wavelength_nm: 750,
  gaussian_sigma_pm: 20,
  lorentz_hwhm_pm: 0,
  integrated_radiance: 0.001,
  tau_scale: 0.2,
  sample_count: 2001,
}

function SpectrumChart({ data }: { data: SpectrumPreviewResponse }) {
  const width = 760
  const height = 360
  const pad = { l: 56, r: 16, t: 20, b: 44 }
  const n = data.wavelength_nm.length
  const x = (i: number) => pad.l + (i / (n - 1)) * (width - pad.l - pad.r)
  const yMax = Math.max(...data.source_spectral_density, ...data.emergent_spectral_radiance, 1e-30)
  const y = (v: number) => pad.t + (1 - v / yMax) * (height - pad.t - pad.b)
  const toPoints = (arr: number[]) => arr.map((v, i) => `${x(i)},${y(v)}`).join(' ')
  const wmin = data.wavelength_nm[0]
  const wmax = data.wavelength_nm[n - 1]

  return (
    <svg viewBox={`0 0 ${width} ${height}`} className="w-full border border-slate-200 bg-white">
      <line x1={pad.l} y1={pad.t} x2={pad.l} y2={height - pad.b} stroke="#cbd5e1" />
      <line x1={pad.l} y1={height - pad.b} x2={width - pad.r} y2={height - pad.b} stroke="#cbd5e1" />
      <text x={pad.l - 8} y={pad.t + 4} textAnchor="end" fontSize="11" fill="#64748b">
        {yMax.toExponential(2)}
      </text>
      <text x={pad.l - 8} y={height - pad.b + 4} textAnchor="end" fontSize="11" fill="#64748b">
        0
      </text>
      <text x={pad.l} y={height - pad.b + 20} fontSize="11" fill="#64748b">
        {wmin.toFixed(1)}
      </text>
      <text x={width - pad.r} y={height - pad.b + 20} textAnchor="end" fontSize="11" fill="#64748b">
        {wmax.toFixed(1)} nm
      </text>
      <polyline points={toPoints(data.source_spectral_density)} fill="none" stroke="#2563eb" strokeWidth="1.5" />
      <polyline
        points={toPoints(data.emergent_spectral_radiance)}
        fill="none"
        stroke="#dc2626"
        strokeWidth="1.5"
      />
    </svg>
  )
}

function App() {
  const [health, setHealth] = useState<'checking' | 'ok' | 'down'>('checking')
  const [form, setForm] = useState<FormState>(DEFAULTS)
  const [data, setData] = useState<SpectrumPreviewResponse | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    fetch('/api/health')
      .then((r) => (r.ok ? setHealth('ok') : setHealth('down')))
      .catch(() => setHealth('down'))
  }, [])

  const field = (key: keyof FormState, label: string, step?: string) => (
    <label className="flex flex-col gap-1 text-sm text-slate-700">
      <span>{label}</span>
      <input
        type="number"
        step={step}
        value={form[key]}
        onChange={(e) => setForm({ ...form, [key]: Number(e.target.value) })}
        className="rounded border border-slate-300 px-2 py-1 font-mono text-sm"
      />
    </label>
  )

  const run = async () => {
    setBusy(true)
    setError(null)
    try {
      const res = await fetch('/api/spectrum/preview', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(form),
      })
      if (!res.ok) throw new Error(`后端返回 ${res.status}`)
      setData((await res.json()) as SpectrumPreviewResponse)
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      <header className="border-b border-slate-200 bg-white px-6 py-4">
        <h1 className="text-lg font-semibold">ArSpecTwin 全栈工作台</h1>
        <p className="text-sm text-slate-500">
          后端状态：
          {health === 'ok' ? (
            <span className="text-emerald-600">已连接</span>
          ) : health === 'down' ? (
            <span className="text-red-600">未连接</span>
          ) : (
            <span className="text-slate-400">检测中…</span>
          )}
        </p>
      </header>

      <main className="mx-auto max-w-5xl px-6 py-6">
        <section className="rounded border border-slate-200 bg-white p-5">
          <h2 className="mb-4 text-base font-medium">合成光谱正演预览</h2>
          <div className="grid grid-cols-2 gap-4 md:grid-cols-3">
            {field('center_wavelength_nm', '中心波长 / nm', '0.1')}
            {field('gaussian_sigma_pm', 'Gaussian σ / pm', '0.1')}
            {field('lorentz_hwhm_pm', 'Lorentz HWHM / pm', '0.1')}
            {field('integrated_radiance', '积分辐射', '0.0001')}
            {field('tau_scale', '光学厚度 τ', '0.01')}
            {field('sample_count', '采样点数', '100')}
          </div>
          <button
            type="button"
            onClick={run}
            disabled={busy}
            className="mt-4 rounded bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-50"
          >
            {busy ? '计算中…' : '运行正演'}
          </button>
          {error && <p className="mt-3 text-sm text-red-600">错误：{error}</p>}
        </section>

        {data && (
          <section className="mt-6 rounded border border-slate-200 bg-white p-5">
            <h2 className="mb-2 text-base font-medium">结果</h2>
            <p className="mb-4 text-sm text-slate-600">
              源积分 {data.source_integral.toExponential(3)} · 出射积分{' '}
              {data.emergent_integral.toExponential(3)} · 透射保留率{' '}
              {data.transfer_retained_fraction?.toFixed(4)} ·{' '}
              <span className="text-amber-600">synthetic_test_only</span>
            </p>
            <SpectrumChart data={data} />
            <p className="mt-2 text-xs text-slate-500">
              蓝线 = 源谱密度，红线 = 出射辐射（τ 吸收后）
            </p>
          </section>
        )}
      </main>
    </div>
  )
}

export default App
