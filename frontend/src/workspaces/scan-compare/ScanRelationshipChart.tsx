import { useMemo, useState } from 'react'
import type { CRScanFailure, CRScanPlan, CRScanPoint } from '../../types/crResearch.ts'
import { CR_MODE_LABELS, CR_STATUS_LABELS, applicabilityTone, numberToInput, solverAcceptancePassed } from '../../utils/crResearch.ts'

type MetricKind = { kind: 'fraction'; species: string } | { kind: 'key_line'; name: string } | { kind: 'scalar'; field: 'visible_line_radiance_W_m2_sr' | 'full_line_radiance_W_m2_sr'; label: string }

function metricKey(metric: MetricKind): string {
  if (metric.kind === 'fraction') return `fraction:${metric.species}`
  if (metric.kind === 'key_line') return `key_line:${metric.name}`
  return `scalar:${metric.field}`
}

function metricLabel(metric: MetricKind): string {
  if (metric.kind === 'fraction') return `${metric.species} 粒子分数`
  if (metric.kind === 'key_line') return `关键谱线 ${metric.name} 辐射亮度 (W m⁻² sr⁻¹)`
  return `${metric.label} (W m⁻² sr⁻¹)`
}

function metricValue(point: CRScanPoint, metric: MetricKind): number | null {
  if (metric.kind === 'fraction') {
    const value = point.result.fractions[metric.species]
    return typeof value === 'number' && Number.isFinite(value) ? value : null
  }
  if (metric.kind === 'key_line') {
    const line = (point.result.key_lines ?? []).find((item) => item.name === metric.name)
    return line && line.radiance_W_m2_sr !== null && Number.isFinite(line.radiance_W_m2_sr) ? line.radiance_W_m2_sr : null
  }
  const value = point.result[metric.field]
  return typeof value === 'number' && Number.isFinite(value) ? value : null
}

export function ScanRelationshipChart({
  plan,
  points,
  failures,
  selectedValue,
  onSelect,
}: {
  plan: CRScanPlan
  points: CRScanPoint[]
  failures: CRScanFailure[]
  selectedValue: number | null
  onSelect: (value: number) => void
}) {
  const metrics = useMemo<MetricKind[]>(() => {
    const result: MetricKind[] = []
    const speciesSet = new Set<string>()
    const keyLineSet = new Set<string>()
    for (const point of points) {
      Object.keys(point.result.fractions).forEach((species) => speciesSet.add(species))
      for (const line of point.result.key_lines ?? []) {
        if (line.radiance_W_m2_sr !== null) keyLineSet.add(line.name)
      }
    }
    for (const species of Array.from(speciesSet).sort()) result.push({ kind: 'fraction', species })
    result.push({ kind: 'scalar', field: 'visible_line_radiance_W_m2_sr', label: '可见—近红外总辐射亮度' })
    result.push({ kind: 'scalar', field: 'full_line_radiance_W_m2_sr', label: '全带总辐射亮度' })
    for (const name of Array.from(keyLineSet).sort()) result.push({ kind: 'key_line', name })
    return result
  }, [points])
  const metricKeyString = metrics.map(metricKey).join('|')
  const [metricStore, setMetricStore] = useState<{ key: string; metricKey: string }>({ key: '', metricKey: '' })
  const effectiveMetricKey = metricStore.key === metricKeyString && metrics.some((item) => metricKey(item) === metricStore.metricKey)
    ? metricStore.metricKey
    : (metrics[0] ? metricKey(metrics[0]) : '')
  const metric = metrics.find((item) => metricKey(item) === effectiveMetricKey) ?? metrics[0] ?? null
  const [logY, setLogY] = useState(false)

  if (points.length === 0 || !metric) {
    return (
      <div className="rounded border border-dashed border-slate-300 bg-slate-50 p-3 text-xs text-slate-500" data-testid="cr-scan-relationship-chart">
        尚无已完成扫描点；关系图只绘制真实完成的扫描结果，不进行插值或推断。
      </div>
    )
  }

  const xLog = plan.axis === 'ne_m3' && points.every((point) => point.value > 0)
  const xValue = (value: number) => (xLog ? Math.log10(value) : value)
  const xDomainValues = points.map((point) => xValue(point.value))
  let xMin = Infinity
  let xMax = -Infinity
  for (const value of xDomainValues) {
    if (value < xMin) xMin = value
    if (value > xMax) xMax = value
  }
  if (!Number.isFinite(xMin) || !Number.isFinite(xMax)) { xMin = 0; xMax = 1 }
  if (xMin === xMax) { xMin -= 0.5; xMax += 0.5 }
  const yCandidates = points.map((point) => metricValue(point, metric)).filter((value): value is number => value !== null)
  const positiveOnly = yCandidates.filter((value) => value > 0)
  const activeLogY = logY && positiveOnly.length > 0 && positiveOnly.length === yCandidates.length
  let yMin = 0
  let yMax = 1
  if (activeLogY) {
    const logged = yCandidates.map((value) => Math.log10(value))
    yMin = Infinity
    yMax = -Infinity
    for (const value of logged) {
      if (value < yMin) yMin = value
      if (value > yMax) yMax = value
    }
    if (yMin === yMax) { yMin -= 0.5; yMax += 0.5 }
  } else {
    yMin = 0
    yMax = yMin + 1e-30
    for (const value of yCandidates) {
      if (value < yMin) yMin = value
      if (value > yMax) yMax = value
    }
    if (yMin === yMax) yMax = yMin + 1
  }
  const width = 920
  const height = 290
  const pad = { l: 76, r: 24, t: 22, b: 48 }
  const plotW = width - pad.l - pad.r
  const plotH = height - pad.t - pad.b
  const xSpan = Math.max(xMax - xMin, 1e-30)
  const displayXMin = xMin - xSpan * 0.05
  const displayXMax = xMax + xSpan * 0.05
  const ySpan = Math.max(yMax - yMin, 1e-30)
  const displayYMin = yMin - ySpan * 0.05
  const displayYMax = yMax + ySpan * 0.08
  const px = (value: number) => pad.l + ((xValue(value) - displayXMin) / Math.max(displayXMax - displayXMin, 1e-30)) * plotW
  const py = (value: number) => {
    const transformed = activeLogY ? Math.log10(value) : value
    return pad.t + ((displayYMax - transformed) / Math.max(displayYMax - displayYMin, 1e-30)) * plotH
  }
  const xTicks = Array.from({ length: 5 }, (_, index) => xMin + ((xMax - xMin) * index) / 4)
  const yTicks = Array.from({ length: 5 }, (_, index) => yMin + ((yMax - yMin) * index) / 4)
  const failureRequests = new Map(failures.map((failure) => [failure.value, failure]))
  const xLabel = plan.axis === 'te_eV'
    ? '电子温度 Te / eV'
    : (xLog ? 'log₁₀(电子密度 ne / m⁻³)' : '电子密度 ne / m⁻³')

  const statusForPoint = (point: CRScanPoint): { color: string; label: string } => {
    if (!solverAcceptancePassed(point.result)) return { color: '#b91c1c', label: '数值验收未通过' }
    const tone = applicabilityTone(point.result.applicability_status)
    if (tone === 'ok') return { color: '#15803d', label: CR_STATUS_LABELS[point.result.applicability_status] ?? point.result.applicability_status }
    return { color: '#c2410c', label: CR_STATUS_LABELS[point.result.applicability_status] ?? point.result.applicability_status }
  }

  return (
    <div className="space-y-2" data-testid="cr-scan-relationship-chart">
      <div className="flex flex-wrap items-end justify-between gap-2">
        <label className="text-xs font-medium text-slate-700">
          关系图纵轴指标
          <select
            value={effectiveMetricKey}
            onChange={(event) => setMetricStore({ key: metricKeyString, metricKey: event.target.value })}
            className="workbench-input ml-2 py-1 text-xs"
          >
            {metrics.map((item) => <option key={metricKey(item)} value={metricKey(item)}>{metricLabel(item)}</option>)}
          </select>
        </label>
        <div className="flex flex-wrap items-center gap-2 text-[11px]">
          <button
            type="button"
            className="workbench-secondary px-2 py-0.5 text-[11px]"
            onClick={() => setLogY((value) => !value)}
            disabled={positiveOnly.length !== yCandidates.length || positiveOnly.length === 0}
          >
            {activeLogY ? '纵轴：对数' : '纵轴：线性'}
          </button>
          <span className="text-slate-600">
            计划 {plan.values.length} 点 · 完成 {points.length} · 失败 {failures.length}
            {failures.length > 0 ? `（失败值：${failures.map((item) => numberToInput(item.value)).join('、')}）` : ''}
          </span>
        </div>
      </div>
      <p className="text-[11px] leading-5 text-slate-500">
        仅绘制真实完成的计算点（点击圆点可同步表格与光谱视图），不插值、不预测；点颜色表示适用域与数值验收状态。横轴 {CR_MODE_LABELS[plan.base_request.mode]}，{plan.axis === 'te_eV' ? '固定/准中性密度由各点结果给出' : '电子密度为扫描轴'}。
      </p>
      <svg viewBox={`0 0 ${width} ${height}`} className="w-full rounded-lg border border-slate-200 bg-white" role="img" aria-label="扫描指标关系图">
        {yTicks.map((value) => {
          const rawValue = activeLogY ? 10 ** value : value
          const y = pad.t + ((displayYMax - value) / Math.max(displayYMax - displayYMin, 1e-30)) * plotH
          return (
            <g key={`y-${value}`}>
              <line x1={pad.l} y1={y} x2={width - pad.r} y2={y} stroke="#e2e8f0" strokeWidth="0.7" />
              <text x={pad.l - 8} y={y + 3} fontSize="10" textAnchor="end" fill="#475569">
                {Math.abs(rawValue) >= 1e4 || (rawValue !== 0 && Math.abs(rawValue) < 1e-3) ? rawValue.toExponential(1) : rawValue.toFixed(3)}
              </text>
            </g>
          )
        })}
        {xTicks.map((value) => {
          const rawValue = xLog ? 10 ** value : value
          const x = pad.l + ((value - displayXMin) / Math.max(displayXMax - displayXMin, 1e-30)) * plotW
          return (
            <g key={`x-${value}`}>
              <line x1={x} y1={pad.t} x2={x} y2={pad.t + plotH} stroke="#f1f5f9" strokeWidth="0.7" />
              <text x={x} y={pad.t + plotH + 17} fontSize="10" textAnchor="middle" fill="#475569">
                {xLog ? rawValue.toExponential(1) : rawValue.toFixed(3)}
              </text>
            </g>
          )
        })}
        <line x1={pad.l} y1={pad.t} x2={pad.l} y2={pad.t + plotH} stroke="#94a3b8" />
        <line x1={pad.l} y1={pad.t + plotH} x2={width - pad.r} y2={pad.t + plotH} stroke="#94a3b8" />
        {points.map((point) => {
          const value = metricValue(point, metric)
          if (value === null) return null
          const status = statusForPoint(point)
          const cx = px(point.value)
          const cy = py(value)
          const selected = selectedValue === point.value
          return (
            <g key={point.value} onClick={() => onSelect(point.value)} className="cursor-pointer">
              <title>
                {`${plan.axis === 'te_eV' ? 'Te' : 'ne'}=${numberToInput(point.value)} · Te=${numberToInput(point.te_eV)} eV · ne=${point.ne_m3.toExponential(4)} m⁻³ · ${metricLabel(metric)}=${activeLogY ? value.toExponential(3) : value.toPrecision(4)} · 数值验收：${solverAcceptancePassed(point.result) ? '通过' : '未通过'} · 适用域：${status.label}`}
              </title>
              {selected && <circle cx={cx} cy={cy} r="8" fill="none" stroke="#184b54" strokeWidth="1.5" />}
              <circle cx={cx} cy={cy} r="4.8" fill={status.color} stroke="white" strokeWidth="1" />
              <text x={cx + 7} y={cy - 5} fontSize="9" fill="#475569">{numberToInput(point.value)}</text>
            </g>
          )
        })}
        {failures.map((failure) => {
          const x = px(failure.value)
          return (
            <g key={`failure-${failure.value}`} onClick={() => onSelect(failure.value)} className="cursor-pointer">
              <title>{`${plan.axis === 'te_eV' ? 'Te' : 'ne'}=${numberToInput(failure.value)} 失败：${failure.error}`}</title>
              <line x1={x - 5} y1={pad.t + plotH + 10} x2={x + 5} y2={pad.t + plotH - 2} stroke="#b91c1c" strokeWidth="1.5" />
              <line x1={x - 5} y1={pad.t + plotH - 2} x2={x + 5} y2={pad.t + plotH + 10} stroke="#b91c1c" strokeWidth="1.5" />
              <text x={x} y={pad.t + plotH - 8} fontSize="9" textAnchor="middle" fill="#b91c1c">失败</text>
            </g>
          )
        })}
        {Array.from(failureRequests.values()).map((failure) => (
          <title key={`failure-title-${failure.value}`}>{`${numberToInput(failure.value)}：${failure.error}`}</title>
        ))}
        <text x={pad.l + plotW / 2} y={height - 8} fontSize="11" textAnchor="middle" fill="#334155">{xLabel}</text>
        <text x={16} y={pad.t + plotH / 2} fontSize="10.5" textAnchor="middle" fill="#475569" transform={`rotate(-90 16 ${pad.t + plotH / 2})`}>
          {metricLabel(metric)}{activeLogY ? '（对数）' : ''}
        </text>
      </svg>
      <div className="flex flex-wrap gap-3 text-[11px] text-slate-600">
        <span><span className="mr-1 inline-block h-2.5 w-2.5 rounded-full bg-emerald-700" />有限适用域 + 数值通过</span>
        <span><span className="mr-1 inline-block h-2.5 w-2.5 rounded-full bg-orange-700" />受限/探索性/无域证据</span>
        <span><span className="mr-1 inline-block h-2.5 w-2.5 rounded-full bg-red-700" />数值验收未通过</span>
        <span className="text-red-700">× 失败点</span>
      </div>
    </div>
  )
}
