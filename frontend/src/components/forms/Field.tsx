import type { ReactNode } from 'react'

export function Field({
  label,
  hint,
  children,
}: {
  label: string
  hint?: string
  children: ReactNode
}) {
  return (
    <label className="block space-y-1 text-xs">
      <span className="font-medium text-slate-700">{label}</span>
      {children}
      {hint && <span className="block text-[11px] text-slate-500">{hint}</span>}
    </label>
  )
}

export function NumberInput({
  value,
  onChange,
  step,
  min,
  max,
  disabled,
}: {
  value: number | null
  onChange: (value: number) => void
  step?: number | 'any'
  min?: number
  max?: number
  disabled?: boolean
}) {
  return (
    <input
      type="number"
      step={step ?? 'any'}
      min={min}
      max={max}
      disabled={disabled}
      value={value !== null && Number.isFinite(value) ? value : ''}
      onChange={(e) => {
        const parsed = e.target.valueAsNumber
        if (Number.isFinite(parsed)) onChange(parsed)
      }}
      className="workbench-input w-full"
    />
  )
}

export function SelectInput<T extends string>({
  value,
  options,
  onChange,
  disabled,
}: {
  value: T
  options: ReadonlyArray<{ value: T; label: string }>
  onChange: (value: T) => void
  disabled?: boolean
}) {
  return (
    <select
      value={value}
      disabled={disabled}
      onChange={(e) => onChange(e.target.value as T)}
      className="workbench-input w-full"
    >
      {options.map((opt) => (
        <option key={opt.value} value={opt.value}>
          {opt.label}
        </option>
      ))}
    </select>
  )
}
