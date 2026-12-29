import assert from 'node:assert/strict'
import { describe, it } from 'node:test'
import {
  buildLinearTicks,
  buildSpectrumPaths,
  computeYExtent,
  finiteXDomain,
  isMonotonicAscending,
  nearestXIndex,
  visibleIndexRange,
} from '../src/utils/spectrumData.ts'

function linspace(start: number, stop: number, count: number): number[] {
  const values = new Array<number>(count)
  const step = (stop - start) / (count - 1)
  for (let index = 0; index < count; index += 1) values[index] = start + step * index
  return values
}

const SIZES = [48_001, 144_003, 240_001, 300_001]

describe('R3.1.1 large spectrum plotting data utilities', () => {
  for (const size of SIZES) {
    it(`handles ${size.toLocaleString()} points without spread/stack limits and preserves peak and weak line`, () => {
      const x = linspace(300, 900, size)
      const data = new Array<number | null>(size).fill(0)
      const strongIndex = Math.floor(size * 0.62)
      const weakIndex = Math.floor(size * 0.18)
      const nanIndex = Math.floor(size * 0.30)
      data[strongIndex] = 1e3
      data[weakIndex] = 1e-6
      data[nanIndex] = null
      const series = [
        { name: 'model-a', data, color: '#184b54' },
        { name: 'model-b', data: data.map((value) => (typeof value === 'number' ? value * 0.5 : value)), color: '#c2410c' },
        { name: 'model-c', data: data.map((value) => (typeof value === 'number' ? value * 0.25 : value)), color: '#2563eb' },
      ]
      assert.equal(isMonotonicAscending(x), true)
      const domain = finiteXDomain(x)
      assert.equal(domain.finiteCount, size)
      assert.ok(Math.abs(domain.min - 300) < 1e-9 && Math.abs(domain.max - 900) < 1e-9)

      const extentLinear = computeYExtent(x, series, 300, 900, false, false, new Set(), true)
      assert.equal(extentLinear.min, 0)
      assert.ok(extentLinear.max <= 1e3 && extentLinear.max >= 999.999)
      const extentLog = computeYExtent(x, series, 300, 900, true, false, new Set(), true)
      assert.equal(extentLog.hasPositive, true)
      assert.equal(extentLog.hasNonPositive, true)
      assert.ok(extentLog.max >= 2.999 && extentLog.max <= 3.000001)

      const plotWidth = 834
      const xToPixel = (value: number) => 66 + ((value - 300) / 600) * plotWidth
      const linearScale = (value: number) => 20 + ((extentLinear.max - value) / Math.max(extentLinear.max - extentLinear.min, 1e-30)) * 272
      const linear = buildSpectrumPaths({
        x, values: data, viewMin: 300, viewMax: 900, plotWidth, xToPixel, valueToPixel: linearScale, monotonic: true,
      })
      assert.ok(linear.renderedPointCount > 0)
      assert.ok(linear.renderedPointCount < 10_000, 'render path should be pixel-bounded, not full raw array')
      assert.equal(linear.sourcePointCount, size)
      const renderedIndices = new Set(linear.segments.flatMap((segment) => segment.indices))
      assert.equal(renderedIndices.has(strongIndex), true, 'strong peak must be preserved by min/max bucket sampling')
      assert.equal(renderedIndices.has(weakIndex), true, 'weak/isolated line must be preserved by min/max bucket sampling')
      assert.ok(linear.segments.length >= 2, 'non-finite value creates an explicit break segment')

      const logScale = (value: number) => (value > 0
        ? 20 + ((extentLog.max - Math.log10(value)) / Math.max(extentLog.max - extentLog.min, 1e-30)) * 272
        : null)
      const logged = buildSpectrumPaths({
        x, values: data, viewMin: 300, viewMax: 900, plotWidth, xToPixel, valueToPixel: logScale, monotonic: true,
      })
      assert.ok(logged.renderedPointCount > 0)
      assert.ok(logged.renderedPointCount < 10_000)
      assert.ok(logged.segments.length >= 1)

      // Zoomed view clips to a narrow slice via binary search, not scanning the full array.
      const near = visibleIndexRange(x, 470, 475, true, false)
      assert.ok(near.end - near.start < Math.ceil(size * 5 / 600) + 4)
      assert.ok(near.start >= 0 && near.start < size)
      const zoomed = buildSpectrumPaths({
        x, values: data, viewMin: 470, viewMax: 475, plotWidth, xToPixel: (value) => 66 + ((value - 470) / 5) * plotWidth,
        valueToPixel: linearScale, monotonic: true,
      })
      assert.ok(zoomed.renderedPointCount <= (near.end - near.start + 1) * 2 + 8)

      // Nearest lookup uses binary search and agrees with brute force samples.
      for (const target of [300, 333.3, 480.74, 600.001, 800.5, 899.999]) {
        const fast = nearestXIndex(x, target, true)
        const index = Math.round((target - 300) / 600 * (size - 1))
        assert.ok(fast !== null && Math.abs(fast - index) <= 1)
      }
      assert.equal(buildLinearTicks(0, 1, 5).length, 5)
    })
  }

  it('handles zero, negative, NaN and Infinity explicitly in linear/log extents and non-monotonic axes', () => {
    const x = [0, 1, 2, 2.5, 2.0, 4.0, Number.NaN, 5.0]
    assert.equal(isMonotonicAscending(x), false)
    const series = [{ name: 'mixed', data: [0, -2, 4, Number.NaN, 8, Number.POSITIVE_INFINITY, 3, 0.5], color: '#000' }]
    const linear = computeYExtent(x, series, 0, 5, false, true, new Set(), false)
    assert.equal(linear.min, -8)
    assert.equal(linear.max, 8)
    assert.equal(linear.hasNonPositive, true)
    const log = computeYExtent(x, series, 0, 5, true, false, new Set(), false)
    assert.equal(log.hasPositive, true)
    assert.equal(log.hasNonPositive, true)
    assert.ok(log.min <= Math.log10(0.5) + 1e-12 && log.max >= Math.log10(8) - 1e-12)
    const nearest = nearestXIndex(x, 2.4, false)
    assert.equal(nearest !== null && Number.isFinite(x[nearest]), true)
    const hidden = computeYExtent(x, series, 0, 5, false, false, new Set(['mixed']), false)
    assert.equal(hidden.finiteCount, 0)
    const huge = new Array<number>(100_000).fill(0)
    huge[2] = Number.NaN
    huge[55_555] = 7
    assert.deepEqual(finiteXDomain(huge), { min: 0, max: 7, finiteCount: 99_999 })
    assert.equal(Number.isFinite(computeYExtent([0, 1], [{ name: 'a', data: [0, 1], color: '#000' }], 0, 1, false, false, new Set(), true).max), true)
  })
})
