export interface SpectrumDataSeries {
  name: string
  data: ReadonlyArray<number | null>
  color: string
  dash?: string
}

export interface SpectrumDomain {
  min: number
  max: number
  finiteCount: number
}

export interface SpectrumYExtent {
  min: number
  max: number
  hasPositive: boolean
  hasNonPositive: boolean
  finiteCount: number
}

export interface SpectrumPathSegment {
  points: Array<[number, number]>
  indices: number[]
}

export interface SpectrumPathResult {
  segments: SpectrumPathSegment[]
  sourcePointCount: number
  renderedPointCount: number
  peakIndex: number | null
  weakIndex: number | null
}

export function finiteXDomain(x: ReadonlyArray<number>): SpectrumDomain {
  let min = Infinity
  let max = -Infinity
  let count = 0
  for (let index = 0; index < x.length; index += 1) {
    const value = x[index]
    if (!Number.isFinite(value)) continue
    count += 1
    if (value < min) min = value
    if (value > max) max = value
  }
  if (count === 0) return { min: 0, max: 1, finiteCount: 0 }
  if (!(max > min)) return { min: min - 0.5, max: max + 0.5, finiteCount: count }
  return { min, max, finiteCount: count }
}

export function isMonotonicAscending(values: ReadonlyArray<number>): boolean {
  let previous = -Infinity
  let count = 0
  for (let index = 0; index < values.length; index += 1) {
    const value = values[index]
    if (!Number.isFinite(value)) continue
    if (count > 0 && value < previous) return false
    previous = value
    count += 1
  }
  return true
}

export function lowerBound(values: ReadonlyArray<number>, target: number): number {
  let low = 0
  let high = values.length
  while (low < high) {
    const mid = (low + high) >>> 1
    if (values[mid] < target) low = mid + 1
    else high = mid
  }
  return low
}

export function upperBound(values: ReadonlyArray<number>, target: number): number {
  let low = 0
  let high = values.length
  while (low < high) {
    const mid = (low + high) >>> 1
    if (values[mid] <= target) low = mid + 1
    else high = mid
  }
  return low
}

/** Return the inclusive index range intersecting [min,max], or empty if none. */
export function visibleIndexRange(
  x: ReadonlyArray<number>,
  min: number,
  max: number,
  monotonic: boolean,
  includeNeighbors = true,
): { start: number; end: number } {
  if (x.length === 0) return { start: 0, end: -1 }
  if (monotonic) {
    let start = lowerBound(x, min)
    let end = upperBound(x, max) - 1
    if (includeNeighbors) {
      if (start > 0) start -= 1
      if (end < x.length - 1) end += 1
    }
    return end < start ? { start: 0, end: -1 } : { start: Math.max(0, start), end: Math.min(x.length - 1, end) }
  }
  let start = -1
  let end = -1
  for (let index = 0; index < x.length; index += 1) {
    const xv = x[index]
    if (!Number.isFinite(xv) || xv < min || xv > max) continue
    if (start < 0) start = index
    end = index
  }
  if (start < 0) return { start: 0, end: -1 }
  if (includeNeighbors) {
    start = Math.max(0, start - 1)
    end = Math.min(x.length - 1, end + 1)
  }
  return { start, end }
}

/** O(log n) nearest-index lookup for monotonic axes, with linear fallback for non-monotonic axes. */
export function nearestXIndex(
  x: ReadonlyArray<number>,
  target: number,
  monotonic: boolean,
): number | null {
  if (x.length === 0 || !Number.isFinite(target)) return null
  if (!monotonic) {
    let best = -1
    let bestDistance = Infinity
    for (let index = 0; index < x.length; index += 1) {
      const xv = x[index]
      if (!Number.isFinite(xv)) continue
      const distance = Math.abs(xv - target)
      if (distance < bestDistance) {
        bestDistance = distance
        best = index
      }
    }
    return best >= 0 ? best : null
  }
  let low = 0
  let high = x.length - 1
  while (low < high) {
    const mid = (low + high) >>> 1
    if (x[mid] < target) low = mid + 1
    else high = mid
  }
  const right = low
  const left = Math.max(0, right - 1)
  if (!Number.isFinite(x[left]) && !Number.isFinite(x[right])) {
    // Walk outward only around non-finite bridging entries.
    let l = left - 1
    let r = right + 1
    while (l >= 0 || r < x.length) {
      if (l >= 0 && Number.isFinite(x[l])) return l
      if (r < x.length && Number.isFinite(x[r])) return r
      l -= 1
      r += 1
    }
    return null
  }
  if (!Number.isFinite(x[left])) return right
  if (!Number.isFinite(x[right])) return left
  return Math.abs(x[left] - target) <= Math.abs(x[right] - target) ? left : right
}

/** Loop/reduction y-extent for all visible indices; never spreads large arrays. */
export function computeYExtent(
  x: ReadonlyArray<number>,
  series: ReadonlyArray<SpectrumDataSeries>,
  viewMin: number,
  viewMax: number,
  logY: boolean,
  allowNegativeY: boolean,
  hiddenNames: ReadonlySet<string>,
  monotonic: boolean,
): SpectrumYExtent {
  const range = visibleIndexRange(x, viewMin, viewMax, monotonic, false)
  let min = Infinity
  let max = -Infinity
  let hasPositive = false
  let hasNonPositive = false
  let finiteCount = 0
  for (const item of series) {
    if (hiddenNames.has(item.name)) continue
    for (let index = range.start; index <= range.end; index += 1) {
      const value = item.data[index]
      if (typeof value !== 'number' || !Number.isFinite(value)) continue
      finiteCount += 1
      if (value > 0) hasPositive = true
      if (value <= 0) hasNonPositive = true
      if (logY) {
        if (value <= 0) continue
        const logged = Math.log10(value)
        if (logged < min) min = logged
        if (logged > max) max = logged
      } else {
        if (value < min) min = value
        if (value > max) max = value
      }
    }
  }
  if (!Number.isFinite(min) || !Number.isFinite(max)) {
    return { min: logY ? -1 : 0, max: logY ? 1 : 1, hasPositive, hasNonPositive, finiteCount }
  }
  if (logY) {
    if (min === max) return { min: min - 0.5, max: max + 0.5, hasPositive, hasNonPositive, finiteCount }
    return { min, max, hasPositive, hasNonPositive, finiteCount }
  }
  if (allowNegativeY) {
    const maxAbs = Math.max(Math.abs(min), Math.abs(max), 1e-12)
    return { min: -maxAbs, max: maxAbs, hasPositive, hasNonPositive, finiteCount }
  }
  const lower = 0
  const upper = Math.max(max, lower + 1e-30)
  return { min: lower, max: upper, hasPositive, hasNonPositive, finiteCount }
}

/**
 * Build display paths with per-pixel-column min/max envelope sampling.
 * Preserves both peak maxima and weak/valley minima while avoiding equal-stride decimation.
 */
export function buildSpectrumPaths(params: {
  x: ReadonlyArray<number>
  values: ReadonlyArray<number | null>
  viewMin: number
  viewMax: number
  plotWidth: number
  xToPixel: (x: number) => number
  valueToPixel: (value: number) => number | null
  monotonic: boolean
}): SpectrumPathResult {
  const { x, values, viewMin, viewMax, plotWidth, xToPixel, valueToPixel, monotonic } = params
  const range = visibleIndexRange(x, viewMin, viewMax, monotonic, true)
  if (range.end < range.start) {
    return { segments: [], sourcePointCount: 0, renderedPointCount: 0, peakIndex: null, weakIndex: null }
  }
  const columns = Math.max(64, Math.ceil(plotWidth))
  let peakIndex: number | null = null
  let weakIndex: number | null = null
  let peakValue = -Infinity
  let weakValue = Infinity
  const sourcePointCount = Math.max(0, range.end - range.start + 1)
  const segments: SpectrumPathSegment[] = []
  let currentPoints: Array<[number, number]> = []
  let currentIndices: number[] = []
  let currentBucketKey: number | null = null
  let currentBucket: { minIdx: number; maxIdx: number; firstIdx: number; lastIdx: number; maxVal: number; minVal: number } | null = null
  let previousIndex = -2

  const flushBucket = () => {
    if (!currentBucket) return
    const order = [currentBucket.firstIdx, currentBucket.minIdx, currentBucket.maxIdx, currentBucket.lastIdx]
    const unique = Array.from(new Set(order)).sort((a, b) => a - b)
    for (const index of unique) {
      const value = values[index]
      if (typeof value !== 'number' || !Number.isFinite(value)) continue
      const yPx = valueToPixel(value)
      if (yPx === null) continue
      const xv = x[index]
      if (!Number.isFinite(xv)) continue
      const point: [number, number] = [xToPixel(xv), yPx]
      const previous = currentPoints.at(-1)
      if (!previous || previous[0] !== point[0] || previous[1] !== point[1]) {
        currentPoints.push(point)
        currentIndices.push(index)
      }
    }
    currentBucket = null
  }

  const flushSegment = () => {
    flushBucket()
    if (currentPoints.length > 0) {
      segments.push({ points: currentPoints, indices: currentIndices })
    }
    currentPoints = []
    currentIndices = []
    currentBucketKey = null
    previousIndex = -2
  }

  for (let index = range.start; index <= range.end; index += 1) {
    const xv = x[index]
    const value = values[index]
    if (!Number.isFinite(xv) || typeof value !== 'number' || !Number.isFinite(value)) {
      flushSegment()
      continue
    }
    const yPx = valueToPixel(value)
    if (yPx === null) {
      // Non-positive points are breaks on a log axis.
      flushSegment()
      continue
    }
    if (currentPoints.length > 0 && index - previousIndex > 1) {
      // A break (non-finite or log-skipped point) occurred; start a new polyline segment.
      flushSegment()
    }
    const column = Math.max(0, Math.min(columns - 1, Math.floor((xToPixel(xv) - (xToPixel(viewMin) - 0)) / Math.max(1, plotWidth) * columns)))
    if (currentBucketKey === null) currentBucketKey = column
    if (column !== currentBucketKey) {
      flushBucket()
      currentBucketKey = column
    }
    if (!currentBucket) {
      currentBucket = { minIdx: index, maxIdx: index, firstIdx: index, lastIdx: index, maxVal: value, minVal: value }
    } else {
      currentBucket.lastIdx = index
      if (value > currentBucket.maxVal) {
        currentBucket.maxVal = value
        currentBucket.maxIdx = index
      }
      if (value < currentBucket.minVal) {
        currentBucket.minVal = value
        currentBucket.minIdx = index
      }
    }
    if (value > peakValue) {
      peakValue = value
      peakIndex = index
    }
    if (value < weakValue) {
      weakValue = value
      weakIndex = index
    }
    previousIndex = index
  }
  flushSegment()
  const renderedPointCount = segments.reduce((total, segment) => total + segment.points.length, 0)
  return { segments, sourcePointCount, renderedPointCount, peakIndex, weakIndex }
}

export function buildLinearTicks(min: number, max: number, count = 5): number[] {
  if (!(max > min)) return [min]
  return Array.from({ length: count }, (_, index) => min + ((max - min) * index) / (count - 1))
}

export function buildLogTicks(logMin: number, logMax: number): number[] {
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
