interface Trace {
  slot?: string
  counts: Array<number | null>
}

const colors = ['#2563eb', '#dc2626', '#16a34a', '#d97706', '#7c3aed', '#0891b2']

export function TraceChart({ x, traces }: { x: number[]; traces: Trace[] }) {
  const width = 760
  const height = 320
  const pad = { l: 60, r: 16, t: 20, b: 42 }
  const finite = traces.flatMap((trace) => trace.counts).filter((v): v is number => v !== null && Number.isFinite(v))
  const max = Math.max(1, ...finite) * 1.1
  const lo = x[0] ?? 0
  const hi = x[x.length - 1] ?? 1
  const px = (value: number) => pad.l + ((value - lo) / (hi - lo || 1)) * (width - pad.l - pad.r)
  const py = (value: number) => pad.t + (1 - value / max) * (height - pad.t - pad.b)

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
      {traces.map((trace, index) => {
        let path = ''
        let active = false
        trace.counts.forEach((value, i) => {
          if (value === null || !Number.isFinite(value) || !Number.isFinite(x[i])) {
            active = false
            return
          }
          path += `${active ? 'L' : 'M'}${px(x[i])},${py(value)}`
          active = true
        })
        return (
          <path
            key={index}
            d={path}
            fill="none"
            stroke={colors[index % colors.length]}
            strokeWidth="1.3"
          />
        )
      })}
    </svg>
  )
}
