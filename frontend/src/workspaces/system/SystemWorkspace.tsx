import { useEffect, useState } from 'react'
import type { ApiSchemas } from '../../api/generated/api.generated.ts'
import { experimentApi } from '../../api/services/experiment.ts'
import { useWorkbench } from '../../hooks/useWorkbench.ts'
import { InfoBadge, MetricCard } from '../../components/shared/StatusBanner.tsx'

function fmtDomain(range: [number, number] | null | undefined): string {
  return range ? `${range[0]} – ${range[1]}` : '未开放'
}

const DATA_STATUS = { reference_available: '已有参考', awaiting_data: '等待数据', missing: '缺少资料' }
const AUTHORIZATION_STATUS = {
  existing_scope: '沿用原用途', awaiting_authorization: '等待授权', undetermined: '待明确',
}

export function SystemWorkspace() {
  const { state, controller } = useWorkbench()
  const { scientificModel, runs } = state
  const exp = runs.experimentStatus
  const [researchStatus, setResearchStatus] = useState<ApiSchemas['ResearchPreparationStatusResponse'] | null>(null)
  const [researchStatusError, setResearchStatusError] = useState<string | null>(null)
  const readiness = scientificModel.coupledCRReadiness

  useEffect(() => {
    void controller.refreshExperimentStatus()
    let active = true
    void experimentApi.getResearchPreparationStatus().then(
      (status) => { if (active) setResearchStatus(status) },
      (err: unknown) => { if (active) setResearchStatusError(err instanceof Error ? err.message : String(err)) },
    )
    return () => { active = false }
  }, [controller])

  return (
    <div className="space-y-5">
      <div className="workbench-card space-y-4">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div>
            <h2 className="text-sm font-semibold text-slate-900">真实仪器与实验标定门禁状态</h2>
            <p className="mt-0.5 text-xs text-slate-600">
              Shamrock SR-500i、SR430 与 PMT 实机采集保持只读隔离（EXP-AR-v1.0.0），未经门禁审批不进入标定模式。
            </p>
          </div>
          {exp && (
            <InfoBadge tone="warn">
              {exp.device_connection_status?.toUpperCase()} / {exp.calibration_validation_status?.toUpperCase()}
            </InfoBadge>
          )}
        </div>
        {exp ? (
          <div className="grid gap-3 sm:grid-cols-3">
            <MetricCard label="实验标定请求契约" value={exp.calibration_request_id} sub={exp.calibration_review_status} />
            <MetricCard label="设备联机状态" value={exp.device_connection_status ?? 'paused'} sub={`标定目录：${exp.calibration_dir}（${exp.calibration_file_count} 文件）`} />
            <MetricCard label="标定验证状态" value={exp.calibration_validation_status ?? 'blocked'} sub={`不确定度模式：${exp.uncertainty_mode}`} />
          </div>
        ) : (
          <p className="text-xs text-slate-500">正在加载实验接口门禁状态…</p>
        )}
      </div>

      <div className="workbench-card space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-sm font-semibold text-slate-900">只读科研准备与工作流接口（六阶段边界）</h2>
          {researchStatus && (
            <InfoBadge tone="warn">
              {researchStatus.protocol_id} · {researchStatus.interface_status}
            </InfoBadge>
          )}
        </div>
        {researchStatusError && <p role="alert" className="text-xs text-red-700">{researchStatusError}</p>}
        {researchStatus ? (
          <div className="space-y-2 text-xs">
            <div className="grid gap-2 sm:grid-cols-3">
              <MetricCard label="实验接口证据" value={researchStatus.evidence_level_interface ?? 'E0'} sub="experimental_validation=false" />
              <MetricCard label="合成夹具证据" value={researchStatus.evidence_level_synthetic_fixture ?? 'E3'} sub={researchStatus.scientific_validation ?? 'not_validated'} />
              <MetricCard label="离线 ADF 解析器" value={researchStatus.offline_adf_parsers_exposed ? '已暴露' : '未暴露到 Web UI'} sub="保持离线工具边界" />
            </div>
            <div className="rounded border border-slate-200 bg-slate-50 p-2.5">
              <div className="font-medium text-slate-700">阶段：{researchStatus.stages.join(' → ')}</div>
              <ul className="mt-1 space-y-0.5 text-slate-600">
                {Object.entries(researchStatus.software_responsibilities).map(([name, text]) => (
                  <li key={name}><span className="font-mono">{name}</span>：{text}</li>
                ))}
              </ul>
              <p className="mt-1 text-[11px] text-slate-500">{researchStatus.boundary_note}</p>
            </div>
          </div>
        ) : (
          <p className="text-xs text-slate-500">正在加载只读科研准备接口状态…</p>
        )}
      </div>

      <div className="workbench-card space-y-3">
        <h2 className="text-sm font-semibold text-slate-900">
          后端权威科学能力注册表与四级覆盖域（{scientificModel.capabilities.length} 项）
        </h2>
        <div className="overflow-x-auto">
          <table className="w-full border-collapse text-left text-xs">
            <thead>
              <tr className="border-b border-slate-200 text-slate-500">
                <th className="py-1.5 pr-3">能力标识</th>
                <th className="py-1.5 pr-3">物种</th>
                <th className="py-1.5 pr-3">目录覆盖 (nm)</th>
                <th className="py-1.5 pr-3">可执行覆盖 (nm)</th>
                <th className="py-1.5 pr-3">核验覆盖 (nm)</th>
                <th className="py-1.5 pr-3">诊断覆盖 (nm)</th>
                <th className="py-1.5 pr-3">证据 / 审核状态</th>
                <th className="py-1.5">说明</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {scientificModel.capabilities.map((cap) => (
                <tr key={cap.capability_id}>
                  <td className="py-2 pr-3 font-mono text-[11px]">{cap.capability_id}</td>
                  <td className="py-2 pr-3">{cap.species.join(', ')}</td>
                  <td className="py-2 pr-3 font-mono text-[11px] text-slate-500">{fmtDomain(cap.catalog_coverage_nm)}</td>
                  <td className="py-2 pr-3 font-mono text-[11px] font-medium text-[#184b54]">{fmtDomain(cap.executable_coverage_nm)}</td>
                  <td className="py-2 pr-3 font-mono text-[11px]">{fmtDomain(cap.validated_coverage_nm)}</td>
                  <td className="py-2 pr-3 font-mono text-[11px]">{fmtDomain(cap.diagnostic_coverage_nm)}</td>
                  <td className="py-2 pr-3">
                    <InfoBadge tone={cap.review_status === 'unreviewed' ? 'warn' : 'ok'}>
                      {cap.evidence_level} · {cap.review_status}
                    </InfoBadge>
                  </td>
                  <td className="py-2 text-slate-600">{cap.label}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {readiness && (
        <div className="workbench-card space-y-3">
          <div className="flex items-center justify-between gap-2">
            <h2 className="text-sm font-semibold text-slate-900">Ar I / Ar II 耦合 CR 数据就绪状态</h2>
            <InfoBadge tone="blocked">{readiness.status === 'blocked' ? '未开放计算' : readiness.status}</InfoBadge>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead><tr className="border-b border-slate-200 text-slate-500">
                <th className="py-1.5 pr-3">所需数据</th>
                <th className="py-1.5 pr-3">数据状态</th>
                <th className="py-1.5 pr-3">授权状态</th>
                <th className="py-1.5">当前依据</th>
              </tr></thead>
              <tbody className="divide-y divide-slate-100">
                {readiness.requirements.map((item) => (
                  <tr key={item.channel}>
                    <th scope="row" className="py-2 pr-3 font-medium">{item.channel}</th>
                    <td className="py-2 pr-3">{DATA_STATUS[item.data_status]}</td>
                    <td className="py-2 pr-3">{AUTHORIZATION_STATUS[item.authorization_status]}</td>
                    <td className="py-2 text-slate-600">{item.evidence}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {scientificModel.operatorConsumption.length > 0 && (
        <div className="workbench-card space-y-3">
          <h2 className="text-sm font-semibold text-slate-900">
            科学算子参数消费矩阵（{scientificModel.operatorConsumption.length} 类算子）
          </h2>
          <p className="text-xs text-slate-600">
            与后端 /api/scene-lab/virtual/capabilities 实时同步；未消费参数在兼容性预检阶段拦截。
          </p>
          <div className="space-y-2">
            {scientificModel.operatorConsumption.map((op) => (
              <details key={op.operator_key} className="rounded-md border border-slate-200 bg-slate-50/70 p-2.5 text-xs">
                <summary className="cursor-pointer font-mono font-medium text-slate-800">
                  {op.operator_key}{' '}
                  <span className="font-sans font-normal text-slate-500">
                    （展宽：{op.supported_broadening_modes.join(', ')} · 光子能量：{op.supported_photon_energy_conventions.join(', ')}）
                  </span>
                </summary>
                <div className="mt-2 overflow-x-auto">
                  <table className="w-full border-collapse text-left text-[11px]">
                    <thead>
                      <tr className="border-b border-slate-200 text-slate-500">
                        <th className="py-1 pr-3">参数路径</th>
                        <th className="py-1 pr-3">消费状态</th>
                        <th className="py-1">说明</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {op.entries.map((entry) => (
                        <tr key={entry.parameter_path}>
                          <td className="py-1 pr-3 font-mono">{entry.parameter_path}</td>
                          <td className="py-1 pr-3 font-mono">{entry.status}</td>
                          <td className="py-1 text-slate-600">{entry.notes}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </details>
            ))}
          </div>
        </div>
      )}

      <div className="workbench-card space-y-3">
        <h2 className="text-sm font-semibold text-slate-900">
          后端权威物理量词典（{scientificModel.physicalQuantities.length} 项）
        </h2>
        <div className="overflow-x-auto">
          <table className="w-full border-collapse text-left text-xs">
            <thead>
              <tr className="border-b border-slate-200 text-slate-500">
                <th className="py-1.5 pr-3">字段名</th>
                <th className="py-1.5 pr-3">符号</th>
                <th className="py-1.5 pr-3">单位</th>
                <th className="py-1.5">物理定义</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {scientificModel.physicalQuantities.map((q) => (
                <tr key={q.field_name}>
                  <td className="py-1.5 pr-3 font-mono text-[11px]">{q.field_name}</td>
                  <td className="py-1.5 pr-3 font-mono text-[11px]">{q.symbol}</td>
                  <td className="py-1.5 pr-3 font-mono text-[11px]">{q.unit}</td>
                  <td className="py-1.5 text-slate-600">{q.definition}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  )
}
