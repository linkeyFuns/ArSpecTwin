interface Series {
  name: string
  data: number[]
  color: string
}

interface SpectrumChartProps {
  x: number[]
  series: Series[]
  xLabel?: string
}

export function SpectrumChart({ x, series, xLabel = '波长 / nm' }: SpectrumChartProps) {
  const width = 760
  const height = 360
  const pad = { l: 56, r: 16, t: 20, b: 44 }
  const n = x.length
  const px = (i: number) => pad.l + (i / (n - 1)) * (width - pad.l - pad.r)
  const yMax = Math.max(...series.flatMap((s) => s.data), 1e-30)
  const py = (v: number) => pad.t + (1 - v / yMax) * (height - pad.t - pad.b)
  const toPoints = (arr: number[]) => arr.map((v, i) => `${px(i)},${py(v)}`).join(' ')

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
        {x[0]?.toFixed(1)}
      </text>
      <text x={width - pad.r} y={height - pad.b + 20} textAnchor="end" fontSize="11" fill="#64748b">
        {x[n - 1]?.toFixed(1)} {xLabel}
      </text>
      {series.map((s) => (
        <polyline key={s.name} points={toPoints(s.data)} fill="none" stroke={s.color} strokeWidth="1.5" />
      ))}
    </svg>
  )
}
