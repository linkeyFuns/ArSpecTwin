import { useMemo } from 'react'
import type { CRModelInfo, CRResearchResult } from '../../types/crResearch.ts'
import { CRResultStatusStrip } from '../../components/cr/CRStatus.tsx'
import { MetricCard } from '../../components/shared/StatusBanner.tsx'
import { CR_CHECK_LABELS, CR_MODE_LABELS, CR_STATUS_LABELS, numberToInput, slabTransfer } from '../../utils/crResearch.ts'

export function CRResultContext({
  result,
  model,
  resultModelMissing,
}: {
  result: CRResearchResult
  model: CRModelInfo | null
  resultModelMissing: boolean
}) {
  const input = result.input
  const densityLabel = result.model_scope === 'internal_ar2_fixed_density_comparison'
    ? '固定 Ar II 密度'
    : '总氩密度'
  return (
    <div className="rounded-md border border-slate-200 bg-slate-50/80 px-2.5 py-2 text-[11px] leading-5 text-slate-700" data-testid="cr-result-context">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <span className="font-medium text-slate-900">结果对应条件</span>
        <span>{model?.version_label ?? result.model_version}</span>
        <span className="font-mono">{result.model_id}</span>
        <span>{CR_MODE_LABELS[input.mode ?? 'fixed_ne']}</span>
        <span>Te={numberToInput(input.te_eV ?? 2)} eV</span>
        <span>ne={result.ne_m3.toExponential(6)} m⁻³（求解返回）</span>
        <span>
          {densityLabel}={numberToInput(
            input.mode === 'specified_state'
              ? (result.state_constraint?.total_argon_density_m3 ?? input.total_ar_m3 ?? 1e18)
              : (input.total_ar_m3 ?? 1e18),
          )} m⁻³
        </span>
        {input.mode === 'specified_state' && input.species_densities_m3 && (
          <span className="rounded bg-teal-100 px-1.5 py-0.5 text-[10px] text-teal-900">
            外部固定价态：{Object.entries(input.species_densities_m3).map(([sp, val]) => `${sp}=${Number(val).toExponential(2)}`).join(' · ')}
          </span>
        )}
        {result.charge_balance?.status === 'non_quasineutral_coupled_cr' && (
          <span className="rounded bg-red-100 px-1.5 py-0.5 text-[10px] text-red-900" data-testid="cr-non-quasineutral-badge">
            非准中性 n_i/n_e={result.charge_balance.charge_balance_ratio_ni_over_ne.toExponential(3)}
          </span>
        )}
        <span>波段 {input.min_nm ?? 300}–{input.max_nm ?? 900} nm</span>
        <span>源谱 σ {input.gaussian_sigma_nm ?? 0.05} nm · 光程 {input.los_m ?? 0.05} m</span>
        {result.instrument_pixel_nm.length > 0 && (
          <span>仪器 FWHM {input.instrument_fwhm_nm ?? 0.2} nm · 像素 {input.pixel_count ?? 2048}</span>
        )}
        <span>{input.include_lines ? '含完整模型跃迁表' : '未请求完整模型跃迁表'}</span>
        {input.boundary && <span className="rounded bg-amber-100 px-1.5 py-0.5 text-[10px] text-amber-900">DCMS 开放边界</span>}
        {input.forward?.transfer && input.forward.transfer !== 'optically_thin' && (
          <span className="rounded bg-amber-100 px-1.5 py-0.5 text-[10px] text-amber-900">
            传输：{input.forward.transfer}
          </span>
        )}
      </div>
      {resultModelMissing && (
        <p className="mt-1 text-amber-900">结果引用的模型 {result.model_id} 不在当前注册表目录中；未使用当前选中模型替代其质量状态。</p>
      )}
      <p className="mt-1 break-all font-mono text-[10px] text-slate-500">
        条件身份 {result.condition_identity}
        {result.forward && <> · 源谱身份 {result.forward.source_identity}</>}
        {result.instrument_pixel_nm.length > 0 && <> · 观测身份 {result.observation_identity}</>}
        {' · 数据 SHA '}{result.dataset_sha256}
      </p>
    </div>
  )
}

export function CRResultSummary({ result }: { result: CRResearchResult }) {
  const slab = slabTransfer(result)
  const fractionKeys = result.model_scope === 'internal_ar2_fixed_density_comparison' ? ['ArII'] : ['ArI', 'ArII', 'ArIII']
  const windowLines = useMemo(() => {
    if (!result.forward || !result.lines) return null
    return result.lines.flatMap((line) => line.vacuum_center_nm == null ? [] : [{
      ...line, wavelength_nm: line.vacuum_center_nm,
    }]).sort((left, right) => right.radiance_W_m2_sr - left.radiance_W_m2_sr).slice(0, 5)
  }, [result.forward, result.lines])
  const mainLines = windowLines ?? (result.main_lines ?? []).slice(0, 5)
  return (
    <div className="space-y-3 text-xs">
      <div className="grid gap-2 sm:grid-cols-3">
        {fractionKeys.map((species) => (
          <div key={species} className="rounded-md border border-slate-200 bg-slate-50/70 p-2.5">
            <span className="font-medium text-slate-800">{species} 分数：</span>
            <span className="font-mono">{result.fractions[species]?.toExponential(4) ?? '未提供'}</span>
          </div>
        ))}
      </div>
      <div>
        <h4 className="font-semibold text-slate-800">
          关键谱线{slab === 'uniform_slab_grid_v1' ? '（光学薄）' : slab ? '（孤立线出射）' : ''}
        </h4>
        {(result.key_lines ?? []).length > 0 ? (
          <ul className="mt-1 divide-y divide-slate-100 rounded-md border border-slate-200">
            {(result.key_lines ?? []).map((line) => (
              <li key={line.name} className="flex flex-wrap items-center justify-between gap-2 px-2.5 py-1.5">
                <span>{line.name} · {line.wavelength_nm?.toFixed(4) ?? '—'} nm · {line.status}</span>
                <span className="font-mono">
                  {line.radiance_W_m2_sr === null ? '未定义' : `${line.radiance_W_m2_sr.toExponential(4)} W m⁻² sr⁻¹`}
                </span>
              </li>
            ))}
          </ul>
        ) : (
          <p className="mt-1 text-slate-500">当前模型未定义标准关键线（内部对照或缺失跃迁）。</p>
        )}
      </div>
      {result.process_fluxes_m3_s && (
        <details className="rounded-md border border-slate-200 px-2.5 py-1.5">
          <summary className="cursor-pointer font-semibold text-slate-800">新增跨价态过程通量（m⁻³ s⁻¹）</summary>
          <dl className="mt-2 space-y-1">
            {Object.entries(result.process_fluxes_m3_s).map(([process, flux]) => (
              <div key={process} className="flex flex-wrap justify-between gap-2">
                <dt>{process.replace(/^r491fac:/, '')}</dt>
                <dd className="font-mono">{flux.toExponential(4)}</dd>
              </div>
            ))}
          </dl>
        </details>
      )}
      {mainLines.length > 0 && (
        <div>
          <h4 className="font-semibold text-slate-800">{windowLines ? '当前真空窗口主要谱线' : '300–900 nm 固定波段谱线摘要'}</h4>
          <ul className="mt-1 list-disc pl-5 leading-5">
            {mainLines.map((line) => (
              <li key={line.transition_id}>
                {line.transition_id} · {line.wavelength_nm.toFixed(4)} nm · {line.radiance_W_m2_sr.toExponential(4)} W m⁻² sr⁻¹
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  )
}

export function CRResultQuality({ result, model }: { result: CRResearchResult; model: CRModelInfo | null }) {
  return (
    <div className="space-y-3 text-xs">
      <CRResultStatusStrip result={result} model={model} />
      <CRResultContext result={result} model={model} resultModelMissing={model === null} />
      <div className="grid gap-2 sm:grid-cols-2">
        <MetricCard label="模型标识 / 版本" value={result.model_id} sub={result.model_version} />
        <MetricCard label="数据集 SHA-256" value={`${result.dataset_sha256.slice(0, 20)}…`} sub={`完整值：${result.dataset_sha256}`} />
        <MetricCard label="条件身份" value={result.condition_identity.slice(0, 20)} sub={result.condition_identity} />
        <MetricCard label="观测身份" value={result.observation_identity.slice(0, 20)} sub={result.observation_identity} />
        <MetricCard label="适用域依据" value={CR_STATUS_LABELS[result.applicability_status] ?? result.applicability_status} sub={result.applicability_basis} />
        <MetricCard label="同源截断对照" value={result.truncation_passed === true ? '该工况通过' : result.truncation_passed === false ? '该工况未通过' : '无匹配证据'} sub="仅表示既定模型与判据下的截断比较" />
        <MetricCard label="实验验证" value="未验证" sub="数值求解通过与模型比较不代表实验验证" />
        <MetricCard label="资产解析 / 快照" value={result.asset_resolution_mode} sub={`${result.snapshot_id} · ${result.dataset_schema_version}`} />
      </div>
      {result.license_access && <p><span className="font-medium">许可与访问：</span>{result.license_access}</p>}
      {result.failed_criteria.length > 0 && (
        <p className="rounded border border-amber-200 bg-amber-50 p-2 text-amber-900">未通过判据：{result.failed_criteria.join('、')}</p>
      )}
      {result.observed_truncation_differences && (
        <p>
          <span className="font-medium">模型计算的截断差异：</span>
          {Object.entries(result.observed_truncation_differences).map(([key, value]) => `${key}=${value.toExponential(3)}`).join('、')}
        </p>
      )}
      {result.observed_net_flux_abs_differences_m3_s && (
        <p>
          <span className="font-medium">净通量绝对差（m⁻³ s⁻¹）：</span>
          {Object.entries(result.observed_net_flux_abs_differences_m3_s).map(([key, value]) => `${key}=${value.toExponential(3)}`).join('、')}
        </p>
      )}
      {result.source_versions && Object.keys(result.source_versions).length > 0 && (
        <details className="rounded border border-slate-200 bg-slate-50 p-2">
          <summary className="cursor-pointer font-medium">源数据版本清单</summary>
          <ul className="mt-1 space-y-0.5 font-mono text-[11px]">
            {Object.entries(result.source_versions).map(([key, value]) => <li key={key}>{key}: {value}</li>)}
          </ul>
        </details>
      )}
      {result.warnings.length > 0 && (
        <div>
          <h4 className="font-semibold text-amber-900">运行警告与科学边界</h4>
          <ul className="mt-1 list-disc space-y-1 pl-5 leading-5 text-amber-900">
            {result.warnings.map((warning) => <li key={warning}>{warning}</li>)}
          </ul>
        </div>
      )}
    </div>
  )
}

export function CRResultDiagnostics({ result }: { result: CRResearchResult }) {
  const slab = slabTransfer(result)
  return (
    <div className="space-y-3 text-xs">
      <div className="grid gap-2 sm:grid-cols-3">
        <MetricCard label="稳态矩阵归一化残差" value={result.full_matrix_normalized_residual.toExponential(3)} />
        <MetricCard label="总密度相对误差" value={result.total_density_relative_error.toExponential(3)} />
        {result.instrument_pixel_nm.length > 0
          ? <MetricCard label="饱和像素数" value={String(result.instrument_saturated_pixels)} />
          : <MetricCard label="仪器观测" value="未运行" />}
      </div>
      <div className="rounded border border-slate-200">
        <table className="w-full text-left text-xs">
          <thead className="bg-slate-50 text-slate-500"><tr><th className="px-2 py-1.5">求解验收项</th><th className="px-2 py-1.5">状态</th></tr></thead>
          <tbody className="divide-y divide-slate-100">
            {Object.entries(result.solver_acceptance).map(([key, value]) => (
              <tr key={key}>
                <td className="px-2 py-1.5">{CR_CHECK_LABELS[key] ?? key}</td>
                <td className="px-2 py-1.5">{value === null ? '不适用' : value ? '通过' : '失败'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p>温度求值策略：{
        result.temperature_evaluation === 'mcelroy-tabulated-nodes/1'
          ? 'McElroy 表节点（无离网格插值）'
          : result.temperature_evaluation
      }</p>
      {result.charge_balance && (
        <div
          className={`rounded border p-2 text-[11px] ${
            result.charge_balance.status === 'non_quasineutral_coupled_cr'
              ? 'border-red-200 bg-red-50/70 text-red-950'
              : 'border-slate-200 bg-slate-50 text-slate-800'
          }`}
          data-testid="cr-charge-balance"
        >
          <p className="font-medium">
            电荷平衡与准中性诊断（{result.charge_balance.forward_regime} · {result.charge_balance.status}）
          </p>
          <p className="mt-0.5 font-mono text-[11px]">
            n_i/n_e={result.charge_balance.charge_balance_ratio_ni_over_ne.toExponential(4)} ·
            相对残差={result.charge_balance.charge_neutrality_relative_error.toExponential(3)} ·
            电荷差={result.charge_balance.charge_density_residual_m3.toExponential(3)} m⁻³ ·
            满足({result.charge_balance.quasineutral_rtol})={String(result.charge_balance.quasineutral_satisfied)}
          </p>
          <p className="mt-0.5 text-[10px] opacity-90">{result.charge_balance.note}</p>
        </div>
      )}
      {result.state_constraint && (
        <div className="rounded border border-teal-200 bg-teal-50/60 p-2 text-[11px] text-teal-950" data-testid="cr-state-constraint">
          <p className="font-medium">
            状态约束（外部固定价态={String(result.state_constraint.species_totals_externally_fixed)} ·
            跨价态活跃={String(result.state_constraint.cross_charge_processes_active)}）
          </p>
          <p className="mt-0.5 text-[10px]">{result.state_constraint.constraint_description}</p>
          {(result.state_constraint.excluded_cross_charge_process_count ?? 0) > 0 && (
            <p className="mt-0.5 font-mono text-[10px]">
              已解耦跨价态过程数：{result.state_constraint.excluded_cross_charge_process_count}
            </p>
          )}
        </div>
      )}
      {result.forward?.quantity_semantics && (
        <div className="rounded border border-slate-200 bg-slate-50 p-2 text-[11px]" data-testid="cr-quantity-semantics">
          <p className="font-medium">三层光谱物理量语义</p>
          <p className="mt-0.5 text-[10px] text-slate-700">
            本征体发射系数：{result.forward.quantity_semantics.intrinsic_emissivity_unit}（{result.forward.quantity_semantics.intrinsic_emissivity_basis}） ·
            出射辐亮度：{result.forward.quantity_semantics.emergent_radiance_unit}（{result.forward.quantity_semantics.emergent_radiance_transfer}） ·
            虚拟仪器：{result.forward.quantity_semantics.instrument_observed_unit}（{result.forward.quantity_semantics.instrument_observed_computed ? '已计算' : '未计算'}） ·
            离散谱线表：{result.forward.quantity_semantics.discrete_line_radiance_basis}
          </p>
        </div>
      )}
      {result.forward?.species_summary && (
        <div className="rounded border border-slate-200 p-2 text-[11px]" data-testid="cr-species-summary">
          <p className="mb-1 font-medium">分物种光谱汇总</p>
          <table className="w-full text-left font-mono text-[10px]">
            <thead className="text-slate-600">
              <tr>
                <th className="py-0.5">价态</th>
                <th className="py-0.5">份额</th>
                <th className="py-0.5">窗内线数</th>
                <th className="py-0.5">窗口占比</th>
                <th className="py-0.5">峰位 (nm)</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {Object.values(result.forward.species_summary).map((row) => (
                <tr key={row.species}>
                  <td className="py-0.5">{row.species}</td>
                  <td className="py-0.5">{row.density_fraction.toExponential(2)}</td>
                  <td className="py-0.5">{row.line_count_in_window}/{row.line_count_total}</td>
                  <td className="py-0.5">{row.radiance_share_of_window == null ? '—' : `${(row.radiance_share_of_window * 100).toFixed(2)}%`}</td>
                  <td className="py-0.5">{row.peak_wavelength_nm == null ? '—' : row.peak_wavelength_nm.toFixed(3)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {result.state_conversion && (
        <p className="rounded border border-slate-200 bg-slate-50 p-2 text-[11px]">
          <span className="font-medium">气压换算（{String(result.state_conversion.pressure_eos)}）：</span>
          p={String(result.state_conversion.pressure_Pa)} Pa，Tg={String(result.state_conversion.gas_temperature_K)} K →
          n_Ar={Number(result.state_conversion.resolved_total_ar_m3).toExponential(4)} m⁻³
        </p>
      )}
      {result.forward?.broadening_summary && (
        <p className="rounded border border-slate-200 bg-slate-50 p-2 text-[11px]">
          <span className="font-medium">本征线型（physical_voigt_v1）：</span>
          Tg={String(result.forward.broadening_summary.gas_temperature_K)} K ·
          自然线宽={String(result.forward.broadening_summary.natural_width_model)} ·
          斯塔克={String(result.forward.broadening_summary.stark_model_tag)}
        </p>
      )}
      {result.boundary_diagnostics && (
        <div className="rounded border border-amber-200 bg-amber-50/60 p-2 text-[11px]" data-testid="cr-boundary-diagnostics">
          <p className="font-medium text-amber-950">DCMS 开放边界诊断（simulation_assumption_only）</p>
          <p className="mt-1 font-mono text-[11px] leading-5 text-slate-800">
            模式={String(result.boundary_diagnostics.ion_loss_mode)} ·
            ν(Ar II)={Number(result.boundary_diagnostics.ion_wall_loss_ar2_s).toExponential(3)} s⁻¹ ·
            ν(Ar III)={Number(result.boundary_diagnostics.ion_wall_loss_ar3_s).toExponential(3)} s⁻¹ ·
            n_i/n_e={Number(result.boundary_diagnostics.charge_balance_ratio_ni_over_ne).toFixed(4)}
          </p>
          <p className="font-mono text-[11px] leading-5 text-slate-800">
            陷获={String(result.boundary_diagnostics.escape_factor_mode)} ·
            迭代={String(result.boundary_diagnostics.trapping_iterations)} ·
            收敛={String(result.boundary_diagnostics.trapping_converged)} ·
            β(1s4)={Number(result.boundary_diagnostics.effective_beta_1s4).toFixed(4)} ·
            β(1s2)={Number(result.boundary_diagnostics.effective_beta_1s2).toFixed(4)} ·
            陷获跃迁={String(result.boundary_diagnostics.trapped_transition_count)}
          </p>
          {result.boundary_diagnostics.hot_electron_fraction != null && (
            <p className="font-mono text-[11px] leading-5 text-slate-800">
              双麦克斯韦：f_hot={String(result.boundary_diagnostics.hot_electron_fraction)} ·
              Te,hot={String(result.boundary_diagnostics.hot_electron_temperature_eV)} eV ·
              Te,Bohm,eff={Number(result.boundary_diagnostics.effective_bohm_te_eV).toFixed(4)} eV
            </p>
          )}
        </div>
      )}
      {result.forward?.transfer_summary && (
        <div className="space-y-1.5 rounded border border-amber-200 bg-amber-50/60 p-2 text-[11px]" data-testid="cr-transfer-summary">
          <p className="font-medium text-amber-950">
            自吸收传输摘要（{String(result.forward.transfer_summary.transfer_mode)}，simulation_assumption_only）
          </p>
          {slab === 'uniform_slab_grid_v1' && (
            <p>出射谱按整条波长网格传输，逐线辐亮度和棒谱采用光学薄口径。</p>
          )}
          <p className="font-mono text-[11px] text-slate-800">
            max τ0={Number(result.forward.transfer_summary.max_line_center_optical_depth).toFixed(4)} ·
            光学厚线(&gt;0.1)={String(result.forward.transfer_summary.optically_thick_line_count)} ·
            反转钳制={String(result.forward.transfer_summary.inverted_line_count)}
          </p>
          {result.forward.transfer_summary.key_line_transmission != null && (
            <table className="w-full text-left font-mono text-[10px]">
              <thead className="text-slate-600">
                <tr><th className="py-0.5">关键线</th><th className="py-0.5">τ0</th><th className="py-0.5">透射率 T</th></tr>
              </thead>
              <tbody className="divide-y divide-amber-200/60">
                {Object.entries(
                  result.forward.transfer_summary.key_line_transmission as Record<string, Record<string, number>>,
                ).map(([name, info]) => (
                  <tr key={name}>
                    <td className="py-0.5">{name}</td>
                    <td className="py-0.5">{Number(info.tau0).toExponential(3)}</td>
                    <td className="py-0.5">{Number(info.transmission).toFixed(5)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      )}
      <p>真空波长窗口：{result.input.min_nm ?? '—'}–{result.input.max_nm ?? '—'} nm · 光程 {result.input.los_m ?? '—'} m</p>
      {result.forward && (
        <p>{slab ? '出射窗口积分' : '窗口积分辐亮度'} {(slab === 'uniform_slab_grid_v1'
          ? result.forward.sampled_window_radiance_W_m2_sr
          : result.forward.analytic_window_radiance_W_m2_sr).toExponential(4)} W·m⁻²·sr⁻¹ ·
          {slab === 'uniform_slab_grid_v1' ? '窗外光学薄线辐亮度' : slab ? '窗外孤立线出射辐亮度' : '窗外辐亮度'}{' '}
          {result.forward.out_of_window_line_radiance_W_m2_sr.toExponential(4)} W·m⁻²·sr⁻¹</p>
      )}
      {result.timings_s && Object.keys(result.timings_s).length > 0 && (
        <details className="rounded border border-slate-200 bg-slate-50 p-2">
          <summary className="cursor-pointer font-medium">计算耗时明细</summary>
          <ul className="mt-1 font-mono text-[11px]">
            {Object.entries(result.timings_s).map(([key, value]) => <li key={key}>{key}: {value.toFixed(4)} s</li>)}
          </ul>
        </details>
      )}
    </div>
  )
}
