interface Series {
  name: string
  /** ``null`` means "no sample here" (e.g. a blocked or gap pixel): break the line, never interpolate. */
  data: Array<number | null>
  color: string
  dash?: string
}

interface SpectrumChartProps {
  x: number[]
  series: Series[]
  xLabel?: string
  physicalXAxis?: boolean
  allowNegativeY?: boolean
  showLegend?: boolean
}

export function SpectrumChart({
  x,
  series,
  xLabel = '波长 / nm',
  physicalXAxis = false,
  allowNegativeY = false,
  showLegend = false,
}: SpectrumChartProps) {
  const width = 760
  const height = 360
  const pad = { l: 56, r: 16, t: 20, b: 44 }
  const n = x.length
  const span = x[n - 1] - x[0]
  const px = (i: number) => {
    const position = physicalXAxis && span > 0 ? (x[i] - x[0]) / span : i / Math.max(1, n - 1)
    return pad.l + position * (width - pad.l - pad.r)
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
  // Missing samples split the polyline instead of drawing a straight jump across the gap.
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

  return (
    <>
    {showLegend && (
      <ul className="mb-2 flex flex-wrap gap-x-4 gap-y-1 text-xs text-slate-800">
        {series.map((s) => (
          <li key={s.name} className="flex items-center gap-1.5">
            <span aria-hidden="true" className="w-5 border-t-2"
              style={{ borderColor: s.color, borderTopStyle: s.dash ? 'dashed' : 'solid' }} />
            {s.name}
          </li>
        ))}
      </ul>
    )}
    <svg viewBox={`0 0 ${width} ${height}`} className="w-full border border-slate-200 bg-white">
      <line x1={pad.l} y1={pad.t} x2={pad.l} y2={height - pad.b} stroke="#cbd5e1" />
      <line x1={pad.l} y1={height - pad.b} x2={width - pad.r} y2={height - pad.b} stroke="#cbd5e1" />
      {allowNegativeY && (
        <line
          x1={pad.l}
          y1={py(0)}
          x2={width - pad.r}
          y2={py(0)}
          stroke="#94a3b8"
          strokeDasharray="4 3"
        />
      )}
      <text x={pad.l - 8} y={pad.t + 4} textAnchor="end" fontSize="11" fill="#64748b">
        {yMax.toExponential(2)}
      </text>
      {allowNegativeY && (
        <text x={pad.l - 8} y={py(0) + 4} textAnchor="end" fontSize="11" fill="#64748b">
          0
        </text>
      )}
      <text x={pad.l - 8} y={height - pad.b + 4} textAnchor="end" fontSize="11" fill="#64748b">
        {allowNegativeY ? yMin.toExponential(2) : '0'}
      </text>
      <text x={pad.l} y={height - pad.b + 20} fontSize="11" fill="#64748b">
        {x[0]?.toFixed(decimals)}
      </text>
      <text x={width - pad.r} y={height - pad.b + 20} textAnchor="end" fontSize="11" fill="#64748b">
        {x[n - 1]?.toFixed(decimals)} {xLabel}
      </text>
      {series.map((s) =>
        toSegments(s.data).map((points, index) => (
          <polyline
            key={`${s.name}-${index}`}
            points={points}
            fill="none"
            stroke={s.color}
            strokeWidth="1.5"
            strokeDasharray={s.dash}
          />
        )),
      )}
    </svg>
    </>
  )
}
