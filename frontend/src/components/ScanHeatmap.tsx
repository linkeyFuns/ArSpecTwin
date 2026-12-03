interface ScanHeatmapProps {
  x: number[]
  y: string[]
  matrix: number[][]
  title: string
  xLabel: string
}

export function ScanHeatmap({ x, y, matrix, title, xLabel }: ScanHeatmapProps) {
  const cellW = 46
  const cellH = 24
  const padL = 64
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
    return `rgba(37, 99, 235, ${(0.06 + 0.94 * t).toFixed(3)})`
  }

  const xticks = x.length <= 9 ? x : [x[0], x[Math.floor(x.length / 2)], x[x.length - 1]]

  return (
    <div>
      <h3 className="mb-1 text-sm font-medium text-slate-700">{title}</h3>
      <svg viewBox={`0 0 ${width} ${height}`} className="w-full border border-slate-200 bg-white">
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
              <title>{`${y[ti]} · ${x[ci].toFixed(1)} ${xLabel} · ${v.toFixed(1)}`}</title>
            </rect>
          )),
        )}
        {xticks.map((v, i) => (
          <text
            key={`xt-${i}`}
            x={padL + (x.length - 1) * (i / (xticks.length - 1)) * cellW + cellW / 2}
            y={height - padB + 16}
            fontSize="10"
            textAnchor="middle"
            fill="#64748b"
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
            fill="#64748b"
          >
            {label}
          </text>
        ))}
        <text x={padL + (x.length * cellW) / 2} y={padT - 8} fontSize="10" textAnchor="middle" fill="#94a3b8">
          {xLabel}
        </text>
      </svg>
    </div>
  )
}
