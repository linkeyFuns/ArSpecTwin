import { SpectrumChart } from '../../components/spectrum/SpectrumChart.tsx'
import type { LineIdentificationResult, SyntheticStudyResult } from '../../types/diagnostics.ts'

const fmt = (value: number | null | undefined, digits = 4): string => {
  if (value === null || value === undefined || !Number.isFinite(value)) return '—'
  const abs = Math.abs(value)
  if (abs !== 0 && (abs < 1e-3 || abs >= 1e4)) return value.toExponential(digits - 1)
  return value.toPrecision(digits)
}

const fmtPercent = (value: number | null | undefined): string => {
  if (value === null || value === undefined || !Number.isFinite(value)) return '—'
  return `${(value * 100).toFixed(2)}%`
}

export function DiagnosticsResults({
  result, lineIdResult,
}: { result: SyntheticStudyResult; lineIdResult: LineIdentificationResult | null }) {
  const paramNames = result
    ? result.parameter_recovery.length > 0
      ? result.parameter_recovery.map((r) => r.name)
      : Object.keys(result.weakest_direction)
    : []

  return (
    <div className="space-y-6">
      <section className="rounded-lg border border-slate-200 bg-white p-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="text-sm font-semibold text-slate-800">
              观测谱与拟合预测（run_id: <span className="font-mono">{result.run_id}</span>）
            </h3>
            <p className="mt-0.5 font-mono text-[11px] text-slate-500">
              replay_digest: {result.replay_digest}
            </p>
          </div>
          <div className="flex gap-2 text-xs">
            {Object.entries(result.artifacts).map(([name, url]) => (
              <a
                key={name}
                href={url}
                download={name}
                className="rounded border border-slate-300 px-2 py-0.5 text-slate-700 hover:bg-slate-50"
              >
                下载 {name}
              </a>
            ))}
          </div>
        </div>
        {result.status === 'blocked' && (
          <div className="mt-3 rounded border border-amber-300 bg-amber-50 p-3 text-xs text-amber-900">
            <p className="font-semibold">
              反演状态：blocked（reason_code: {result.reason_code ?? 'unknown'}）
            </p>
            {result.unrecoverable_diagnosis.length > 0 && (
              <ul className="mt-1 list-disc pl-5">
                {result.unrecoverable_diagnosis.map((line) => (
                  <li key={line}>{line}</li>
                ))}
              </ul>
            )}
          </div>
        )}
        <div className="mt-3">
          <SpectrumChart
            x={result.wavelength_nm}
            physicalXAxis
            series={[
              { name: '观测计数', data: result.observed_counts, color: '#2563eb' },
              { name: '拟合预测', data: result.predicted_counts, color: '#ea580c' },
            ]}
          />
        </div>
        <div className="mt-4">
          <h4 className="mb-1 text-xs font-medium text-slate-700">白化残差（valid 通道）</h4>
          <SpectrumChart
            x={result.wavelength_nm}
            physicalXAxis
            allowNegativeY
            series={[
              { name: '白化残差', data: result.whitened_residuals, color: '#0f766e' },
            ]}
          />
        </div>
      </section>

      <section className="rounded-lg border border-slate-200 bg-white p-5">
        <h3 className="text-sm font-semibold text-slate-800">参数恢复与局部 Fisher / SVD 诊断</h3>
        <p className="mt-1 text-xs text-slate-600">
          数据专用有效秩：{result.data_effective_rank} / {result.free_parameter_count} · 条件数：
          {fmt(result.condition_number)} · 状态：{result.status}
          {result.reason_code ? ` (${result.reason_code})` : ''} · Fisher 评估点：
          {result.evaluation_point_source}
        </p>
        <p className="mt-1 text-xs text-slate-600">
          奇异值：
          <span className="font-mono">
            {result.singular_values.map((v) => fmt(v, 3)).join(', ') || '—'}
          </span>
          {' · '}最弱奇异方向：
          <span className="font-mono">
            {Object.entries(result.weakest_direction)
              .map(([k, v]) => `${k}=${fmt(v, 3)}`)
              .join(', ') || '—'}
          </span>
        </p>
        <p className="mt-1 text-[11px] text-amber-800">{result.locality_caveat}</p>
        {result.unrecoverable_diagnosis.length > 0 && result.status !== 'blocked' && (
          <div className="mt-2 rounded border border-amber-200 bg-amber-50 p-2.5 text-xs text-amber-900">
            <p className="font-medium">不可恢复/耦合诊断提示：</p>
            <ul className="mt-1 list-disc pl-5">
              {result.unrecoverable_diagnosis.map((line) => (
                <li key={line}>{line}</li>
              ))}
            </ul>
          </div>
        )}
        <div className="mt-3 overflow-x-auto">
          <table className="w-full border-collapse text-left text-xs">
            <thead>
              <tr className="border-b border-slate-200 text-slate-500">
                <th className="py-1.5 pr-3">参数</th>
                <th className="py-1.5 pr-3">单位</th>
                <th className="py-1.5 pr-3">合成真值</th>
                <th className="py-1.5 pr-3">反演估计</th>
                <th className="py-1.5 pr-3">相对误差</th>
                <th className="py-1.5">局部 Fisher 1σ</th>
              </tr>
            </thead>
            <tbody>
              {result.parameter_recovery.map((row) => (
                <tr key={row.name} className="border-b border-slate-100">
                  <td className="py-1.5 pr-3 font-mono">{row.name}</td>
                  <td className="py-1.5 pr-3">{row.unit}</td>
                  <td className="py-1.5 pr-3 font-mono">{fmt(row.truth)}</td>
                  <td className="py-1.5 pr-3 font-mono">{fmt(row.estimate)}</td>
                  <td className="py-1.5 pr-3 font-mono">{fmtPercent(row.relative_error)}</td>
                  <td className="py-1.5 font-mono">{fmt(row.local_fisher_std)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        {result.correlation_matrix && result.correlation_matrix.length === paramNames.length && (
          <div className="mt-4">
            <h4 className="text-xs font-semibold text-slate-700">数据专用 Fisher 参数相关性矩阵</h4>
            <div className="mt-2 overflow-x-auto">
              <table className="w-full border-collapse text-left text-xs">
                <thead>
                  <tr className="border-b border-slate-200 text-slate-500">
                    <th className="py-1 pr-3">参数</th>
                    {paramNames.map((name) => (
                      <th key={name} className="py-1 pr-3 font-mono">
                        {name}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {result.correlation_matrix.map((row, rIdx) => (
                    <tr key={paramNames[rIdx]} className="border-b border-slate-100">
                      <td className="py-1 pr-3 font-mono text-slate-700">{paramNames[rIdx]}</td>
                      {row.map((val, cIdx) => (
                        <td key={`${rIdx}-${cIdx}`} className="py-1 pr-3 font-mono">
                          {fmt(val, 3)}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </section>

      <section className="rounded-lg border border-slate-200 bg-white p-5">
        <h3 className="text-sm font-semibold text-slate-800">
          六类可分离不确定度账本（完整科学不确定度已量化：
          {result.complete_scientific_uncertainty_quantified ? '是' : '否'}）
        </h3>
        <div className="mt-3 overflow-x-auto">
          <table className="w-full border-collapse text-left text-xs">
            <thead>
              <tr className="border-b border-slate-200 text-slate-500">
                <th className="py-1.5 pr-3">来源类别</th>
                <th className="py-1.5 pr-3">状态</th>
                <th className="py-1.5 pr-3">方法</th>
                <th className="py-1.5 pr-3">物理域 1σ</th>
                <th className="py-1.5">说明</th>
              </tr>
            </thead>
            <tbody>
              {result.uncertainty_budget.map((row) => (
                <tr key={row.category} className="border-b border-slate-100">
                  <td className="py-1.5 pr-3 font-mono">{row.category}</td>
                  <td className="py-1.5 pr-3">
                    <span
                      className={`rounded px-1.5 py-0.5 text-[11px] ${
                        row.status === 'quantified'
                          ? 'bg-emerald-50 text-emerald-700'
                          : 'bg-slate-100 text-slate-700'
                      }`}
                    >
                      {row.status}
                    </span>
                  </td>
                  <td className="py-1.5 pr-3 font-mono">{row.method ?? '—'}</td>
                  <td className="py-1.5 pr-3 font-mono text-[11px]">
                    {row.parameter_std_physical
                      ? Object.entries(row.parameter_std_physical)
                          .map(([k, v]) => `${k}: ${fmt(v, 3)}`)
                          .join('; ')
                      : '—'}
                  </td>
                  <td className="py-1.5 text-slate-600">{row.summary_note}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      {result.experiment_design.length > 0 && (
        <section className="rounded-lg border border-slate-200 bg-white p-5">
          <h3 className="text-sm font-semibold text-slate-800">
            虚拟实验设计对比（排序：{result.experiment_design_ranking.join(' > ')}）
          </h3>
          <p className="mt-1 text-[11px] text-amber-800">{result.experiment_design_caveat}</p>
          <div className="mt-3 overflow-x-auto">
            <table className="w-full border-collapse text-left text-xs">
              <thead>
                <tr className="border-b border-slate-200 text-slate-500">
                  <th className="py-1.5 pr-3">候选配置</th>
                  <th className="py-1.5 pr-3">分辨率 (nm)</th>
                  <th className="py-1.5 pr-3">饱和数</th>
                  <th className="py-1.5 pr-3">峰值 SNR</th>
                  <th className="py-1.5 pr-3">有效秩</th>
                  <th className="py-1.5 pr-3">Fisher logdet</th>
                  <th className="py-1.5">最差参数相对 1σ</th>
                </tr>
              </thead>
              <tbody>
                {result.experiment_design.map((row) => (
                  <tr key={row.candidate_id} className="border-b border-slate-100">
                    <td className="py-1.5 pr-3 font-mono">{row.candidate_id}</td>
                    <td className="py-1.5 pr-3 font-mono">{fmt(row.nominal_resolution_nm)}</td>
                    <td className="py-1.5 pr-3 font-mono">{row.saturated_channels}</td>
                    <td className="py-1.5 pr-3 font-mono">{fmt(row.peak_snr)}</td>
                    <td className="py-1.5 pr-3 font-mono">{row.effective_rank}</td>
                    <td className="py-1.5 pr-3 font-mono">{fmt(row.fisher_logdet)}</td>
                    <td className="py-1.5 font-mono">
                      {fmtPercent(row.worst_parameter_relative_std)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {lineIdResult && (
        <section className="rounded-lg border border-slate-200 bg-white p-5">
          <h3 className="text-sm font-semibold text-slate-800">
            谱线识别与混叠结果（检出 {lineIdResult.peak_count} 峰；登记{' '}
            {lineIdResult.registered_source_rows} 行 / {lineIdResult.computable_transitions}{' '}
            条可计算线 / {lineIdResult.identification_only_rows} 条仅识别行）
          </h3>
          <div className="mt-3 overflow-x-auto">
            <table className="w-full border-collapse text-left text-xs">
              <thead>
                <tr className="border-b border-slate-200 text-slate-500">
                  <th className="py-1.5 pr-3">峰位 (nm)</th>
                  <th className="py-1.5 pr-3">FWHM (nm)</th>
                  <th className="py-1.5 pr-3">归属状态</th>
                  <th className="py-1.5 pr-3">混叠</th>
                  <th className="py-1.5 pr-3">候选跃迁（物种 / Δλ / 可算线强）</th>
                  <th className="py-1.5">不确定性说明</th>
                </tr>
              </thead>
              <tbody>
                {lineIdResult.peaks.map((peak) => (
                  <tr key={peak.peak_index} className="border-b border-slate-100">
                    <td className="py-1.5 pr-3 font-mono">{fmt(peak.wavelength_nm, 6)}</td>
                    <td className="py-1.5 pr-3 font-mono">{fmt(peak.fwhm_nm, 4)}</td>
                    <td className="py-1.5 pr-3 font-mono">{peak.assignment_status}</td>
                    <td className="py-1.5 pr-3">
                      {peak.blended ? '混叠' : peak.resolution_adequacy}
                    </td>
                    <td className="py-1.5 pr-3 font-mono text-[11px]">
                      {peak.candidates.length > 0
                        ? peak.candidates
                            .slice(0, 3)
                            .map(
                              (c) =>
                                `${c.species} ${fmt(c.catalog_wavelength_nm, 6)} (Δ=${fmt(
                                  c.delta_wavelength_nm,
                                  3,
                                )}, ${c.computable_line_strength ? '可算A' : '仅识别'})`,
                            )
                            .join(' | ')
                        : '—'}
                    </td>
                    <td className="py-1.5 text-slate-600">{peak.uncertainty_note}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
    </div>
  )
}
