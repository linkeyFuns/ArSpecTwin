import { useState } from 'react'
import type { SpectrumPreviewResponse } from '../types'
import { SpectrumChart } from './SpectrumChart'

const DEFAULTS = {
  center_wavelength_nm: 750,
  gaussian_sigma_pm: 20,
  lorentz_hwhm_pm: 0,
  integrated_radiance: 0.001,
  tau_scale: 0.2,
  sample_count: 2001,
}

type Form = typeof DEFAULTS

export function SpectrumPreview() {
  const [form, setForm] = useState<Form>(DEFAULTS)
  const [data, setData] = useState<SpectrumPreviewResponse | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const field = (key: keyof Form, label: string, step: string) => (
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
    <div className="space-y-6">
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
        <section className="rounded border border-slate-200 bg-white p-5">
          <h2 className="mb-2 text-base font-medium">结果</h2>
          <p className="mb-4 text-sm text-slate-600">
            源积分 {data.source_integral.toExponential(3)} · 出射积分{' '}
            {data.emergent_integral.toExponential(3)} · 透射保留率{' '}
            {data.transfer_retained_fraction?.toFixed(4)} ·{' '}
            <span className="text-amber-600">synthetic_test_only</span>
          </p>
          <SpectrumChart
            x={data.wavelength_nm}
            series={[
              { name: '源谱密度', data: data.source_spectral_density, color: '#2563eb' },
              { name: '出射辐射', data: data.emergent_spectral_radiance, color: '#dc2626' },
            ]}
          />
          <p className="mt-2 text-xs text-slate-500">蓝线 = 源谱密度，红线 = 出射辐射（τ 吸收后）</p>
        </section>
      )}
    </div>
  )
}
