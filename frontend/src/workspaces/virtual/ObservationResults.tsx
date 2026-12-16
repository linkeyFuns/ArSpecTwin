import { useState } from 'react'
import { SpectrumChart } from '../../components/SpectrumChart'
import type { ObservationResult, TimeResolvedCounts } from '../../types/instrument'
import type { SourceResult, TransientSource } from '../../types/simulation'
import { cardCls, fieldCls } from './styles'

interface ObservationResultsProps {
  physicsResult: SourceResult | null
  visibleObservation: ObservationResult | null
  physicsIsCurrent: boolean
  showArtifacts: boolean
}

export function ObservationResults({
  physicsResult, visibleObservation, physicsIsCurrent, showArtifacts,
}: ObservationResultsProps) {
  const curves = visibleObservation?.spectrum ?? physicsResult?.spectrum ?? null
  const transientResult = physicsResult?.transient_source ?? null
  const timeResolved = visibleObservation?.time_resolved_counts ?? null
  const gateMean = visibleObservation?.gate_mean_spectrum ?? null
  const iccdReadout = visibleObservation?.iccd_readout ?? null
  const mixedModel = physicsResult?.n2_coupling_model

  return (
    <>
      {visibleObservation && (
        <section className={cardCls}>
          <div className="mb-2 flex flex-wrap items-center gap-2 text-xs">
            <span className="rounded bg-slate-900 px-2 py-0.5 font-medium text-white">
              能力等级：{visibleObservation.capability_level}
            </span>
            <span
              className={`rounded px-2 py-0.5 font-medium ${
                visibleObservation.kinetics_recomputed
                  ? 'bg-amber-100 text-amber-800'
                  : 'bg-emerald-100 text-emerald-800'
              }`}
            >
              {visibleObservation.kinetics_recomputed ? '已重算物理源谱' : '复用已有物理源谱（未重算动力学）'}
            </span>
            <span className="rounded bg-slate-100 px-2 py-0.5 text-slate-700">
              calibrated_absolute_counts={String(visibleObservation.calibrated_absolute_counts)}
            </span>
            <span className="rounded bg-slate-100 px-2 py-0.5 font-mono text-[11px] text-slate-600">
              spectrum={visibleObservation.spectrum_sha256.slice(0, 19)}…
            </span>
          </div>
          <p className="text-xs text-slate-600">{visibleObservation.scientific_scope}</p>
          {!physicsIsCurrent && (
            <p className="text-xs text-amber-800">下方观测对应上次物理输入。</p>
          )}
          {visibleObservation.applicability_notes?.map((message) => (
            <p key={message} className="text-xs text-amber-800">{message}</p>
          ))}
          {visibleObservation.degradation_reasons.length > 0 && (
            <div className="mt-2 rounded bg-amber-50 px-2.5 py-1.5 text-xs text-amber-900">
              参数缺失/降级说明：{visibleObservation.degradation_reasons.join('；')}
            </div>
          )}
        </section>
      )}

      {curves && (
        <section className={cardCls}>
          <h3 className="mb-2 text-sm font-semibold text-slate-900">
            {transientResult ? `源谱快照，t = ${(transientResult.spectrum_time_s * 1e6).toPrecision(4)} µs` : '物理本征谱与出射谱'}
            {' '}（W m⁻² sr⁻¹ nm⁻¹，完整点数 {curves.full_point_count}）
          </h3>
          {mixedModel && (
            <p className="mb-2 text-xs text-slate-700">
              独立布居叠加 · {mixedModel === 'exact_3pi_intermediate_coupling_matrix'
                ? 'N₂ 三重态精细结构参考谱' : 'N₂ Hund case (b) 自旋求和'}
            </p>
          )}
          <SpectrumChart
            x={curves.wavelength_nm}
            physicalXAxis
            showLegend
            series={[
              { name: '本征谱', data: curves.intrinsic_W_m2_sr_nm, color: '#94a3b8' },
              { name: '出射谱', data: curves.emergent_W_m2_sr_nm, color: '#2563eb' },
              ...Object.entries(curves.species_W_m2_sr_nm ?? {}).map(([name, data], i) => ({
                name, data, color: i === 0 ? '#A75425' : '#275D7F', dash: i === 0 ? '6 3' : '2 3',
              })),
              ...(curves.convolved_W_m2_sr_nm
                ? [{ name: '仪器线型作用后', data: curves.convolved_W_m2_sr_nm, color: '#dc2626' }]
                : []),
            ]}
          />
        </section>
      )}

      {transientResult && <TransientPopulationView source={transientResult} />}

      {gateMean && (
        <section className={cardCls}>
          <h3 className="mb-2 text-sm font-semibold text-slate-900">ICCD 门内平均谱（W m⁻² sr⁻¹ nm⁻¹）</h3>
          <SpectrumChart x={gateMean.wavelength_nm} physicalXAxis showLegend series={[
            { name: '门内平均出射谱', data: gateMean.emergent_W_m2_sr_nm, color: '#2563eb' },
            ...(gateMean.convolved_W_m2_sr_nm
              ? [{ name: '仪器线型作用后', data: gateMean.convolved_W_m2_sr_nm, color: '#A75425', dash: '6 3' }]
              : []),
          ]} />
        </section>
      )}

      {visibleObservation && timeResolved && (
        <TimeBinView key={visibleObservation.config_sha256} axis={visibleObservation.observation_axis_nm}
          totals={visibleObservation.expected_observation} counts={timeResolved} />
      )}

      {physicsResult?.missing_physics?.length ? (
        <details className={cardCls}>
          <summary className="text-sm font-medium text-slate-900">模型未覆盖的物理过程</summary>
          <ul className="mt-2 list-disc pl-5 text-xs text-slate-700">
            {physicsResult.missing_physics.map((name) => <li key={name}>{name}</li>)}
          </ul>
        </details>
      ) : null}

      {visibleObservation && (
        <div className="grid gap-4 lg:grid-cols-2">
          <section className={cardCls}>
            <h3 className="mb-2 text-sm font-semibold text-slate-900">
              {iccdReadout ? 'ICCD 增益后线性期望（计数）' : `虚拟观测输出（${visibleObservation.observation_unit}）`}
            </h3>
            <SpectrumChart
              x={visibleObservation.observation_axis_nm}
              physicalXAxis
              series={[
                { name: '期望观测', data: visibleObservation.expected_observation, color: '#0f766e' },
                ...(!iccdReadout && visibleObservation.sampled_observation
                  ? [
                      {
                        name: '随机噪声采样',
                        data: visibleObservation.sampled_observation,
                        color: '#ea580c',
                      },
                    ]
                  : []),
              ]}
            />
            {iccdReadout && (
              <div className="mt-4 space-y-2">
                <p className="text-xs text-slate-700">
                  达到满阱的期望通道数 {iccdReadout.expected_full_well_mask.filter(Boolean).length}
                  {iccdReadout.sampled_saturated_mask && (
                    <>，抽样饱和通道数 {iccdReadout.sampled_saturated_mask.filter(Boolean).length}</>
                  )}
                </p>
                {visibleObservation.sampled_observation && (
                  <>
                    <h4 className="text-sm font-semibold text-slate-900">ICCD ADC 量化读数（按满阱标尺换算为计数）</h4>
                    <SpectrumChart x={visibleObservation.observation_axis_nm} physicalXAxis series={[
                      { name: 'ADC 读数', data: visibleObservation.sampled_observation, color: '#A75425' },
                    ]} />
                  </>
                )}
              </div>
            )}
          </section>

          <section className={cardCls}>
            <h3 className="mb-2 text-sm font-semibold text-slate-900">参数来源与溯源审计</h3>
            <div className="max-h-80 overflow-y-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-slate-200 text-slate-500">
                    <th className="py-1 pr-2">参数</th>
                    <th className="py-1">来源类型</th>
                    <th className="py-1">本次用途</th>
                  </tr>
                </thead>
                <tbody>
                  {Object.entries(visibleObservation.provenance_summary).map(([key, src]) => (
                    <tr key={key} className="border-b border-slate-100">
                      <td className="py-1 pr-2 font-mono text-slate-800">{key}</td>
                      <td className="py-1">
                        <span
                          className={`rounded px-1.5 py-0.5 text-[11px] ${
                            src === 'unknown'
                              ? 'bg-amber-100 text-amber-800'
                              : src === 'physics_estimated'
                                ? 'bg-indigo-100 text-indigo-800'
                                : src === 'measured' || src === 'calibrated'
                                  ? 'bg-emerald-100 text-emerald-800'
                                  : 'bg-slate-100 text-slate-700'
                          }`}
                        >
                          {src}
                        </span>
                      </td>
                      <td className="py-1">{{
                        operator: '参与计算', identity_only: '配置身份', inactive: '本次未使用',
                      }[visibleObservation.parameter_roles?.[key] ?? 'inactive'] ?? '—'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        </div>
      )}
      {showArtifacts && visibleObservation?.run_id && (
        <section className={cardCls}>
          <h3 className="text-sm font-semibold text-slate-900">科研产物 · {visibleObservation.run_id}</h3>
          <ul className="mt-2 flex flex-wrap gap-4 text-sm">
            {Object.entries(visibleObservation.artifacts ?? {}).map(([name, url]) => (
              <li key={name}><a href={url} className="text-blue-800 underline" download>{name}</a></li>
            ))}
          </ul>
        </section>
      )}
    </>
  )
}

function TransientPopulationView({ source }: { source: TransientSource }) {
  const states = Object.keys(source.population_by_state_m3)
  const [selected, setSelected] = useState(states.find((name) => name !== 'ar-i-ground') ?? states[0])
  const state = source.population_by_state_m3[selected] ? selected : states[0]
  return (
    <section className={cardCls}>
      <h3 className="mb-2 text-sm font-semibold text-slate-900">瞬态 Ar I 能级布居（m⁻³，{source.method}）</h3>
      <label className="mb-2 block max-w-sm text-xs text-slate-700">
        能级
        <select className={fieldCls} value={state} onChange={(e) => setSelected(e.target.value)}>
          {states.map((name) => <option key={name} value={name}>{source.state_labels[name] ?? name}</option>)}
        </select>
      </label>
      <SpectrumChart x={source.time_s.map((value) => value * 1e6)} xLabel="时间 / µs"
        physicalXAxis series={[{ name: source.state_labels[state] ?? state,
          data: source.population_by_state_m3[state], color: '#275D7F' }]} />
    </section>
  )
}

function TimeBinView({ axis, totals, counts }: { axis: number[]; totals: number[]; counts: TimeResolvedCounts }) {
  const [index, setIndex] = useState(() => totals.reduce((best, value, i) => value > totals[best] ? i : best, 0))
  const sampled = counts.sampled_counts_by_wavelength_and_bin?.[index]
  return (
    <section className={cardCls}>
      <h3 className="mb-2 text-sm font-semibold text-slate-900">PMT/MCS 原生时间箱计数</h3>
      <label className="mb-2 block max-w-sm text-xs text-slate-700">
        扫描设定波长 / nm
        <select className={fieldCls} value={index} onChange={(e) => setIndex(Number(e.target.value))}>
          {axis.map((value, i) => <option key={value} value={i}>{value.toPrecision(8)}</option>)}
        </select>
      </label>
      <p className="mb-2 text-xs text-slate-600">
        触发延迟 {(counts.trigger_delay_s * 1e6).toPrecision(4)} µs，抖动标准差 {(counts.trigger_jitter_std_s * 1e6).toPrecision(4)} µs
      </p>
      <SpectrumChart x={counts.time_bin_centers_s.map((value) => value * 1e6)} xLabel="时间箱中心 / µs"
        physicalXAxis showLegend series={[
          { name: '期望计数', data: counts.expected_counts_by_wavelength_and_bin[index], color: '#275D7F' },
          ...(sampled ? [{ name: '随机采样计数', data: sampled, color: '#A75425', dash: '6 3' }] : []),
        ]} />
    </section>
  )
}
