import { useEffect } from 'react'
import { useWorkbench } from '../../hooks/useWorkbench.ts'
import { InfoBadge, MetricCard } from '../../components/shared/StatusBanner.tsx'

function fmtDomain(range: [number, number] | null | undefined): string {
  return range ? `${range[0]} – ${range[1]}` : '未开放'
}

export function SystemWorkspace() {
  const { state, controller } = useWorkbench()
  const { scientificModel, runs } = state
  const exp = runs.experimentStatus

  useEffect(() => {
    void controller.refreshExperimentStatus()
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
