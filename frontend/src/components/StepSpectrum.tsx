interface StepSpectrumProps {
  centersNm: number[]
  edgesNm: number[]
  counts: number[]
  boundsNm?: [number, number]
  color?: string
}

export function StepSpectrum({
  centersNm,
  edgesNm,
  counts,
  boundsNm,
  color = '#2563eb',
}: StepSpectrumProps) {
  const width = 760
  const height = 300
  const pad = { l: 60, r: 16, t: 20, b: 42 }
  const lo = boundsNm?.[0] ?? edgesNm[0]
  const hi = boundsNm?.[1] ?? edgesNm[edgesNm.length - 1]
  const visible = centersNm
    .map((center, index) => ({ center, index }))
    .filter(({ center }) => center >= lo && center < hi)
  const max = Math.max(1, ...visible.map(({ index }) => counts[index])) * 1.1
  const px = (value: number) => pad.l + ((value - lo) / (hi - lo)) * (width - pad.l - pad.r)
  const py = (value: number) => pad.t + (1 - value / max) * (height - pad.t - pad.b)

  let path = ''
  let active = false
  for (const { index } of visible) {
    const a = Math.max(lo, edgesNm[index])
    const b = Math.min(hi, edgesNm[index + 1])
    if (b <= a) continue
    path += `${active ? 'L' : 'M'}${px(a)},${py(counts[index])}L${px(b)},${py(counts[index])}`
    active = true
  }

  return (
    <svg viewBox={`0 0 ${width} ${height}`} className="w-full border border-slate-200 bg-white">
      <line x1={pad.l} y1={pad.t} x2={pad.l} y2={height - pad.b} stroke="#cbd5e1" />
      <line x1={pad.l} y1={height - pad.b} x2={width - pad.r} y2={height - pad.b} stroke="#cbd5e1" />
      <text x={pad.l - 8} y={pad.t + 4} textAnchor="end" fontSize="11" fill="#64748b">
        {max.toExponential(1)}
      </text>
      <text x={pad.l} y={height - pad.b + 20} fontSize="11" fill="#64748b">
        {lo.toFixed(1)}
      </text>
      <text x={width - pad.r} y={height - pad.b + 20} textAnchor="end" fontSize="11" fill="#64748b">
        {hi.toFixed(1)} nm
      </text>
      <path d={path} fill="none" stroke={color} strokeWidth="1.4" />
    </svg>
  )
}
