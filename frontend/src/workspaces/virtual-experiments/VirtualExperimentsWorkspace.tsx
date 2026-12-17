import { useState } from 'react'
import type { ApiRequest } from '../../api/generated/api.generated.ts'
import { simulationApi } from '../../api/services/simulation.ts'
import { useWorkbench } from '../../hooks/useWorkbench.ts'
import { ScanHeatmap } from '../../components/charts/ScanHeatmap.tsx'
import { Field, NumberInput, SelectInput } from '../../components/forms/Field.tsx'
import { ErrorAlert, InfoBadge, MetricCard } from '../../components/shared/StatusBanner.tsx'
import { SpectrumChart } from '../../components/spectrum/SpectrumChart.tsx'
import type { TrackedParameter, VirtualInstrumentConfig } from '../../types/instrument.ts'
import { parseNumberSeries, shortDigest } from '../../utils/format.ts'
import { DiagnosticsForm } from '../analysis/DiagnosticsForm.tsx'
import { DiagnosticsResults } from '../analysis/DiagnosticsResults.tsx'
import { useDiagnosticsStudy } from '../analysis/useDiagnosticsStudy.ts'

type ExperimentTab = 'observe' | 'sweep' | 'design'
type SweepParam = ApiRequest<'POST /api/scene-lab/virtual/sweep'>['parameter']

const SWEEP_PARAM_OPTIONS: ReadonlyArray<{ value: SweepParam; label: string }> = [
  { value: 'excitation_temperature_eV', label: 'Ar 激发温度 T_exc (eV)' },
  { value: 'gas_temperature_K', label: '气体温度 T_g (K)' },
  { value: 'ar_ii_to_ar_i_upper_column_ratio', label: 'Ar II / Ar I 上态柱密度比' },
  { value: 'ar_ii_to_ar_i_density_ratio', label: 'Ar II / Ar I 密度比' },
  { value: 'n2_rotational_temperature_K', label: 'N₂ 转动温度 T_rot (K)' },
  { value: 'electron_temperature_eV', label: '电子温度 T_e (eV)' },
  { value: 'electron_density_m3', label: '电子密度 n_e (m⁻³)' },
]

function withTrackedValue(
  param: TrackedParameter | undefined,
  value: number,
  unit: string,
): TrackedParameter {
  return {
    unit,
    source: 'user_defined',
    is_assumption: true,
    reviewed: false,
    ...(param ?? {}),
    value,
    ...(param?.source === 'unknown' ? { source: 'user_defined' as const } : {}),
  }
}

export function VirtualExperimentsWorkspace({
  onOpenSimulation,
}: {
  onOpenSimulation: () => void
}) {
  const [tab, setTab] = useState<ExperimentTab>('observe')
  const { state, controller } = useWorkbench()
  const { scientificModel, instrument, observation } = state
  const designStudy = useDiagnosticsStudy('design')

  // Path B optics inputs
  const [groovesMm, setGroovesMm] = useState(1200)
  const [focalM, setFocalM] = useState(0.5)
  const [fNumber, setFNumber] = useState(6.5)
  const [entSlitUm, setEntSlitUm] = useState(50)
  const [opticsSummary, setOpticsSummary] = useState<string | null>(null)
  const [opticsError, setOpticsError] = useState<string | null>(null)

  // Save custom instrument config ID
  const [saveConfigId, setSaveConfigId] = useState('custom-instrument-v092')

  // Sweep inputs
  const [sweepParam, setSweepParam] = useState<SweepParam>('excitation_temperature_eV')
  const [sweepValuesText, setSweepValuesText] = useState('0.8, 1.0, 1.2')
  const [sweepSave, setSweepSave] = useState(false)
  const [extraSweepPresetIds, setExtraSweepPresetIds] = useState<string[]>([])

  const spec = scientificModel.spec
  const activeCfg = instrument.activeConfig
  const capability = scientificModel.capabilities.find((c) => c.preset_id === spec?.preset_id)
  const compatiblePresets = instrument.builtinPresets.filter(
    (p) => !capability || capability.supported_instrument_kinds.includes(p.kind),
  )

  const windowOrMediumMismatch =
    instrument.enabled &&
    spec !== null &&
    activeCfg !== null &&
    (activeCfg.band_min_nm < spec.spectral_representation.source_min_nm ||
      activeCfg.band_max_nm > spec.spectral_representation.source_max_nm ||
      (activeCfg.wavelength_medium ?? 'vacuum') !==
        (spec.spectral_representation.wavelength_medium ?? 'vacuum'))

  const updateCfg = (patch: Partial<VirtualInstrumentConfig>) => {
    if (!activeCfg) return
    controller.updateInstrumentConfig({ ...activeCfg, ...patch })
  }

  const deriveOptics = async () => {
    if (!spec) return
    setOpticsError(null)
    try {
      const derived = await simulationApi.deriveOpticsForSource({
        source_min_nm: spec.spectral_representation.source_min_nm,
        source_max_nm: spec.spectral_representation.source_max_nm,
        geometry: {
          groove_density_lines_per_mm: groovesMm,
          diffraction_order: 1,
          focal_length_m: focalM,
          f_number: fNumber,
          entrance_slit_um: entSlitUm,
        },
      })
      const rld = derived.reciprocal_linear_dispersion_nm_per_mm.value
      const bandpass = derived.slit_bandpass_nm.value
      setOpticsSummary(
        `衍射角 ${derived.diffraction_angle_deg.toFixed(2)}° · 倒线色散 ${rld !== null && rld !== undefined ? rld.toFixed(3) : '—'} nm/mm · 狭缝带通 FWHM ${bandpass !== null && bandpass !== undefined ? bandpass.toFixed(4) : '—'} nm`,
      )
      if (activeCfg && activeCfg.ilsf_fwhm_nm && typeof bandpass === 'number') {
        controller.updateInstrumentConfig({
          ...activeCfg,
          ilsf_fwhm_nm: {
            ...activeCfg.ilsf_fwhm_nm,
            value: Number(bandpass.toFixed(4)),
            source: 'physics_estimated',
          },
        })
      }
    } catch (err) {
      setOpticsError(err instanceof Error ? err.message : String(err))
    }
  }

  const toggleExtraSweepPreset = (configId: string) => {
    setExtraSweepPresetIds((prev) =>
      prev.includes(configId) ? prev.filter((id) => id !== configId) : [...prev, configId],
    )
  }

  const runSweep = async () => {
    if (!spec || !activeCfg) return
    const values = parseNumberSeries(sweepValuesText)
    const extras = compatiblePresets
      .filter((p) => extraSweepPresetIds.includes(p.config_id) && p.config_id !== activeCfg.config_id)
      .map((p) => ({
        ...p,
        wavelength_medium: spec.spectral_representation.wavelength_medium ?? 'vacuum',
        band_min_nm: activeCfg.band_min_nm,
        band_max_nm: activeCfg.band_max_nm,
      }))
    await controller.runParameterSweep({
      scientific_spec: spec,
      parameter: sweepParam,
      values,
      instruments: [activeCfg, ...extras],
      save_artifacts: sweepSave,
    })
  }

  return (
    <div className="space-y-5">
      <nav aria-label="虚拟实验任务" className="flex flex-wrap gap-2">
        {[
          { id: 'observe' as const, label: '虚拟仪器观测' },
          { id: 'sweep' as const, label: '双轴参数扫描' },
          { id: 'design' as const, label: '虚拟实验设计' },
        ].map((item) => (
          <button
            key={item.id}
            type="button"
            aria-pressed={tab === item.id}
            onClick={() => setTab(item.id)}
            className="workbench-task"
          >
            {item.label}
          </button>
        ))}
      </nav>

      {/* Shared source cache status banner */}
      <div className="workbench-card flex flex-wrap items-center justify-between gap-2 text-xs">
        <div className="flex flex-wrap items-center gap-2">
          <span className="font-medium text-slate-700">当前共享物理源谱：</span>
          {scientificModel.sourceResult ? (
            <>
              <InfoBadge tone="ok">缓存命中 · {scientificModel.sourceResult.physics_cache_id}</InfoBadge>
              <span className="text-slate-600">
                切换仪器参数不会触发物理动力学重算（kinetics_recomputed = false）
              </span>
            </>
          ) : (
            <InfoBadge tone="warn">尚未合成缓存（观测时将按当前 ScientificModelSpec 自动合成）</InfoBadge>
          )}
        </div>
        <button type="button" onClick={onOpenSimulation} className="workbench-secondary text-xs">
          ← 返回调整物理源谱
        </button>
      </div>

      {instrument.syncNotice && (
        <div className="rounded-md border border-sky-200 bg-sky-50 px-3.5 py-2 text-xs text-sky-900">
          {instrument.syncNotice}
        </div>
      )}

      {windowOrMediumMismatch && spec && activeCfg && (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-amber-200 bg-amber-50 px-3.5 py-2 text-xs text-amber-900">
          <span>
            仪器观测窗口 [{activeCfg.band_min_nm.toFixed(2)}, {activeCfg.band_max_nm.toFixed(2)}] nm（{activeCfg.wavelength_medium ?? 'vacuum'}）超出或偏离当前源谱窗口 [{spec.spectral_representation.source_min_nm}, {spec.spectral_representation.source_max_nm}] nm（{spec.spectral_representation.wavelength_medium ?? 'vacuum'}）。
          </span>
          <button
            type="button"
            disabled={instrument.pending}
            onClick={() => void controller.adaptInstrumentWindowToSource()}
            className="workbench-secondary text-xs"
          >
            {instrument.pending ? '适配中…' : '自动适配观测窗口至源谱范围'}
          </button>
        </div>
      )}

      <ErrorAlert message={instrument.error ?? observation.error} />

      {tab === 'observe' && activeCfg && (
        <div className="space-y-5">
          <div className="workbench-card space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-sm font-semibold text-slate-900">虚拟仪器配置与观测执行</h2>
              <div className="flex flex-wrap items-center gap-3 text-xs">
                <button
                  type="button"
                  disabled={instrument.pending || !spec}
                  onClick={() => void controller.adaptInstrumentWindowToSource()}
                  className="workbench-secondary text-xs"
                >
                  适配源谱窗口
                </button>
                <label className="flex items-center gap-2 text-slate-700">
                  <input
                    type="checkbox"
                    checked={instrument.enabled}
                    onChange={(e) => controller.setInstrumentEnabled(e.target.checked)}
                  />
                  启用虚拟仪器（关闭则输出纯物理理想谱）
                </label>
              </div>
            </div>

            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
              <Field label="虚拟仪器预设">
                <select
                  value={activeCfg.config_id}
                  disabled={instrument.pending}
                  onChange={(e) => void controller.selectInstrumentPreset(e.target.value)}
                  className="workbench-input w-full"
                >
                  {compatiblePresets.map((p) => (
                    <option key={p.config_id} value={p.config_id}>
                      {p.label} ({p.kind})
                    </option>
                  ))}
                </select>
              </Field>
              <Field label="观测起始波长 (nm)">
                <NumberInput
                  value={activeCfg.band_min_nm}
                  onChange={(band_min_nm) => updateCfg({ band_min_nm })}
                />
              </Field>
              <Field label="观测终止波长 (nm)">
                <NumberInput
                  value={activeCfg.band_max_nm}
                  onChange={(band_max_nm) => updateCfg({ band_max_nm })}
                />
              </Field>
              <Field label="通道 / 像素数">
                <NumberInput
                  value={activeCfg.n_channels ?? 256}
                  min={8}
                  max={4096}
                  step={1}
                  onChange={(n_channels) => updateCfg({ n_channels: Math.round(n_channels) })}
                />
              </Field>
              {activeCfg.ilsf_fwhm_nm && (
                <Field label="仪器线型 FWHM (nm)">
                  <NumberInput
                    value={activeCfg.ilsf_fwhm_nm.value ?? 0.12}
                    min={0.005}
                    max={5}
                    step={0.01}
                    onChange={(v) =>
                      updateCfg({
                        ilsf_fwhm_nm: withTrackedValue(activeCfg.ilsf_fwhm_nm, v, 'nm'),
                      })
                    }
                  />
                </Field>
              )}
            </div>

            {/* Detailed instrument parameters (V0.9.2 C05) */}
            {activeCfg.kind !== 'ideal_spectrum' && (
              <details className="rounded-md border border-slate-200 bg-slate-50/70 p-3 text-xs">
                <summary className="cursor-pointer font-medium text-slate-800">
                  仪器精细参数（波长偏置 / 洛伦兹比例 / 曝光 / 门控时序 / 噪声与饱和）
                </summary>
                <div className="mt-3 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                  <Field label="波长偏置 offset (nm)">
                    <NumberInput
                      value={activeCfg.wavelength_offset_nm?.value ?? 0}
                      min={-5}
                      max={5}
                      step={0.01}
                      onChange={(v) =>
                        updateCfg({
                          wavelength_offset_nm: withTrackedValue(activeCfg.wavelength_offset_nm, v, 'nm'),
                        })
                      }
                    />
                  </Field>
                  <Field label="ILSF 洛伦兹比例 (0–1)">
                    <NumberInput
                      value={activeCfg.ilsf_lorentz_fraction?.value ?? 0}
                      min={0}
                      max={1}
                      step={0.05}
                      onChange={(v) =>
                        updateCfg({
                          ilsf_lorentz_fraction: withTrackedValue(
                            activeCfg.ilsf_lorentz_fraction,
                            v,
                            'dimensionless',
                          ),
                        })
                      }
                    />
                  </Field>
                  {(activeCfg.kind === 'array_spectrometer' ||
                    activeCfg.kind === 'scanning_monochromator') && (
                    <Field label="积分 / 曝光时间 (s)">
                      <NumberInput
                        value={activeCfg.exposure_s?.value ?? 0.1}
                        min={1e-6}
                        max={3600}
                        step={0.01}
                        onChange={(v) =>
                          updateCfg({
                            exposure_s: withTrackedValue(activeCfg.exposure_s, v, 's'),
                          })
                        }
                      />
                    </Field>
                  )}
                  <Field label="暗计数率 (counts/s)">
                    <NumberInput
                      value={activeCfg.dark_rate_counts_s?.value ?? 0}
                      min={0}
                      step={1}
                      onChange={(v) =>
                        updateCfg({
                          dark_rate_counts_s: withTrackedValue(activeCfg.dark_rate_counts_s, v, 'counts/s'),
                        })
                      }
                    />
                  </Field>
                  {(activeCfg.kind === 'array_spectrometer' ||
                    activeCfg.kind === 'gated_intensified_array') && (
                    <>
                      <Field label="读出噪声 σ_read (counts)">
                        <NumberInput
                          value={activeCfg.read_noise_std_counts?.value ?? 3}
                          min={0}
                          step={0.5}
                          onChange={(v) =>
                            updateCfg({
                              read_noise_std_counts: withTrackedValue(
                                activeCfg.read_noise_std_counts,
                                v,
                                'counts',
                              ),
                            })
                          }
                        />
                      </Field>
                      <Field label="满阱饱和阈值 (counts)">
                        <NumberInput
                          value={activeCfg.full_well_counts?.value ?? 65535}
                          min={100}
                          step={1000}
                          onChange={(v) =>
                            updateCfg({
                              full_well_counts: withTrackedValue(activeCfg.full_well_counts, v, 'counts'),
                            })
                          }
                        />
                      </Field>
                    </>
                  )}
                  {activeCfg.kind === 'gated_intensified_array' && (
                    <>
                      <Field label="ICCD 门宽 gate_width (s)">
                        <NumberInput
                          value={activeCfg.gate_width_s?.value ?? 10e-6}
                          onChange={(v) =>
                            updateCfg({
                              gate_width_s: withTrackedValue(activeCfg.gate_width_s, v, 's'),
                            })
                          }
                        />
                      </Field>
                      <Field label="门延迟 gate_delay (s)">
                        <NumberInput
                          value={activeCfg.gate_delay_s?.value ?? 0}
                          onChange={(v) =>
                            updateCfg({
                              gate_delay_s: withTrackedValue(activeCfg.gate_delay_s, v, 's'),
                            })
                          }
                        />
                      </Field>
                      <Field label="像增强器增益 (counts/pe)">
                        <NumberInput
                          value={activeCfg.intensifier_gain?.value ?? 10}
                          min={0.1}
                          step={1}
                          onChange={(v) =>
                            updateCfg({
                              intensifier_gain: withTrackedValue(
                                activeCfg.intensifier_gain,
                                v,
                                'counts/photoelectron',
                              ),
                            })
                          }
                        />
                      </Field>
                      <Field label="累积脉冲数 (acquired_windows)">
                        <NumberInput
                          value={activeCfg.acquired_windows ?? 100}
                          min={1}
                          max={100000}
                          step={10}
                          onChange={(v) => updateCfg({ acquired_windows: Math.max(1, Math.round(v)) })}
                        />
                      </Field>
                    </>
                  )}
                  {activeCfg.kind === 'pmt_mcs_time_resolved' && (
                    <>
                      <Field label="时间箱宽度 bin_width (s)">
                        <NumberInput
                          value={activeCfg.bin_width_s?.value ?? 5e-6}
                          onChange={(v) =>
                            updateCfg({
                              bin_width_s: withTrackedValue(activeCfg.bin_width_s, v, 's'),
                            })
                          }
                        />
                      </Field>
                      <Field label="时间箱个数 (bin_count)">
                        <NumberInput
                          value={activeCfg.bin_count ?? 20}
                          min={1}
                          max={2000}
                          step={1}
                          onChange={(v) => updateCfg({ bin_count: Math.max(1, Math.round(v)) })}
                        />
                      </Field>
                      <Field label="触发延迟 gate_delay (s)">
                        <NumberInput
                          value={activeCfg.gate_delay_s?.value ?? 0}
                          onChange={(v) =>
                            updateCfg({
                              gate_delay_s: withTrackedValue(activeCfg.gate_delay_s, v, 's'),
                            })
                          }
                        />
                      </Field>
                      <Field label="触发抖动 σ_jitter (s)">
                        <NumberInput
                          value={activeCfg.trigger_jitter_sigma_s?.value ?? 0}
                          min={0}
                          onChange={(v) =>
                            updateCfg({
                              trigger_jitter_sigma_s: withTrackedValue(
                                activeCfg.trigger_jitter_sigma_s,
                                v,
                                's',
                              ),
                            })
                          }
                        />
                      </Field>
                      <Field label="累积扫描窗口 (acquired_windows)">
                        <NumberInput
                          value={activeCfg.acquired_windows ?? 200}
                          min={1}
                          max={100000}
                          step={10}
                          onChange={(v) => updateCfg({ acquired_windows: Math.max(1, Math.round(v)) })}
                        />
                      </Field>
                    </>
                  )}
                </div>
              </details>
            )}

            <details className="rounded-md border border-slate-200 bg-slate-50/70 p-3 text-xs">
              <summary className="cursor-pointer font-medium text-slate-800">
                光栅光学参数推导（焦距 / 刻线密度 / 狭缝 → 倒线色散与带通 FWHM）
              </summary>
              <div className="mt-3 grid gap-3 sm:grid-cols-5">
                <Field label="光栅刻线 (l/mm)">
                  <NumberInput value={groovesMm} onChange={setGroovesMm} />
                </Field>
                <Field label="焦距 (m)">
                  <NumberInput value={focalM} step={0.05} onChange={setFocalM} />
                </Field>
                <Field label="F 数">
                  <NumberInput value={fNumber} step={0.5} onChange={setFNumber} />
                </Field>
                <Field label="入射狭缝 (μm)">
                  <NumberInput value={entSlitUm} step={5} onChange={setEntSlitUm} />
                </Field>
                <div className="flex items-end">
                  <button type="button" onClick={() => void deriveOptics()} className="workbench-secondary w-full text-xs">
                    推导并写入 FWHM
                  </button>
                </div>
              </div>
              {opticsSummary && <p className="mt-2 font-mono text-[11px] text-slate-700">{opticsSummary}</p>}
              {opticsError && <p className="mt-2 text-red-700">{opticsError}</p>}
            </details>

            {/* Save / load custom virtual instrument configs (V0.9.2 C05) */}
            <details className="rounded-md border border-slate-200 bg-slate-50/70 p-3 text-xs">
              <summary className="cursor-pointer font-medium text-slate-800">
                保存与加载自定义仪器配置（已保存 {instrument.savedConfigs.length} 项）
              </summary>
              <div className="mt-3 flex flex-wrap items-end gap-3">
                <Field label="配置标识 (config_id)">
                  <input
                    type="text"
                    value={saveConfigId}
                    onChange={(e) => setSaveConfigId(e.target.value)}
                    className="workbench-input w-56 font-mono text-xs"
                  />
                </Field>
                <button
                  type="button"
                  disabled={instrument.pending || !saveConfigId.trim()}
                  onClick={() => void controller.saveInstrumentConfig(saveConfigId)}
                  className="workbench-secondary text-xs"
                >
                  保存当前仪器配置
                </button>
              </div>
              {instrument.savedConfigs.length > 0 && (
                <ul className="mt-3 divide-y divide-slate-200 text-[11px]">
                  {instrument.savedConfigs.map((cfg) => (
                    <li key={cfg.config_id} className="flex flex-wrap items-center justify-between gap-2 py-1.5">
                      <span className="font-mono">
                        {cfg.config_id} <span className="text-slate-500">({cfg.kind} · {shortDigest(cfg.config_sha256)})</span>
                      </span>
                      <button
                        type="button"
                        disabled={instrument.pending}
                        onClick={() => void controller.loadSavedInstrumentConfig(cfg.config_id)}
                        className="font-medium text-[#184b54] underline"
                      >
                        加载
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </details>

            <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-100 pt-3">
              <div className="flex flex-wrap items-center gap-4 text-xs text-slate-700">
                <label className="flex items-center gap-1.5">
                  <input
                    type="checkbox"
                    checked={instrument.sampleNoise}
                    onChange={(e) => controller.setObserveOptions({ sampleNoise: e.target.checked })}
                  />
                  启用随机噪声采样
                </label>
                {instrument.sampleNoise && (
                  <label className="flex items-center gap-1.5">
                    随机种子
                    <input
                      type="number"
                      value={instrument.randomSeed}
                      onChange={(e) => controller.setObserveOptions({ randomSeed: Number(e.target.value) })}
                      className="workbench-input w-28 py-1 text-xs"
                    />
                  </label>
                )}
                <label className="flex items-center gap-1.5">
                  <input
                    type="checkbox"
                    checked={instrument.saveArtifacts}
                    onChange={(e) => controller.setObserveOptions({ saveArtifacts: e.target.checked })}
                  />
                  归档本次观测运行
                </label>
              </div>
              <button
                type="button"
                disabled={observation.pending}
                onClick={() => void controller.observeWithInstrument()}
                className="rounded-md bg-[#184b54] px-4 py-1.5 text-sm font-medium text-white hover:bg-[#133b42] disabled:opacity-50"
              >
                {observation.pending ? '观测计算中…' : '执行虚拟仪器观测'}
              </button>
            </div>
          </div>

          {observation.result && (
            <div className="workbench-card space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h3 className="text-sm font-semibold text-slate-900">虚拟观测结果</h3>
                <div className="flex flex-wrap gap-2">
                  <InfoBadge tone={observation.result.kinetics_recomputed ? 'warn' : 'ok'}>
                    {observation.result.kinetics_recomputed ? '已触发源谱重算' : '复用缓存物理源谱'}
                  </InfoBadge>
                  {observation.result.parent_run_id && (
                    <InfoBadge tone="ok">父源谱血缘 {observation.result.parent_run_id}</InfoBadge>
                  )}
                  <InfoBadge>{observation.result.capability_level}</InfoBadge>
                </div>
              </div>
              <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                <MetricCard label="仪器类型" value={observation.result.kind} sub={observation.result.config_id} />
                <MetricCard label="观测摘要" value={shortDigest(observation.result.observation_sha256)} sub={observation.result.run_id ? `归档 ${observation.result.run_id}` : '会话内存'} />
                <MetricCard label="观测单位" value={observation.result.observation_unit} />
                <MetricCard label="通道数" value={String(observation.result.observation_axis_nm.length)} />
              </div>

              {observation.result.iccd_readout && (
                <div className="rounded-md border border-slate-200 bg-slate-50/70 p-3 text-xs">
                  <span className="font-semibold text-slate-800">ICCD 门控读出诊断：</span>
                  <span className="ml-2 font-mono text-slate-700">
                    门积分分段 {observation.result.iccd_readout.gate_integration_panels} · 估计相对误差 {observation.result.iccd_readout.gate_integration_relative_error_estimate.toExponential(2)} · 满阱饱和通道 {observation.result.iccd_readout.expected_full_well_mask.filter(Boolean).length}
                  </span>
                </div>
              )}

              <SpectrumChart
                x={observation.result.observation_axis_nm}
                series={[
                  { name: '期望观测信号', data: observation.result.expected_observation, color: '#184b54' },
                  ...(observation.result.sampled_observation
                    ? [{ name: '噪声采样观测', data: observation.result.sampled_observation, color: '#c2410c', dash: '2 2' }]
                    : []),
                ]}
                xLabel={`观测波长 / nm（${observation.result.wavelength_medium ?? 'vacuum'}）`}
                yLabel={observation.result.observation_unit}
                physicalXAxis
              />

              {observation.result.time_resolved_counts && (
                <ScanHeatmap
                  x={observation.result.observation_axis_nm}
                  y={observation.result.time_resolved_counts.time_bin_centers_s.map(
                    (t) => `${(t * 1e6).toFixed(1)} μs`,
                  )}
                  matrix={
                    observation.result.time_resolved_counts.time_bin_centers_s.map((_, binIdx) =>
                      observation.result!.time_resolved_counts!.expected_counts_by_wavelength_and_bin.map(
                        (row) => row[binIdx] ?? 0,
                      ),
                    )
                  }
                  title="瞬态时间分辨光子计数二维热图（波长 × 时间箱）"
                  xLabel="nm"
                />
              )}

              {(observation.result.degradation_reasons.length > 0 || (observation.result.applicability_notes ?? []).length > 0) && (
                <ul className="list-disc space-y-1 pl-5 text-xs text-amber-900">
                  {observation.result.degradation_reasons.map((r) => <li key={r}>{r}</li>)}
                  {(observation.result.applicability_notes ?? []).map((n) => <li key={n}>{n}</li>)}
                </ul>
              )}
            </div>
          )}
        </div>
      )}

      {tab === 'sweep' && (
        <div className="space-y-5">
          <div className="workbench-card space-y-4">
            <div>
              <h2 className="text-sm font-semibold text-slate-900">双轴参数扫描（物理状态 × 虚拟仪器）</h2>
              <p className="mt-0.5 text-xs text-slate-600">
                直接使用当前 ScientificModelSpec 扫描物理参数，按 physical_group_id 隔离划分并自动执行数据泄漏审计。
              </p>
            </div>
            <div className="grid gap-3 sm:grid-cols-3">
              <Field label="扫描物理参数">
                <SelectInput value={sweepParam} options={SWEEP_PARAM_OPTIONS} onChange={setSweepParam} />
              </Field>
              <Field label="参数取值列表（2–8 个互异数值）" hint="逗号或空格分隔">
                <input
                  type="text"
                  value={sweepValuesText}
                  onChange={(e) => setSweepValuesText(e.target.value)}
                  className="workbench-input w-full font-mono text-xs"
                />
              </Field>
              <div className="flex items-end pb-1">
                <label className="flex items-center gap-2 text-xs text-slate-700">
                  <input type="checkbox" checked={sweepSave} onChange={(e) => setSweepSave(e.target.checked)} />
                  归档扫描数据集 (manifest.json + dataset.npz)
                </label>
              </div>
            </div>
            {activeCfg && compatiblePresets.length > 1 && (
              <div className="space-y-1.5 text-xs">
                <div className="font-medium text-slate-700">
                  附加对照虚拟仪器（当前主仪器 <span className="font-mono">{activeCfg.config_id}</span> 已自动纳入）：
                </div>
                <div className="flex flex-wrap gap-3">
                  {compatiblePresets
                    .filter((p) => p.config_id !== activeCfg.config_id)
                    .map((p) => (
                      <label key={p.config_id} className="flex items-center gap-1.5 text-slate-700">
                        <input
                          type="checkbox"
                          checked={extraSweepPresetIds.includes(p.config_id)}
                          onChange={() => toggleExtraSweepPreset(p.config_id)}
                        />
                        {p.label}
                      </label>
                    ))}
                </div>
              </div>
            )}
            <button
              type="button"
              disabled={observation.pending || !spec || !activeCfg}
              onClick={() => void runSweep()}
              className="rounded-md bg-[#184b54] px-4 py-1.5 text-sm font-medium text-white hover:bg-[#133b42] disabled:opacity-50"
            >
              {observation.pending ? '参数扫描执行中…' : '运行双轴参数扫描'}
            </button>
          </div>

          {observation.sweepResult && (
            <div className="workbench-card space-y-3">
              <div className="grid gap-3 sm:grid-cols-4">
                <MetricCard label="物理工况点数" value={String(observation.sweepResult.physical_synthesis_count)} />
                <MetricCard label="总观测样本数" value={String(observation.sweepResult.total_observations)} />
                <MetricCard label="泄漏审计" value={observation.sweepResult.leakage_audit.passed ? '通过 (PASS)' : '失败'} />
                <MetricCard label="数据集摘要" value={shortDigest(observation.sweepResult.dataset_sha256)} sub={observation.sweepResult.run_id ?? '未归档'} />
              </div>
              <div className="overflow-x-auto">
                <table className="w-full border-collapse text-left text-xs">
                  <thead>
                    <tr className="border-b border-slate-200 text-slate-500">
                      <th className="py-1.5 pr-3">分组 ID</th>
                      <th className="py-1.5 pr-3">划分</th>
                      <th className="py-1.5 pr-3">仪器</th>
                      <th className="py-1.5 pr-3">参数值</th>
                      <th className="py-1.5">源谱摘要</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 font-mono text-[11px]">
                    {observation.sweepResult.records.map((r) => (
                      <tr key={r.record_id}>
                        <td className="py-1.5 pr-3">{r.physical_group_id}</td>
                        <td className="py-1.5 pr-3">{r.split}</td>
                        <td className="py-1.5 pr-3">{r.instrument_config_id}</td>
                        <td className="py-1.5 pr-3">{JSON.stringify(r.physical_parameters)}</td>
                        <td className="py-1.5">{shortDigest(r.emergent_sha256)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              {observation.sweepResult.artifacts && Object.keys(observation.sweepResult.artifacts).length > 0 && (
                <div className="flex flex-wrap gap-3 text-xs">
                  {Object.entries(observation.sweepResult.artifacts).map(([name, url]) => (
                    <a key={name} href={url} download className="font-mono text-[#184b54] underline">
                      下载 {name}
                    </a>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>
      )}

      {tab === 'design' && (
        <div className="space-y-5">
          <div className="workbench-card text-xs text-slate-600">
            比较不同分辨率、积分时间与噪声配置下的虚拟仪器 Fisher 信息量与最差参数相对不确定度（仅合成 E3）。
          </div>
          <DiagnosticsForm {...designStudy.form} />
          {designStudy.result && <DiagnosticsResults result={designStudy.result} lineIdResult={designStudy.lineIdResult} />}
        </div>
      )}
    </div>
  )
}
