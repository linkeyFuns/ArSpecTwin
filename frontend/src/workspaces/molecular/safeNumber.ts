export function safeNumber(raw: string, fallback: number): number {
  if (raw.trim() === '') return fallback
  const parsed = Number(raw)
  return Number.isFinite(parsed) ? parsed : fallback
}
