export interface SpectrumSeries {
  name: string
  data: Array<number | null>
  color: string
  dash?: string
}

interface SpectrumChartProps {
  x: number[]
  series: SpectrumSeries[]
  xLabel?: string
  yLabel?: string
  physicalXAxis?: boolean
  allowNegativeY?: boolean
  showLegend?: boolean
}

export function SpectrumChart({
  x,
  series,
  xLabel = '波长 / nm',
  yLabel,
  physicalXAxis = false,
  allowNegativeY = false,
  showLegend = true,
}: SpectrumChartProps) {
  if (x.length < 2) {
    return (
      <div className="rounded-md border border-slate-200 bg-slate-50 p-4 text-xs text-slate-500">
        无可绘制光谱数据点。
      </div>
    )
  }
  const width = 760
  const height = 340
  const pad = { l: 60, r: 18, t: 18, b: 44 }
  const n = x.length
  const span = x[n - 1] - x[0]
  const px = (i: number) => {
    const pos = physicalXAxis && span > 0 ? (x[i] - x[0]) / span : i / Math.max(1, n - 1)
    return pad.l + pos * (width - pad.l - pad.r)
  }
  const decimals = physicalXAxis && span < 1 ? 3 : 1
  const finite = series.flatMap((s) =>
    s.data.filter((v): v is number => typeof v === 'number' && Number.isFinite(v)),
  )
  let yMin = 0
  let yMax = Math.max(...finite, 1e-30)
  if (allowNegativeY) {
    const maxAbs = Math.max(...finite.map((v) => Math.abs(v)), 1e-12)
    yMin = -maxAbs
    yMax = maxAbs
  }
  const ySpan = Math.max(yMax - yMin, 1e-30)
  const py = (v: number) => pad.t + ((yMax - v) / ySpan) * (height - pad.t - pad.b)

  const toSegments = (arr: Array<number | null>) => {
    const segments: string[] = []
    let current: string[] = []
    arr.forEach((value, index) => {
      if (typeof value === 'number' && Number.isFinite(value)) {
        current.push(`${px(index)},${py(value)}`)
        return
      }
      if (current.length > 0) {
        segments.push(current.join(' '))
        current = []
      }
    })
    if (current.length > 0) segments.push(current.join(' '))
    return segments
  }

  const ticks = [0, 0.25, 0.5, 0.75, 1]

  return (
    <div className="space-y-2">
      {showLegend && series.length > 0 && (
        <ul className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-slate-700">
          {series.map((s) => (
            <li key={s.name} className="flex items-center gap-1.5">
              <span
                aria-hidden="true"
                className="w-5 border-t-2"
                style={{ borderColor: s.color, borderTopStyle: s.dash ? 'dashed' : 'solid' }}
              />
              {s.name}
            </li>
          ))}
        </ul>
      )}
      <svg viewBox={`0 0 ${width} ${height}`} className="w-full rounded border border-slate-200 bg-white">
        <line x1={pad.l} y1={pad.t} x2={pad.l} y2={height - pad.b} stroke="#cbd5e1" />
        <line x1={pad.l} y1={height - pad.b} x2={width - pad.r} y2={height - pad.b} stroke="#cbd5e1" />
        {allowNegativeY && (
          <line x1={pad.l} y1={py(0)} x2={width - pad.r} y2={py(0)} stroke="#94a3b8" strokeDasharray="4 3" />
        )}
        {series.map((s) =>
          toSegments(s.data).map((pts, idx) => (
            <polyline
              key={`${s.name}-${idx}`}
              fill="none"
              stroke={s.color}
              strokeWidth="1.6"
              strokeDasharray={s.dash}
              points={pts}
            />
          )),
        )}
        {ticks.map((t) => {
          const i = Math.round(t * (n - 1))
          const label = physicalXAxis ? (x[0] + t * span).toFixed(decimals) : x[i].toFixed(decimals)
          const tx = pad.l + t * (width - pad.l - pad.r)
          return (
            <g key={`xt-${t}`}>
              <line x1={tx} y1={height - pad.b} x2={tx} y2={height - pad.b + 4} stroke="#94a3b8" />
              <text x={tx} y={height - pad.b + 16} fontSize="10" textAnchor="middle" fill="#475569">
                {label}
              </text>
            </g>
          )
        })}
        {[0, 0.5, 1].map((t) => {
          const v = yMin + t * (yMax - yMin)
          const ty = py(v)
          return (
            <text key={`yt-${t}`} x={pad.l - 6} y={ty + 3} fontSize="9.5" textAnchor="end" fill="#475569">
              {v === 0 ? '0' : v.toExponential(1)}
            </text>
          )
        })}
        <text x={(pad.l + width - pad.r) / 2} y={height - 8} fontSize="11" textAnchor="middle" fill="#334155">
          {xLabel}
        </text>
        {yLabel && (
          <text
            x={14}
            y={(pad.t + height - pad.b) / 2}
            fontSize="10"
            textAnchor="middle"
            fill="#475569"
            transform={`rotate(-90 14 ${(pad.t + height - pad.b) / 2})`}
          >
            {yLabel}
          </text>
        )}
      </svg>
    </div>
  )
}
