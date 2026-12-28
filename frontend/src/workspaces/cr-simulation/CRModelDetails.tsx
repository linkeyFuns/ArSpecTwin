import type { CRModelInfo } from '../../types/crResearch.ts'
import { CRModelStatusStrip } from '../../components/cr/CRStatus.tsx'
import { CR_AVAILABILITY_LABELS, CR_ROLE_LABELS } from '../../utils/crResearch.ts'

export function CRModelDetails({ model }: { model: CRModelInfo }) {
  const numberCounts = [model.level_count, model.process_count].filter((value) => value !== null && value !== undefined)
  return (
    <div className="space-y-1.5 rounded-md border border-slate-200 bg-slate-50 p-2.5 text-[11px] leading-5 text-slate-700">
      <div><strong className="text-xs text-slate-900">{model.version_label}</strong></div>
      <p>{CR_ROLE_LABELS[model.role] ?? model.role}</p>
      {numberCounts.length > 0 && (
        <p>{model.level_count ?? '—'} 态 · {model.process_count ?? '—'} 个动力学过程</p>
      )}
      <p className="break-all font-mono text-[10px] text-slate-500">SHA-256 {model.dataset_sha256.slice(0, 16)}…</p>
      <CRModelStatusStrip model={model} />
      <details className="rounded border border-slate-200 bg-white/70 p-2">
        <summary className="cursor-pointer font-medium text-slate-800">模型身份、来源与完整警告</summary>
        <div className="mt-2 space-y-1.5">
          <p><span className="font-medium">模型说明：</span>{model.scientific_meaning}</p>
          <p><span className="font-medium">注册表角色：</span>{model.role}（{CR_ROLE_LABELS[model.role] ?? model.role}）</p>
          <p><span className="font-medium">模型范围：</span>{model.model_scope}</p>
          <p><span className="font-medium">资产解析：</span>{model.resolution_mode ?? '未解析'} · {CR_AVAILABILITY_LABELS[model.availability] ?? model.availability}（{model.availability_detail}）</p>
          <p className="break-all"><span className="font-medium">完整数据集 SHA-256：</span><span className="font-mono">{model.dataset_sha256}</span></p>
          {model.source_summary && <p><span className="font-medium">数据来源记录：</span>{model.source_summary}</p>}
          {model.evidence_summary && <p><span className="font-medium">证据摘要：</span>{model.evidence_summary}</p>}
          <p><span className="font-medium">证据状态：</span>{model.evidence_status}</p>
          <p><span className="font-medium">许可与访问：</span>{model.license_access}</p>
          {model.temperature_bounds_eV && (
            <p><span className="font-medium">硬温度界：</span>{model.temperature_bounds_eV[0]}–{model.temperature_bounds_eV[1]} eV</p>
          )}
          {model.temperature_domain_eV && (
            <p><span className="font-medium">已扫描证据域：</span>{model.temperature_domain_eV[0]}–{model.temperature_domain_eV[1]} eV</p>
          )}
          {model.temperature_nodes_eV && (
            <p><span className="font-medium">冻结温度节点：</span>{model.temperature_nodes_eV.map((value) => value.toFixed(2)).join('、')} eV</p>
          )}
          {model.applicability_basis && <p><span className="font-medium">适用域依据：</span>{model.applicability_basis}</p>}
          {model.derived_from_model_id && <p><span className="font-medium">派生来源：</span>{model.derived_from_model_id}</p>}
          {model.scientific_warnings.length > 0 && (
            <ul className="list-disc space-y-0.5 pl-4 text-amber-900">
              {model.scientific_warnings.map((warning) => <li key={warning}>{warning}</li>)}
            </ul>
          )}
        </div>
      </details>
    </div>
  )
}
