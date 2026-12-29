import type { CRModelInfo, CRResearchResult } from '../../types/crResearch.ts'
import { applicabilityTone, solverAcceptancePassed, CR_AVAILABILITY_LABELS, CR_CHECK_LABELS, CR_MODE_LABELS, CR_ROLE_LABELS, CR_STATUS_LABELS } from '../../utils/crResearch.ts'
import { InfoBadge } from '../shared/StatusBanner.tsx'

export function CRModelStatusStrip({ model }: { model: CRModelInfo | null }) {
  if (!model) return null
  return (
    <div className="flex flex-wrap gap-1.5" aria-label="模型状态">
      <InfoBadge tone={model.availability === 'available' ? 'ok' : 'blocked'}>
        数据可用性：{CR_AVAILABILITY_LABELS[model.availability] ?? model.availability}
      </InfoBadge>
      <InfoBadge tone={model.role === 'explicit_research_candidate' || model.role === 'current_research_candidate' ? 'ok' : 'neutral'}>
        科学定位：{CR_ROLE_LABELS[model.role] ?? model.role}
      </InfoBadge>
      {model.temperature_nodes_eV ? (
        <InfoBadge tone="warn">温度约束：仅冻结节点 {model.temperature_nodes_eV.length} 个</InfoBadge>
      ) : model.temperature_bounds_eV ? (
        <InfoBadge>硬温度界：{model.temperature_bounds_eV[0]}–{model.temperature_bounds_eV[1]} eV</InfoBadge>
      ) : null}
      <InfoBadge tone={model.evidence_status.toLowerCase().includes('no_') ? 'warn' : 'neutral'}>
        证据状态：{model.evidence_status}
      </InfoBadge>
    </div>
  )
}

export function CRResultStatusStrip({
  result,
  model,
}: {
  result: CRResearchResult
  model?: CRModelInfo | null
}) {
  const solverOk = solverAcceptancePassed(result)
  const applicableEntries = Object.entries(result.solver_acceptance)
  const failed = applicableEntries.filter(([, value]) => value === false).map(([key]) => CR_CHECK_LABELS[key] ?? key)
  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center gap-1.5" aria-label="结果质量状态">
        <InfoBadge tone={model ? (model.availability === 'available' ? 'ok' : 'blocked') : 'neutral'}>
          数据可用性：{model ? (CR_AVAILABILITY_LABELS[model.availability] ?? model.availability) : '当前模型目录未找到该结果模型'}
        </InfoBadge>
        <InfoBadge tone={solverOk ? 'ok' : 'blocked'}>
          数值验收：{solverOk ? '通过' : failed.length > 0 ? `未通过（${failed.join('、')}）` : '未通过/不完整'}
        </InfoBadge>
        <InfoBadge tone={applicabilityTone(result.applicability_status)}>
          物理适用性：{CR_STATUS_LABELS[result.applicability_status] ?? result.applicability_status}
        </InfoBadge>
        <InfoBadge tone="neutral">
          温控策略：{result.temperature_evaluation === 'mcelroy-tabulated-nodes/1'
            ? 'McElroy 冻结节点（无离网格插值）'
            : '现有速率表规则'}
        </InfoBadge>
      </div>
      <p className="text-[11px] leading-5 text-slate-600">
        求解模式：{CR_MODE_LABELS[result.input.mode ?? 'fixed_ne']} · 电子密度 {result.ne_m3.toExponential(3)} m⁻³ · {result.line_count} 条谱线
        {result.observed_truncation_differences || result.observed_net_flux_abs_differences_m3_s ? ' · 来源差异/截断误差界已记录' : ''}
      </p>
      {result.failed_criteria.length > 0 && (
        <p className="text-xs text-amber-800">未通过判据：{result.failed_criteria.join('、')}</p>
      )}
    </div>
  )
}
