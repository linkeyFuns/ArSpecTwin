import { useCallback, useEffect, useId, useMemo, useRef, useState, type PointerEvent as ReactPointerEvent } from 'react'
import {
  buildLinearTicks,
  buildLogTicks,
  buildSpectrumPaths,
  computeYExtent,
  finiteXDomain,
  isMonotonicAscending,
  nearestXIndex,
} from '../../utils/spectrumData.ts'

export interface SpectrumSeries {
  name: string
  data: ReadonlyArray<number | null>
  color: string
  dash?: string
}

export interface SpectrumPeakMarker {
  x: number
  label?: string
  color?: string
}

interface SpectrumChartProps {
  x: ReadonlyArray<number>
  series: SpectrumSeries[]
  xLabel?: string
  yLabel?: string
  physicalXAxis?: boolean
  allowNegativeY?: boolean
  showLegend?: boolean
  allowSeriesToggle?: boolean
  height?: number
  peaks?: SpectrumPeakMarker[]
  emptyMessage?: string
  ariaLabel?: string
  sticks?: boolean
}

const PAD = { l: 66, r: 20, t: 20, b: 48 }
const CHART_WIDTH = 920
const EMPTY_HIDDEN: ReadonlySet<string> = new Set()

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

export function SpectrumChart({
  x,
  series,
  xLabel = '波长 / nm',
  yLabel,
  physicalXAxis = false,
  allowNegativeY = false,
  showLegend = true,
  allowSeriesToggle = true,
  height = 340,
  peaks = [],
  emptyMessage = '无可绘制光谱数据点。',
  sticks = false,
  ariaLabel = '光谱曲线图',
}: SpectrumChartProps) {
  const svgRef = useRef<SVGSVGElement | null>(null)
  const clipId = `spectrum-plot-clip-${useId().replace(/[^a-zA-Z0-9_-]/g, '')}`
  const [logY, setLogY] = useState(false)
  const [viewStore, setViewStore] = useState<{ key: string; range: { min: number; max: number } | null } | null>(null)
  const [hoverStore, setHoverStore] = useState<{ key: string; index: number | null } | null>(null)
  const [hiddenStore, setHiddenStore] = useState<{ key: string; names: ReadonlySet<string> } | null>(null)
  const [drag, setDrag] = useState<{ pointerId: number; startX: number; startMin: number; startMax: number } | null>(null)

  const resetKey = `${x.length}:${x[0] ?? ''}:${x[x.length - 1] ?? ''}`
  const seriesKey = series.map((item) => item.name).join('\u0001')
  const hiddenKey = `${resetKey}:${seriesKey}`
  const viewRange = viewStore?.key === resetKey ? viewStore.range : null
  const setViewRange = (range: { min: number; max: number } | null) => setViewStore({ key: resetKey, range })
  const hoverIndex = hoverStore?.key === resetKey ? hoverStore.index : null
  const setHoverIndex = (index: number | null) => setHoverStore({ key: resetKey, index })
  const hiddenNames = hiddenStore?.key === hiddenKey ? hiddenStore.names : EMPTY_HIDDEN
  const toggleSeries = (name: string) => {
    const next = new Set(hiddenNames)
    if (next.has(name)) next.delete(name)
    else next.add(name)
    setHiddenStore({ key: hiddenKey, names: next })
  }

  const monotonic = useMemo(() => isMonotonicAscending(x), [x])
  const fullDomain = useMemo(() => finiteXDomain(x), [x])
  const view = viewRange ?? { min: fullDomain.min, max: fullDomain.max }
  const viewSpan = Math.max(view.max - view.min, 1e-12)
  const plotW = CHART_WIDTH - PAD.l - PAD.r
  const plotH = height - PAD.t - PAD.b

  const rawExtent = useMemo(
    () => computeYExtent(x, series, view.min, view.max, logY, allowNegativeY, hiddenNames, monotonic),
    [x, series, view.min, view.max, logY, allowNegativeY, hiddenNames, monotonic],
  )
  const activeLog = logY && rawExtent.hasPositive
  const linearFallbackExtent = useMemo(
    () => (logY && !rawExtent.hasPositive
      ? computeYExtent(x, series, view.min, view.max, false, allowNegativeY, hiddenNames, monotonic)
      : rawExtent),
    [logY, rawExtent, allowNegativeY, hiddenNames, monotonic, series, view.max, view.min, x],
  )
  const yExtent = activeLog ? rawExtent : linearFallbackExtent
  const yMin = yExtent.min
  const yMax = yExtent.max
  const ySpan = Math.max(yMax - yMin, 1e-30)
  const hiddenSet = hiddenNames

  const xToPixel = useCallback(
    (xv: number) => PAD.l + ((xv - view.min) / viewSpan) * plotW,
    [view.min, viewSpan, plotW],
  )
  const pixelToX = useCallback(
    (px: number) => view.min + ((px - PAD.l) / plotW) * viewSpan,
    [view.min, viewSpan, plotW],
  )
  const valueToPixel = useCallback((value: number): number | null => {
    if (!Number.isFinite(value)) return null
    if (activeLog) {
      if (value <= 0) return null
      return PAD.t + ((yMax - Math.log10(value)) / Math.max(yMax - yMin, 1e-30)) * plotH
    }
    return PAD.t + ((yMax - value) / ySpan) * plotH
  }, [activeLog, yMax, yMin, ySpan, plotH])

  const renderedSeries = useMemo(() => series.map((item) => {
    if (hiddenSet.has(item.name)) {
      return { item, hidden: true, segments: [] as string[], pointCount: 0 }
    }
    if (sticks) {
      const commands: string[] = []
      x.forEach((wavelength, index) => {
        const value = item.data[index]
        if (wavelength < view.min || wavelength > view.max || value == null || value <= 0) return
        const y = valueToPixel(value)
        if (y === null) return
        const px = xToPixel(wavelength).toFixed(2)
        commands.push(`M${px} ${(PAD.t + plotH).toFixed(2)}V${y.toFixed(2)}`)
      })
      return { item, hidden: false, segments: commands, pointCount: commands.length }
    }
    const paths = buildSpectrumPaths({
      x,
      values: item.data,
      viewMin: view.min,
      viewMax: view.max,
      plotWidth: plotW,
      xToPixel,
      valueToPixel,
      monotonic,
    })
    return {
      item,
      hidden: false,
      segments: paths.segments.map((segment) => segment.points.map(([xPx, yPx]) => `${xPx.toFixed(2)},${yPx.toFixed(2)}`).join(' ')),
      pointCount: paths.renderedPointCount,
    }
  }), [series, hiddenSet, x, view.min, view.max, plotW, xToPixel, valueToPixel, monotonic, sticks, plotH])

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
    if (nextMax - nextMin < fullDomain.max - fullDomain.min) setViewRange({ min: nextMin, max: nextMax })
    else setViewRange(null)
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

  const updateHover = (event: ReactPointerEvent<SVGSVGElement>) => {
    const rect = event.currentTarget.getBoundingClientRect()
    const svgX = ((event.clientX - rect.left) / rect.width) * CHART_WIDTH
    if (svgX < PAD.l || svgX > CHART_WIDTH - PAD.r) {
      setHoverIndex(null)
      return
    }
    const target = pixelToX(svgX)
    if (target < fullDomain.min - 1e-12 || target > fullDomain.max + 1e-12) {
      setHoverIndex(null)
      return
    }
    setHoverIndex(nearestXIndex(x, target, monotonic))
  }

  const handlePointerDown = (event: ReactPointerEvent<SVGSVGElement>) => {
    if (event.button !== 0) return
    event.currentTarget.setPointerCapture(event.pointerId)
    setDrag({ pointerId: event.pointerId, startX: event.clientX, startMin: view.min, startMax: view.max })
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
      if (drag.startMax - drag.startMin < fullDomain.max - fullDomain.min) setViewRange({ min: nextMin, max: nextMax })
      return
    }
    updateHover(event)
  }

  const handlePointerUp = (event: ReactPointerEvent<SVGSVGElement>) => {
    if (drag && drag.pointerId === event.pointerId) {
      setDrag(null)
      if (event.currentTarget.hasPointerCapture(event.pointerId)) event.currentTarget.releasePointerCapture(event.pointerId)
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
  const hoverXV = typeof hoverX === 'number' && Number.isFinite(hoverX) ? hoverX : null
  const zoomed = view.min > fullDomain.min + 1e-12 || view.max < fullDomain.max - 1e-12
  const totalRendered = renderedSeries.reduce((sum, entry) => sum + entry.pointCount, 0)

  return (
    <div
      className="spectrum-chart space-y-2"
      data-testid="spectrum-chart"
      data-physical-x={physicalXAxis ? 'true' : 'false'}
      data-rendered-points={totalRendered}
    >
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
          disabled={!rawExtent.hasPositive && !logY}
          aria-label={activeLog ? '切换为线性纵轴' : '切换为对数纵轴'}
          aria-pressed={activeLog}
        >
          {activeLog ? '纵轴：对数' : '纵轴：线性'}
        </button>
        <span className="text-[11px] text-slate-500">
          横轴范围 {formatTick(view.min, viewSpan)}–{formatTick(view.max, viewSpan)} nm
          <span className="ml-2 hidden sm:inline">滚轮缩放 · 拖拽平移 · 双击重置</span>
        </span>
        {activeLog && rawExtent.hasNonPositive && (
          <span className="rounded border border-amber-200 bg-amber-50 px-2 py-0.5 text-[11px] text-amber-800">
            对数轴仅显示正强度点，非正值已跳过
          </span>
        )}
        {!activeLog && logY && (
          <span className="rounded border border-amber-200 bg-amber-50 px-2 py-0.5 text-[11px] text-amber-800">
            当前可见范围无正强度点，临时按线性纵轴显示
          </span>
        )}
      </div>

      {showLegend && (
        <ul className="flex flex-wrap gap-x-3 gap-y-1 text-xs text-slate-700" aria-label="光谱图例">
          {series.map((item) => {
            const hidden = hiddenNames.has(item.name)
            return (
              <li key={item.name}>
                {allowSeriesToggle ? (
                  <button
                    type="button"
                    aria-pressed={!hidden}
                    aria-label={`${hidden ? '显示' : '隐藏'}曲线 ${item.name}`}
                    onClick={() => toggleSeries(item.name)}
                    className={`flex items-center gap-1.5 rounded border px-1.5 py-0.5 text-left ${hidden ? 'border-slate-200 bg-slate-50 text-slate-400 line-through' : 'border-slate-200 bg-white text-slate-700 hover:border-slate-400'}`}
                    title={hidden ? '点击显示该曲线' : '点击隐藏该曲线'}
                  >
                    <span
                      aria-hidden="true"
                      className="w-5 border-t-2"
                      style={{ borderColor: hidden ? '#cbd5e1' : item.color, borderTopStyle: item.dash ? 'dashed' : 'solid' }}
                    />
                    {item.name}
                  </button>
                ) : (
                  <span className="flex items-center gap-1.5">
                    <span
                      aria-hidden="true"
                      className="w-5 border-t-2"
                      style={{ borderColor: item.color, borderTopStyle: item.dash ? 'dashed' : 'solid' }}
                    />
                    {item.name}
                  </span>
                )}
              </li>
            )
          })}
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
                  {formatTick(value, activeLog ? yMax - yMin : yMax - yMin)}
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
            <line x1={PAD.l} y1={valueToPixel(0) ?? 0} x2={CHART_WIDTH - PAD.r} y2={valueToPixel(yMin < 0 ? 0 : yMin) ?? 0} stroke="#94a3b8" strokeDasharray="4 3" />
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
            {renderedSeries.map(({ item, segments, hidden }) => {
              if (hidden) return null
              if (sticks) {
                return <path key={item.name} fill="none" stroke={item.color} strokeWidth="1" d={segments.join('')} />
              }
              return segments.map((points, index) => (
                <polyline
                  key={`${item.name}-${index}`}
                  fill="none"
                  stroke={item.color}
                  strokeWidth="1.5"
                  strokeLinejoin="round"
                  strokeDasharray={item.dash}
                  points={points}
                />
              ))
            })}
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
            {hoverIndex !== null && hoverXV !== null && series.map((item) => {
              if (hiddenNames.has(item.name)) return null
              const value = item.data[hoverIndex]
              if (typeof value !== 'number') return null
              const yPx = valueToPixel(value)
              if (yPx === null) return null
              return (
                <circle
                  key={`hover-${item.name}`}
                  cx={xToPixel(hoverXV)}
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
            {xLabel}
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
              if (hiddenNames.has(item.name)) return null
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
