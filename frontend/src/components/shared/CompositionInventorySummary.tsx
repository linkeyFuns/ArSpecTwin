import { InfoBadge } from './StatusBanner.tsx'
import {
  compositionInventoryBadges,
  compositionInventoryRows,
  type ArgonChargeInventorySummary,
} from '../../utils/compositionInventory.ts'

export function CompositionInventorySummary({
  inventory,
}: {
  inventory: ArgonChargeInventorySummary | null | undefined
}) {
  if (!inventory) return null
  const badges = compositionInventoryBadges(inventory)
  const rows = compositionInventoryRows(inventory)
  return (
    <div className="rounded-md border border-slate-200 bg-slate-50/70 p-3.5 text-xs">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="font-semibold text-slate-800">组成与电荷账本摘要（composition_inventory）</h3>
        <div className="flex flex-wrap gap-2">
          {badges.map((badge) => (
            <InfoBadge key={badge.text} tone={badge.tone}>
              {badge.text}
            </InfoBadge>
          ))}
        </div>
      </div>
      <dl className="mt-2 grid gap-x-4 gap-y-1.5 sm:grid-cols-2 lg:grid-cols-3">
        {rows.map((row) => (
          <div key={row.key} className="flex justify-between gap-2">
            <dt className="text-slate-500">{row.label}</dt>
            <dd className="font-mono text-slate-800">{row.value}</dd>
          </div>
        ))}
      </dl>
      {inventory.assumption_note && (
        <p className="mt-2 text-[11px] text-slate-600">{inventory.assumption_note}</p>
      )}
    </div>
  )
}
