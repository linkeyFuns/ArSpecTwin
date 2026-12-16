interface ScanHeatmapProps {
  x: number[]
  y: string[]
  matrix: number[][]
  title: string
  xLabel: string
}

export function ScanHeatmap({ x, y, matrix, title, xLabel }: ScanHeatmapProps) {
  if (x.length === 0 || y.length === 0 || matrix.length === 0) return null
  const cellW = 46
  const cellH = 24
  const padL = 68
  const padT = 28
  const padR = 16
  const padB = 34
  const width = padL + x.length * cellW + padR
  const height = padT + y.length * cellH + padB
  const flat = matrix.flat()
  const vmin = Math.min(...flat)
  const vmax = Math.max(...flat)

  const color = (v: number) => {
    const t = vmax === vmin ? 0.5 : (v - vmin) / (vmax - vmin)
    return `rgba(24, 75, 84, ${(0.08 + 0.88 * t).toFixed(3)})`
  }

  const xticks = x.length <= 9 ? x : [x[0], x[Math.floor(x.length / 2)], x[x.length - 1]]

  return (
    <div className="space-y-1.5">
      <h3 className="text-xs font-semibold text-slate-700">{title}</h3>
      <svg viewBox={`0 0 ${width} ${height}`} className="w-full rounded border border-slate-200 bg-white">
        {matrix.map((row, ti) =>
          row.map((v, ci) => (
            <rect
              key={`${ti}-${ci}`}
              x={padL + ci * cellW}
              y={padT + ti * cellH}
              width={cellW - 1}
              height={cellH - 1}
              fill={color(v)}
            >
              <title>{`${y[ti]} · ${x[ci].toFixed(2)} ${xLabel} · ${v.toFixed(2)}`}</title>
            </rect>
          )),
        )}
        {xticks.map((v, i) => (
          <text
            key={`xt-${i}`}
            x={padL + (x.length - 1) * (i / Math.max(1, xticks.length - 1)) * cellW + cellW / 2}
            y={height - padB + 16}
            fontSize="10"
            textAnchor="middle"
            fill="#475569"
          >
            {v.toFixed(1)}
          </text>
        ))}
        {y.map((label, ti) => (
          <text
            key={`yt-${ti}`}
            x={padL - 6}
            y={padT + ti * cellH + cellH / 2 + 3}
            fontSize="10"
            textAnchor="end"
            fill="#475569"
          >
            {label}
          </text>
        ))}
        <text x={padL + (x.length * cellW) / 2} y={padT - 8} fontSize="10" textAnchor="middle" fill="#64748b">
          {xLabel}
        </text>
      </svg>
    </div>
  )
}
