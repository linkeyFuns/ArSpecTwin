import { useEffect, useId, useMemo, useRef, useState, type PointerEvent as ReactPointerEvent } from 'react'

export interface SpectrumSeries {
  name: string
  data: Array<number | null>
  color: string
  dash?: string
}

export interface SpectrumPeakMarker {
  x: number
  label?: string
  color?: string
}

interface SpectrumChartProps {
  x: number[]
  series: SpectrumSeries[]
  xLabel?: string
  yLabel?: string
  physicalXAxis?: boolean
  allowNegativeY?: boolean
  showLegend?: boolean
  height?: number
  peaks?: SpectrumPeakMarker[]
  emptyMessage?: string
  ariaLabel?: string
}

const PAD = { l: 66, r: 20, t: 20, b: 48 }
const CHART_WIDTH = 920

function formatTick(value: number, span: number): string {
  if (value === 0) return '0'
  const abs = Math.abs(value)
  if (abs >= 1e4 || abs < 1e-3) return value.toExponential(1).replace('e+', 'e')
  const digits = span < 0.5 ? 4 : span < 5 ? 3 : span < 50 ? 2 : span < 500 ? 1 : 0
  return value.toFixed(digits)
}

function formatReadout(value: number, span: number): string {
  if (!Number.isFinite(value)) return '—'
  if (value !== 0 && (Math.abs(value) >= 1e5 || Math.abs(value) < 1e-3)) {
    return value.toExponential(4)
  }
  return value.toFixed(span < 0.5 ? 4 : 3)
}

function buildLinearTicks(min: number, max: number, count = 5): number[] {
  if (!(max > min)) return [min]
  return Array.from({ length: count }, (_, index) => min + ((max - min) * index) / (count - 1))
}

function buildLogTicks(logMin: number, logMax: number): number[] {
  const ticks: number[] = []
  const start = Math.ceil(logMin)
  const end = Math.floor(logMax)
  if (end - start <= 12) {
    for (let exponent = start; exponent <= end; exponent += 1) ticks.push(10 ** exponent)
  } else {
    const step = Math.ceil((end - start) / 5)
    for (let exponent = start; exponent <= end; exponent += step) ticks.push(10 ** exponent)
  }
  if (ticks.length === 0) return [10 ** logMin, 10 ** logMax]
  return ticks
}

export function SpectrumChart({
  x,
  series,
  xLabel = '波长 / nm',
  yLabel,
  physicalXAxis = false,
  allowNegativeY = false,
  showLegend = true,
  height = 340,
  peaks = [],
  emptyMessage = '无可绘制光谱数据点。',
  ariaLabel = '光谱曲线图',
}: SpectrumChartProps) {
  const svgRef = useRef<SVGSVGElement | null>(null)
  const clipId = `spectrum-plot-clip-${useId().replace(/[^a-zA-Z0-9_-]/g, '')}`
  const [logY, setLogY] = useState(false)
  const [viewStore, setViewStore] = useState<{ key: string; range: { min: number; max: number } | null } | null>(null)
  const [hoverStore, setHoverStore] = useState<{ key: string; index: number | null } | null>(null)
  const [drag, setDrag] = useState<{ pointerId: number; startX: number; startMin: number; startMax: number } | null>(null)
  const resetKey = `${x.length}:${x[0] ?? ''}:${x[x.length - 1] ?? ''}`
  const viewRange = viewStore?.key === resetKey ? viewStore.range : null
  const setViewRange = (range: { min: number; max: number } | null) => setViewStore({ key: resetKey, range })
  const hoverIndex = hoverStore?.key === resetKey ? hoverStore.index : null
  const setHoverIndex = (index: number | null) => setHoverStore({ key: resetKey, index })

  const fullDomain = useMemo(() => {
    const finiteX = x.filter((value) => Number.isFinite(value))
    if (finiteX.length === 0) return { min: 0, max: 1 }
    const min = Math.min(...finiteX)
    const max = Math.max(...finiteX)
    return max > min ? { min, max } : { min: min - 0.5, max: max + 0.5 }
  }, [x])

  const view = viewRange ?? fullDomain
  const viewSpan = Math.max(view.max - view.min, 1e-12)
  const plotW = CHART_WIDTH - PAD.l - PAD.r
  const plotH = height - PAD.t - PAD.b

  const visibleValues = useMemo(() => {
    const values: number[] = []
    for (const item of series) {
      for (let index = 0; index < item.data.length; index += 1) {
        const value = item.data[index]
        const xv = x[index]
        if (typeof value !== 'number' || !Number.isFinite(value)) continue
        if (typeof xv !== 'number' || !Number.isFinite(xv)) continue
        if (xv < view.min - 1e-12 || xv > view.max + 1e-12) continue
        values.push(value)
      }
    }
    return values
  }, [series, x, view.min, view.max])

  const hasPositive = visibleValues.some((value) => value > 0)
  const activeLog = logY && hasPositive
  const hasNonPositiveVisible = visibleValues.some((value) => value <= 0)

  let yMin = 0
  let yMax = 1
  if (activeLog) {
    const positive = visibleValues.filter((value) => value > 0)
    const logMin = Math.log10(Math.min(...positive))
    const logMax = Math.log10(Math.max(...positive))
    yMin = logMin === logMax ? logMin - 0.5 : logMin
    yMax = logMin === logMax ? logMax + 0.5 : logMax
  } else {
    const finite = visibleValues.length > 0 ? visibleValues : series.flatMap((item) =>
      item.data.filter((value): value is number => typeof value === 'number' && Number.isFinite(value)),
    )
    const fallback = finite.length > 0 ? finite : [0, 1]
    if (allowNegativeY) {
      const maxAbs = Math.max(...fallback.map((value) => Math.abs(value)), 1e-12)
      yMin = -maxAbs
      yMax = maxAbs
    } else {
      yMin = 0
      yMax = Math.max(...fallback, 1e-30)
      if (!(yMax > yMin)) yMax = yMin + 1
    }
  }

  const xToPixel = (xv: number) => PAD.l + ((xv - view.min) / viewSpan) * plotW
  const pixelToX = (px: number) => view.min + ((px - PAD.l) / plotW) * viewSpan
  const valueToPixel = (value: number): number | null => {
    if (!Number.isFinite(value)) return null
    if (activeLog) {
      if (value <= 0) return null
      return PAD.t + ((yMax - Math.log10(value)) / (yMax - yMin)) * plotH
    }
    return PAD.t + ((yMax - value) / (yMax - yMin)) * plotH
  }

  const toSegments = (arr: Array<number | null>) => {
    const segments: string[] = []
    let current: string[] = []
    arr.forEach((value, index) => {
      const xv = x[index]
      if (typeof value !== 'number' || !Number.isFinite(value) || typeof xv !== 'number' || !Number.isFinite(xv)) {
        if (current.length > 0) {
          segments.push(current.join(' '))
          current = []
        }
        return
      }
      const yPx = valueToPixel(value)
      if (yPx === null) {
        if (current.length > 0) {
          segments.push(current.join(' '))
          current = []
        }
        return
      }
      const xPx = xToPixel(xv)
      current.push(`${xPx.toFixed(2)},${yPx.toFixed(2)}`)
    })
    if (current.length > 0) segments.push(current.join(' '))
    return segments
  }

  const zoomAround = (factor: number, anchorX: number) => {
    const nextSpan = Math.max(viewSpan * factor, (fullDomain.max - fullDomain.min) / 500)
    const ratio = (anchorX - view.min) / viewSpan
    let nextMin = anchorX - ratio * nextSpan
    let nextMax = nextMin + nextSpan
    if (nextMin < fullDomain.min) {
      nextMin = fullDomain.min
      nextMax = nextMin + nextSpan
    }
    if (nextMax > fullDomain.max) {
      nextMax = fullDomain.max
      nextMin = Math.max(fullDomain.min, nextMax - nextSpan)
    }
    if (nextMax - nextMin < fullDomain.max - fullDomain.min) {
      setViewRange({ min: nextMin, max: nextMax })
    } else {
      setViewRange(null)
    }
  }

  useEffect(() => {
    const svg = svgRef.current
    if (!svg) return undefined
    const listener = (event: WheelEvent) => {
      const rect = svg.getBoundingClientRect()
      const svgX = ((event.clientX - rect.left) / rect.width) * CHART_WIDTH
      if (svgX < PAD.l || svgX > CHART_WIDTH - PAD.r) return
      event.preventDefault()
      const anchorX = view.min + ((svgX - PAD.l) / plotW) * viewSpan
      const factor = event.deltaY > 0 ? 1.2 : 1 / 1.2
      const nextSpan = Math.min(
        Math.max(viewSpan * factor, (fullDomain.max - fullDomain.min) / 500),
        fullDomain.max - fullDomain.min,
      )
      const ratio = (anchorX - view.min) / viewSpan
      let nextMin = anchorX - ratio * nextSpan
      let nextMax = nextMin + nextSpan
      if (nextMin < fullDomain.min) {
        nextMin = fullDomain.min
        nextMax = nextMin + nextSpan
      }
      if (nextMax > fullDomain.max) {
        nextMax = fullDomain.max
        nextMin = Math.max(fullDomain.min, nextMax - nextSpan)
      }
      if (nextMax - nextMin >= fullDomain.max - fullDomain.min - 1e-12) setViewStore({ key: resetKey, range: null })
      else setViewStore({ key: resetKey, range: { min: nextMin, max: nextMax } })
    }
    svg.addEventListener('wheel', listener, { passive: false })
    return () => svg.removeEventListener('wheel', listener)
  }, [fullDomain.max, fullDomain.min, plotW, resetKey, view.max, view.min, viewSpan])

  const nearestIndex = (targetX: number): number | null => {
    let best = -1
    let bestDistance = Infinity
    for (let index = 0; index < x.length; index += 1) {
      const xv = x[index]
      if (!Number.isFinite(xv)) continue
      const distance = Math.abs(xv - targetX)
      if (distance < bestDistance) {
        bestDistance = distance
        best = index
      }
    }
    return best >= 0 ? best : null
  }

  const updateHover = (event: ReactPointerEvent<SVGSVGElement>) => {
    const rect = event.currentTarget.getBoundingClientRect()
    const svgX = ((event.clientX - rect.left) / rect.width) * CHART_WIDTH
    if (svgX < PAD.l || svgX > CHART_WIDTH - PAD.r) {
      setHoverIndex(null)
      return
    }
    const target = pixelToX(svgX)
    if (target < fullDomain.min || target > fullDomain.max) {
      setHoverIndex(null)
      return
    }
    setHoverIndex(nearestIndex(target))
  }

  const handlePointerDown = (event: ReactPointerEvent<SVGSVGElement>) => {
    if (event.button !== 0) return
    event.currentTarget.setPointerCapture(event.pointerId)
    setDrag({
      pointerId: event.pointerId,
      startX: event.clientX,
      startMin: view.min,
      startMax: view.max,
    })
  }

  const handlePointerMove = (event: ReactPointerEvent<SVGSVGElement>) => {
    if (drag && drag.pointerId === event.pointerId) {
      const rect = event.currentTarget.getBoundingClientRect()
      const deltaSvg = ((event.clientX - drag.startX) / rect.width) * CHART_WIDTH
      const shift = -(deltaSvg / plotW) * (drag.startMax - drag.startMin)
      let nextMin = drag.startMin + shift
      let nextMax = drag.startMax + shift
      if (nextMin < fullDomain.min) {
        nextMin = fullDomain.min
        nextMax = nextMin + (drag.startMax - drag.startMin)
      }
      if (nextMax > fullDomain.max) {
        nextMax = fullDomain.max
        nextMin = Math.max(fullDomain.min, nextMax - (drag.startMax - drag.startMin))
      }
      if (drag.startMax - drag.startMin < fullDomain.max - fullDomain.min) {
        setViewRange({ min: nextMin, max: nextMax })
      }
      return
    }
    updateHover(event)
  }

  const handlePointerUp = (event: ReactPointerEvent<SVGSVGElement>) => {
    if (drag && drag.pointerId === event.pointerId) {
      setDrag(null)
      if (event.currentTarget.hasPointerCapture(event.pointerId)) {
        event.currentTarget.releasePointerCapture(event.pointerId)
      }
    }
  }

  if (x.length < 2 || series.length === 0) {
    return (
      <div className="rounded-md border border-slate-200 bg-slate-50 p-4 text-xs text-slate-500" data-testid="spectrum-chart">
        {emptyMessage}
      </div>
    )
  }

  const xTicks = buildLinearTicks(view.min, view.max, 5)
  const yTicks = activeLog ? buildLogTicks(yMin, yMax) : buildLinearTicks(yMin, yMax, 5)
  const hoverX = hoverIndex !== null ? x[hoverIndex] : null
  const hoverXV = hoverX
  const xUnitLabel = xLabel
  const zoomed = view.min > fullDomain.min + 1e-12 || view.max < fullDomain.max - 1e-12

  return (
    <div className="spectrum-chart space-y-2" data-testid="spectrum-chart" data-physical-x={physicalXAxis ? 'true' : 'false'}>
      <div className="flex flex-wrap items-center gap-2 text-xs">
        <div className="flex items-center gap-1 rounded-md border border-slate-200 bg-slate-50 p-0.5">
          <button
            type="button"
            className="spectrum-tool-button"
            onClick={() => zoomAround(0.75, (view.min + view.max) / 2)}
            aria-label="放大光谱横轴"
          >
            放大
          </button>
          <button
            type="button"
            className="spectrum-tool-button"
            onClick={() => zoomAround(1 / 0.75, (view.min + view.max) / 2)}
            aria-label="缩小光谱横轴"
          >
            缩小
          </button>
          <button
            type="button"
            className="spectrum-tool-button"
            onClick={() => setViewRange(null)}
            disabled={!zoomed}
            aria-label="重置光谱视图"
          >
            重置视图
          </button>
        </div>
        <button
          type="button"
          className={`spectrum-tool-button border ${activeLog ? 'border-[#276c72] bg-[#e8f2f2] text-[#184b54]' : 'border-slate-200 bg-white text-slate-700'}`}
          onClick={() => setLogY((value) => !value)}
          disabled={!hasPositive && !logY}
          aria-label={activeLog ? '切换为线性纵轴' : '切换为对数纵轴'}
          aria-pressed={activeLog}
        >
          {activeLog ? '纵轴：对数' : '纵轴：线性'}
        </button>
        <span className="text-[11px] text-slate-500">
          横轴范围 {formatTick(view.min, viewSpan)}–{formatTick(view.max, viewSpan)} nm
          <span className="ml-2 hidden sm:inline">滚轮缩放 · 拖拽平移 · 双击重置</span>
        </span>
        {activeLog && hasNonPositiveVisible && (
          <span className="rounded border border-amber-200 bg-amber-50 px-2 py-0.5 text-[11px] text-amber-800">
            对数轴仅显示正强度点，非正值已跳过
          </span>
        )}
      </div>

      {showLegend && (
        <ul className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-slate-700">
          {series.map((item) => (
            <li key={item.name} className="flex items-center gap-1.5">
              <span
                aria-hidden="true"
                className="w-5 border-t-2"
                style={{ borderColor: item.color, borderTopStyle: item.dash ? 'dashed' : 'solid' }}
              />
              {item.name}
            </li>
          ))}
        </ul>
      )}

      <div className="relative">
        <svg
          ref={svgRef}
          viewBox={`0 0 ${CHART_WIDTH} ${height}`}
          className="w-full touch-none select-none rounded-lg border border-slate-200 bg-white"
          role="img"
          aria-label={ariaLabel}
          onPointerDown={handlePointerDown}
          onPointerMove={handlePointerMove}
          onPointerUp={handlePointerUp}
          onPointerCancel={handlePointerUp}
          onPointerLeave={() => { if (!drag) setHoverIndex(null) }}
          onDoubleClick={() => setViewRange(null)}
        >
          <defs>
            <clipPath id={clipId}>
              <rect x={PAD.l} y={PAD.t} width={plotW} height={plotH} />
            </clipPath>
          </defs>

          {yTicks.map((value) => {
            const yPx = valueToPixel(value)
            if (yPx === null) return null
            return (
              <g key={`grid-y-${value}`}>
                <line x1={PAD.l} y1={yPx} x2={CHART_WIDTH - PAD.r} y2={yPx} stroke="#e2e8f0" strokeWidth="0.7" />
                <line x1={PAD.l - 4} y1={yPx} x2={PAD.l} y2={yPx} stroke="#94a3b8" />
                <text x={PAD.l - 8} y={yPx + 3} fontSize="10" textAnchor="end" fill="#475569">
                  {formatTick(value, yMax - yMin)}
                </text>
              </g>
            )
          })}
          {activeLog && (
            <line x1={PAD.l} y1={valueToPixel(1) ?? 0} x2={CHART_WIDTH - PAD.r} y2={valueToPixel(1) ?? 0} stroke="#cbd5e1" strokeDasharray="3 3" />
          )}

          {xTicks.map((value, index) => {
            const xPx = xToPixel(value)
            return (
              <g key={`xt-${index}-${value}`}>
                <line x1={xPx} y1={PAD.t} x2={xPx} y2={PAD.t + plotH} stroke="#f1f5f9" strokeWidth="0.7" />
                <line x1={xPx} y1={PAD.t + plotH} x2={xPx} y2={PAD.t + plotH + 4} stroke="#94a3b8" />
                <text x={xPx} y={PAD.t + plotH + 17} fontSize="10" textAnchor="middle" fill="#475569">
                  {formatTick(value, viewSpan)}
                </text>
              </g>
            )
          })}

          {!activeLog && allowNegativeY && (
            <line x1={PAD.l} y1={valueToPixel(0) ?? 0} x2={CHART_WIDTH - PAD.r} y2={valueToPixel(0) ?? 0} stroke="#94a3b8" strokeDasharray="4 3" />
          )}

          <g clipPath={`url(#${clipId})`}>
            {peaks.map((peak, index) => {
              if (!Number.isFinite(peak.x) || peak.x < view.min || peak.x > view.max) return null
              const xPx = xToPixel(peak.x)
              const color = peak.color ?? '#c2410c'
              return (
                <g key={`peak-${peak.label ?? index}-${peak.x}`}>
                  <line x1={xPx} y1={PAD.t} x2={xPx} y2={PAD.t + plotH} stroke={color} strokeWidth="0.8" strokeDasharray="3 3" opacity="0.65" />
                  {index < 8 && (
                    <text x={xPx + 2} y={PAD.t + 10 + (index % 3) * 11} fontSize="9" fill={color}>
                      {(peak.label ?? '').slice(0, 18)}
                    </text>
                  )}
                </g>
              )
            })}
            {series.map((item) =>
              toSegments(item.data).map((points, index) => (
                <polyline
                  key={`${item.name}-${index}`}
                  fill="none"
                  stroke={item.color}
                  strokeWidth="1.5"
                  strokeLinejoin="round"
                  strokeDasharray={item.dash}
                  points={points}
                />
              )),
            )}
            {hoverIndex !== null && hoverXV !== null && (
              <line
                x1={xToPixel(hoverXV)}
                y1={PAD.t}
                x2={xToPixel(hoverXV)}
                y2={PAD.t + plotH}
                stroke="#475569"
                strokeWidth="0.9"
                strokeDasharray="2 2"
              />
            )}
            {hoverIndex !== null && series.map((item) => {
              const value = item.data[hoverIndex]
              if (typeof value !== 'number') return null
              const yPx = valueToPixel(value)
              if (yPx === null) return null
              return (
                <circle
                  key={`hover-${item.name}`}
                  cx={xToPixel(hoverXV ?? 0)}
                  cy={yPx}
                  r="2.8"
                  fill={item.color}
                  stroke="white"
                  strokeWidth="1"
                />
              )
            })}
          </g>

          <line x1={PAD.l} y1={PAD.t} x2={PAD.l} y2={PAD.t + plotH} stroke="#94a3b8" />
          <line x1={PAD.l} y1={PAD.t + plotH} x2={CHART_WIDTH - PAD.r} y2={PAD.t + plotH} stroke="#94a3b8" />

          <text x={PAD.l + plotW / 2} y={height - 8} fontSize="11" textAnchor="middle" fill="#334155">
            {xUnitLabel}
          </text>
          {yLabel && (
            <text
              x={16}
              y={PAD.t + plotH / 2}
              fontSize="10.5"
              textAnchor="middle"
              fill="#475569"
              transform={`rotate(-90 16 ${PAD.t + plotH / 2})`}
            >
              {activeLog ? `${yLabel}（对数）` : yLabel}
            </text>
          )}
        </svg>
      </div>

      <div
        className="min-h-7 rounded-md border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-[11px] text-slate-700"
        aria-live="polite"
        data-testid="spectrum-hover-readout"
      >
        {hoverIndex !== null && hoverXV !== null ? (
          <span className="flex flex-wrap items-center gap-x-3 gap-y-1">
            <span className="font-medium">λ = {formatReadout(hoverXV, viewSpan)} nm</span>
            {series.map((item) => {
              const value = item.data[hoverIndex]
              return (
                <span key={item.name} className="font-mono">
                  <span style={{ color: item.color }}>■</span> {item.name}：{typeof value === 'number' && Number.isFinite(value)
                    ? formatReadout(value, yMax - yMin)
                    : '无数据'}
                </span>
              )
            })}
          </span>
        ) : (
          <span className="text-slate-500">将指针移入图内读取波长与各曲线强度；滚轮缩放、拖拽平移、双击重置。</span>
        )}
      </div>
    </div>
  )
}
