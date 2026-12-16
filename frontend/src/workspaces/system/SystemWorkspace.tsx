import { useEffect } from 'react'
import { useWorkbench } from '../../hooks/useWorkbench.ts'
import { InfoBadge, MetricCard } from '../../components/shared/StatusBanner.tsx'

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
          后端权威科学能力注册表（{scientificModel.capabilities.length} 项）
        </h2>
        <div className="overflow-x-auto">
          <table className="w-full border-collapse text-left text-xs">
            <thead>
              <tr className="border-b border-slate-200 text-slate-500">
                <th className="py-1.5 pr-3">能力标识</th>
                <th className="py-1.5 pr-3">物种</th>
                <th className="py-1.5 pr-3">时间域</th>
                <th className="py-1.5 pr-3">有效波段 (nm)</th>
                <th className="py-1.5 pr-3">证据 / 审核状态</th>
                <th className="py-1.5">说明</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {scientificModel.capabilities.map((cap) => (
                <tr key={cap.capability_id}>
                  <td className="py-2 pr-3 font-mono text-[11px]">{cap.capability_id}</td>
                  <td className="py-2 pr-3">{cap.species.join(', ')}</td>
                  <td className="py-2 pr-3 font-mono text-[11px]">{cap.temporal_regime}</td>
                  <td className="py-2 pr-3 font-mono text-[11px]">{cap.wavelength_valid_nm.join(' – ')}</td>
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
