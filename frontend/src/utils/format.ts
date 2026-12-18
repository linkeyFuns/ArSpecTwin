/** Pure UI formatting & safe input parsing helpers (zero physical unit conversions). */

export function formatSci(value: number | null | undefined, digits = 3): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return '—'
  if (value === 0) return '0'
  const abs = Math.abs(value)
  if (abs >= 1e4 || abs < 1e-3) return value.toExponential(digits)
  return Number(value.toPrecision(digits + 1)).toString()
}

export function formatFixed(value: number | null | undefined, digits = 2): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return '—'
  return value.toFixed(digits)
}

export function parseFiniteNumber(raw: string, fallback: number): number {
  const trimmed = raw.trim()
  if (!trimmed) return fallback
  const parsed = Number(trimmed)
  return Number.isFinite(parsed) ? parsed : fallback
}

export function parseNumberSeries(raw: string, { strict = false } = {}): number[] {
  const tokens = raw
    .split(/[,\s;]+/)
    .map((token) => token.trim())
    .filter((token) => token.length > 0)
  const values = tokens.map((token) => (
    strict && !/^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:e[+-]?\d+)?$/i.test(token)
      ? Number.NaN : Number(token)
  ))
  return strict ? values : values.filter(Number.isFinite)
}

export function shortDigest(digest: string | null | undefined): string {
  if (!digest) return '—'
  return digest.startsWith('sha256:') ? digest.slice(0, 19) + '…' : digest.slice(0, 12)
}
