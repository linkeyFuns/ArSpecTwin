import { SpectrumChart, type SpectrumSeries } from '../../components/spectrum/SpectrumChart.tsx'
import { CompositionInventorySummary } from '../../components/shared/CompositionInventorySummary.tsx'
import { InfoBadge, MetricCard } from '../../components/shared/StatusBanner.tsx'
import type { SourceSynthesisResult } from '../../types/scientific-model.ts'
import { formatFixed, formatSci, shortDigest } from '../../utils/format.ts'

const SPECIES_COLORS = ['#184b54', '#c2410c', '#4f46e5', '#0f766e']

export function SourceResultView({
  result,
  onOpenVirtualExperiments,
}: {
  result: SourceSynthesisResult
  onOpenVirtualExperiments: () => void
}) {
  const curves = result.spectrum
  const series: SpectrumSeries[] = [
    { name: '出射源谱 (emergent)', data: curves.emergent_W_m2_sr_nm, color: '#184b54' },
  ]
  const diffIntrinsic = curves.intrinsic_W_m2_sr_nm.some(
    (v, idx) => Math.abs(v - (curves.emergent_W_m2_sr_nm[idx] ?? 0)) > 1e-12 * Math.max(v, 1),
  )
  if (diffIntrinsic) {
    series.push({
      name: '光学薄本征谱 (intrinsic)',
      data: curves.intrinsic_W_m2_sr_nm,
      color: '#64748b',
      dash: '4 3',
    })
  }
  const speciesEntries = Object.entries(curves.species_W_m2_sr_nm ?? {})
  speciesEntries.forEach(([name, values], idx) => {
    series.push({
      name: `分物种：${name}`,
      data: values,
      color: SPECIES_COLORS[(idx + 1) % SPECIES_COLORS.length],
      dash: '3 2',
    })
  })

  const totalLines = Object.values(result.line_counts).reduce((acc, v) => acc + v, 0)
  const missingPhysics = result.missing_physics ?? []
  const resolved = result.resolved_scientific_spec as unknown as {
    species_catalog?: {
      catalog_id?: string
      sources?: Array<Record<string, unknown>>
      explicit_limitations?: string[]
    }
  } | null | undefined
  const catalog = resolved?.species_catalog

  return (
    <div className="workbench-card space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-sm font-semibold text-slate-900">物理源谱结果（仪器无关）</h2>
          <p className="mt-0.5 text-xs text-slate-600">{result.scientific_scope}</p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <InfoBadge tone={result.evidence_level === 'E3' ? 'warn' : 'ok'}>
            证据等级 {result.evidence_level}
          </InfoBadge>
          <InfoBadge tone={result.review_status === 'unreviewed' ? 'warn' : 'ok'}>
            {result.review_status === 'unreviewed' ? '未审核模型 (unreviewed)' : '模拟假设 / 给定布居 (simulation_assumption_only)'}
          </InfoBadge>
          <InfoBadge>experimental_validation=false</InfoBadge>
          <InfoBadge>{result.wavelength_medium === 'air' ? '空气波长 (AIR)' : '真空波长 (VACUUM)'}</InfoBadge>
          <button
            type="button"
            onClick={onOpenVirtualExperiments}
            className="workbench-secondary text-xs"
          >
            前往虚拟实验观测 →
          </button>
        </div>
      </div>

      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <MetricCard
          label="缓存身份 (physics_cache_id)"
          value={result.physics_cache_id}
          sub={result.run_id ? `归档运行 ${result.run_id}` : '会话内存缓存'}
        />
        <MetricCard
          label="源谱摘要 (spectrum_sha256)"
          value={shortDigest(result.spectrum_sha256)}
          sub={`采样点 ${curves.full_point_count}`}
        />
        <MetricCard
          label="有效跃迁谱线数"
          value={String(totalLines)}
          sub={Object.entries(result.line_counts).map(([k, v]) => `${k}: ${v}`).join(' · ') || '多物种叠加'}
        />
        <MetricCard
          label="光子能量约定"
          value={result.photon_energy_convention ?? '—'}
          sub={result.coupling_regime ?? '单模型计算'}
        />
      </div>

      {(result.charge_residual_m3 != null || missingPhysics.length > 0 || catalog) && (
        <div className="rounded-md border border-slate-200 bg-slate-50/70 p-3.5 text-xs">
          <h3 className="font-semibold text-slate-800">来源、审查状态与科学适用边界（只读）</h3>
          <div className="mt-2 grid gap-2 sm:grid-cols-2 lg:grid-cols-4">
            <div>
              <span className="text-slate-500">证据等级：</span>
              <span className="font-mono">{result.evidence_level}</span>
            </div>
            <div>
              <span className="text-slate-500">净电荷残差：</span>
              <span className="font-mono">
                {result.charge_residual_m3 == null ? '—' : `${formatSci(result.charge_residual_m3)} m⁻³`}
              </span>
            </div>
            <div>
              <span className="text-slate-500">目录 ID：</span>
              <span className="font-mono">{catalog?.catalog_id ?? '—'}</span>
            </div>
            <div>
              <span className="text-slate-500">实验验证：</span>
              <span className="font-mono">false（不宣称 E4–E6）</span>
            </div>
          </div>
          {catalog && (catalog.sources?.length ?? 0) > 0 && (
            <div className="mt-3">
              <div className="font-medium text-slate-700">物种目录来源与审查状态</div>
              <ul className="mt-1 space-y-1 font-mono text-[11px] text-slate-700">
                {(catalog.sources ?? []).map((source, idx) => (
                  <li key={`${String(source.source_id ?? 'source')}-${idx}`}>
                    {String(source.source_id ?? '—')} v{String(source.source_version ?? '—')} · 审查：
                    {String(source.scientific_review_status ?? 'unknown')} · 许可：
                    {String(source.license_status ?? 'unknown')} · 适用域：
                    {String(source.applicability ?? '—')}
                  </li>
                ))}
              </ul>
            </div>
          )}
          {catalog?.explicit_limitations && catalog.explicit_limitations.length > 0 && (
            <div className="mt-2">
              <span className="font-medium text-slate-700">目录显式限制：</span>
              <span className="text-slate-600">{catalog.explicit_limitations.join('；')}</span>
            </div>
          )}
          {missingPhysics.length > 0 && (
            <div className="mt-2">
              <span className="font-medium text-slate-700">缺失/限制声明：</span>
              <ul className="mt-1 list-disc space-y-0.5 pl-5 text-slate-700">
                {missingPhysics.map((item) => <li key={item}>{item}</li>)}
              </ul>
            </div>
          )}
        </div>
      )}

      <SpectrumChart
        x={curves.wavelength_nm}
        series={series}
        xLabel={`波长 / nm（${result.wavelength_medium === 'air' ? '空气' : '真空'}）`}
        yLabel="光谱辐射亮度 / W·m⁻²·sr⁻¹·nm⁻¹"
        physicalXAxis
      />

      {result.broadband_summary && (
        <div className="rounded-md border border-slate-200 bg-slate-50/70 p-3.5 text-xs">
          <h3 className="font-semibold text-slate-800">宽波段物理展宽、自吸收与连续谱摘要</h3>
          <div className="mt-2 grid gap-2 sm:grid-cols-3 lg:grid-cols-6">
            <div><span className="text-slate-500">最大自然半宽：</span><span className="font-mono">{formatSci(result.broadband_summary.max_natural_hwhm_pm)} pm</span></div>
            <div><span className="text-slate-500">最大 vdW 半宽：</span><span className="font-mono">{formatSci(result.broadband_summary.max_vdw_hwhm_pm)} pm</span></div>
            <div><span className="text-slate-500">最大斯塔克半宽：</span><span className="font-mono">{formatSci(result.broadband_summary.max_stark_hwhm_pm)} pm</span></div>
            <div><span className="text-slate-500">最大光学厚度 τ₀：</span><span className="font-mono">{formatSci(result.broadband_summary.max_line_center_optical_depth)}</span></div>
            <div><span className="text-slate-500">透射比：</span><span className="font-mono">{formatFixed(result.broadband_summary.transmission_ratio, 4)}</span></div>
            <div><span className="text-slate-500">连续谱总辐射：</span><span className="font-mono">{formatSci(result.broadband_summary.continuum_total_W_m2_sr)} W/(m²·sr)</span></div>
          </div>
        </div>
      )}

      <CompositionInventorySummary inventory={result.composition_inventory} />

      {result.kinetics_diagnostics && (
        <div className="rounded-md border border-slate-200 bg-slate-50/70 p-3.5 text-xs">
          <h3 className="font-semibold text-slate-800">
            15 态动力学求解诊断（{result.kinetics_diagnostics.model}）
          </h3>
          <div className="mt-2 grid gap-2 sm:grid-cols-4">
            <div><span className="text-slate-500">状态数：</span><span className="font-mono">{result.kinetics_diagnostics.state_count}</span></div>
            <div><span className="text-slate-500">列守恒误差：</span><span className="font-mono">{formatSci(result.kinetics_diagnostics.column_conservation_error)} s⁻¹</span></div>
            <div><span className="text-slate-500">相对残差：</span><span className="font-mono">{formatSci(result.kinetics_diagnostics.relative_residual)}</span></div>
            <div><span className="text-slate-500">矩阵条件数：</span><span className="font-mono">{formatSci(result.kinetics_diagnostics.condition_number)}</span></div>
          </div>
        </div>
      )}

      {result.transient_source && (
        <div className="rounded-md border border-slate-200 bg-slate-50/70 p-3.5 text-xs">
          <h3 className="font-semibold text-slate-800">
            瞬态刚性 CR 演化摘要（{result.transient_source.method}）
          </h3>
          <div className="mt-2 grid gap-2 sm:grid-cols-4">
            <div><span className="text-slate-500">轨迹摘要：</span><span className="font-mono">{shortDigest(result.transient_source.trajectory_sha256)}</span></div>
            <div><span className="text-slate-500">快照时刻：</span><span className="font-mono">{(result.transient_source.spectrum_time_s * 1e6).toFixed(1)} μs</span></div>
            <div><span className="text-slate-500">时间点数：</span><span className="font-mono">{result.transient_source.time_s.length}</span></div>
            <div><span className="text-slate-500">峰值 T_e / n_e：</span><span className="font-mono">{Math.max(...result.transient_source.electron_temperature_eV).toFixed(2)} eV / {formatSci(Math.max(...result.transient_source.electron_density_m3))}</span></div>
          </div>
        </div>
      )}

      {result.five_part_identity && (
        <details className="rounded-md border border-slate-200 p-3 text-xs text-slate-600">
          <summary className="cursor-pointer font-medium text-slate-800">
            五段式科学运行身份与波段账本（FivePartRunIdentity & SpectralDomainLedger）
          </summary>
          <dl className="mt-2 grid gap-1.5 font-mono text-[11px] sm:grid-cols-2">
            <div>状态空间：{shortDigest(result.five_part_identity.state_space_sha256)}</div>
            <div>动力学态：{shortDigest(result.five_part_identity.kinetics_state_sha256)}</div>
            <div>辐射模型：{shortDigest(result.five_part_identity.radiation_model_sha256)}</div>
            <div>数值表示：{shortDigest(result.five_part_identity.numerical_representation_sha256)}</div>
            {result.domain_ledger && (
              <>
                <div>请求波段：{result.domain_ledger.requested_output_nm.join(' – ')} nm</div>
                <div>积分波段：{result.domain_ledger.physical_integration_nm.map((v) => v.toFixed(2)).join(' – ')} nm</div>
              </>
            )}
          </dl>
        </details>
      )}

      {result.artifacts && Object.keys(result.artifacts).length > 0 && (
        <div className="flex flex-wrap items-center gap-3 text-xs">
          <span className="font-medium text-slate-700">归档下载：</span>
          {Object.entries(result.artifacts).map(([name, url]) => (
            <a key={name} href={url} download className="font-mono text-[#184b54] underline">
              {name}
            </a>
          ))}
        </div>
      )}
    </div>
  )
}
