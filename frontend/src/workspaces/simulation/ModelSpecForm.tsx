import { useState } from 'react'
import { simulationApi } from '../../api/services/simulation.ts'
import { Field, NumberInput, SelectInput } from '../../components/forms/Field.tsx'
import type {
  PresetTemplateDescriptor,
  PresetTemplateId,
  ScientificModelSpec,
} from '../../types/scientific-model.ts'
import { parseNumberSeries } from '../../utils/format.ts'

interface ModelSpecFormProps {
  templateId: PresetTemplateId
  templates: PresetTemplateDescriptor[]
  spec: ScientificModelSpec
  saveArtifacts: boolean
  pending: boolean
  onSelectTemplate: (templateId: PresetTemplateId) => void
  onChangeSpec: (spec: ScientificModelSpec) => void
  onToggleSave: (save: boolean) => void
  onCheckCompatibility: () => void
  onSynthesize: () => void
}

const CATEGORY_LABELS: Record<PresetTemplateDescriptor['category'], string> = {
  atomic_boltzmann: '原子玻尔兹曼',
  discharge_broadband: '宽波段放电（物理展宽/自吸收/连续谱）',
  kinetics_cr: '碰撞辐射动力学（15 态 CR）',
  molecular: '分子与多物种光谱',
  transient: '瞬态刚性动力学',
}

export function ModelSpecForm({
  templateId,
  templates,
  spec,
  saveArtifacts,
  pending,
  onSelectTemplate,
  onChangeSpec,
  onToggleSave,
  onCheckCompatibility,
  onSynthesize,
}: ModelSpecFormProps) {
  const [eedfJsonError, setEedfJsonError] = useState<string | null>(null)
  const [abundanceNote, setAbundanceNote] = useState<string | null>(null)
  const pop = spec.population_model
  const rad = spec.radiation_structure
  const trans: NonNullable<ScientificModelSpec['transfer_model']> = spec.transfer_model ?? {
    mode: 'optically_thin',
    self_absorption_mode: 'none',
    metastable_4s_density_m3: null,
  }
  const rep = spec.spectral_representation
  const hasArII = spec.species_composition.species.includes('Ar II')

  const updatePop = (patch: Record<string, unknown>) => {
    onChangeSpec({
      ...spec,
      population_model: { ...pop, ...patch } as ScientificModelSpec['population_model'],
    })
  }

  const updateRad = (patch: Partial<ScientificModelSpec['radiation_structure']>) => {
    onChangeSpec({ ...spec, radiation_structure: { ...rad, ...patch } })
  }

  const updateTransfer = (patch: Partial<ScientificModelSpec['transfer_model']>) => {
    onChangeSpec({ ...spec, transfer_model: { ...trans, ...patch } })
  }

  const updateRep = (patch: Partial<ScientificModelSpec['spectral_representation']>) => {
    onChangeSpec({ ...spec, spectral_representation: { ...rep, ...patch } })
  }

  const convertAbundanceViaBackend = async (kind: 'density_ratio' | 'ionization_fraction', value: number) => {
    try {
      const converted = await simulationApi.convertArIIAbundance({ kind, value })
      setAbundanceNote(
        converted.kind === 'ionization_fraction'
          ? `后端换算单电离分数 f_ion = ${converted.value.toPrecision(4)}`
          : `后端换算离子密度比 n(Ar II)/n(Ar I) = ${converted.value.toPrecision(4)}`,
      )
    } catch (err) {
      setAbundanceNote(err instanceof Error ? err.message : String(err))
    }
  }

  const activeDesc = templates.find((t) => t.template_id === templateId)

  return (
    <div className="workbench-card space-y-5">
      <div className="space-y-2 border-b border-slate-100 pb-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-sm font-semibold text-slate-900">1. 预设模板与科学模型配置</h2>
          <span className="text-[11px] text-slate-500">
            预设仅生成初始 ScientificModelSpec，参数修改均直接作用于权威科学配置
          </span>
        </div>
        <div className="grid gap-3 md:grid-cols-2">
          <Field label="科研预设模板（快速初始化）">
            <select
              value={templateId}
              disabled={pending}
              onChange={(e) => onSelectTemplate(e.target.value as PresetTemplateId)}
              className="workbench-input w-full"
            >
              {templates.map((t) => (
                <option key={t.template_id} value={t.template_id}>
                  [{CATEGORY_LABELS[t.category]}] {t.label}
                </option>
              ))}
            </select>
          </Field>
          <div className="rounded-md border border-slate-200 bg-slate-50 p-2.5 text-xs text-slate-600">
            <div className="font-medium text-slate-800">{activeDesc?.label ?? templateId}</div>
            <p className="mt-0.5">{activeDesc?.description ?? '当前科学模型由后端模板初始化。'}</p>
          </div>
        </div>
      </div>

      {/* Section A: Spectral Representation */}
      <div className="space-y-2">
        <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500">
          光谱坐标与波段（SpectralRepresentationSpec）
        </h3>
        <div className="grid gap-3 sm:grid-cols-4">
          <Field label="波长介质">
            <SelectInput
              value={(rep.wavelength_medium ?? 'vacuum') as 'vacuum' | 'air'}
              options={[
                { value: 'vacuum', label: '真空波长 (vacuum)' },
                { value: 'air', label: '空气波长 (air)' },
              ]}
              onChange={(wavelength_medium) => updateRep({ wavelength_medium })}
            />
          </Field>
          <Field label="起始波长 (nm)">
            <NumberInput
              value={rep.source_min_nm}
              min={190}
              max={1149}
              onChange={(source_min_nm) => updateRep({ source_min_nm })}
            />
          </Field>
          <Field label="终止波长 (nm)">
            <NumberInput
              value={rep.source_max_nm}
              min={191}
              max={1150}
              onChange={(source_max_nm) => updateRep({ source_max_nm })}
            />
          </Field>
          <Field label="采样分辨率参考 (nm)">
            <NumberInput
              value={rep.source_sampling_fwhm_nm ?? 0.05}
              min={0.005}
              max={2.0}
              step={0.01}
              onChange={(source_sampling_fwhm_nm) => updateRep({ source_sampling_fwhm_nm })}
            />
          </Field>
        </div>
      </div>

      {/* Section B: Population Model */}
      <div className="space-y-2 border-t border-slate-100 pt-4">
        <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500">
          粒子布居与动力学模型（PopulationModelSpec · {pop.kind}）
        </h3>

        {pop.kind === 'boltzmann_upper_column' && (
          <div className="grid gap-3 sm:grid-cols-4">
            <Field label="激发温度 T_exc (eV)">
              <NumberInput
                value={pop.excitation_temperature_eV}
                min={0.15}
                max={10}
                step={0.05}
                onChange={(excitation_temperature_eV) => updatePop({ excitation_temperature_eV })}
              />
            </Field>
            <Field label="上态总柱密度 N_upper (m⁻²)">
              <NumberInput
                value={pop.total_upper_column_density_m2}
                onChange={(total_upper_column_density_m2) => updatePop({ total_upper_column_density_m2 })}
              />
            </Field>
            {hasArII && (
              <>
                <Field label="Ar II / Ar I 上态柱密度比">
                  <NumberInput
                    value={pop.ar_ii_to_ar_i_upper_column_ratio ?? 0.05}
                    min={0}
                    max={10}
                    step={0.01}
                    onChange={(ar_ii_to_ar_i_upper_column_ratio) =>
                      updatePop({ ar_ii_to_ar_i_upper_column_ratio })
                    }
                  />
                </Field>
                <Field label="Ar II 激发温度 (eV)">
                  <NumberInput
                    value={pop.ar_ii_excitation_temperature_eV ?? 1.8}
                    min={0.2}
                    max={15}
                    step={0.1}
                    onChange={(ar_ii_excitation_temperature_eV) =>
                      updatePop({ ar_ii_excitation_temperature_eV })
                    }
                  />
                </Field>
              </>
            )}
          </div>
        )}

        {pop.kind === 'boltzmann_neutral_gas' && (
          <div className="space-y-2">
            <div className="grid gap-3 sm:grid-cols-3 lg:grid-cols-5">
              <Field label="激发温度 T_exc (eV)">
                <NumberInput
                  value={pop.excitation_temperature_eV}
                  min={0.15}
                  max={10}
                  step={0.05}
                  onChange={(excitation_temperature_eV) => updatePop({ excitation_temperature_eV })}
                />
              </Field>
              <Field label="中性氩密度 n_Ar (m⁻³)">
                <NumberInput
                  value={pop.neutral_argon_density_m3}
                  onChange={(neutral_argon_density_m3) => updatePop({ neutral_argon_density_m3 })}
                />
              </Field>
              <Field label="视线光程 L (m)">
                <NumberInput
                  value={pop.line_of_sight_m}
                  min={0.001}
                  max={5}
                  step={0.01}
                  onChange={(line_of_sight_m) => updatePop({ line_of_sight_m })}
                />
              </Field>
              {hasArII && (
                <>
                  <Field label="Ar II / Ar I 密度比">
                    <NumberInput
                      value={pop.ar_ii_to_ar_i_density_ratio ?? 0.05}
                      min={0}
                      max={10}
                      step={0.005}
                      onChange={(val) => {
                        updatePop({ ar_ii_to_ar_i_density_ratio: val, single_ionization_fraction: null })
                        void convertAbundanceViaBackend('density_ratio', val)
                      }}
                    />
                  </Field>
                  <Field label="Ar II 激发温度 (eV)">
                    <NumberInput
                      value={pop.ar_ii_excitation_temperature_eV ?? 1.8}
                      min={0.2}
                      max={15}
                      step={0.1}
                      onChange={(ar_ii_excitation_temperature_eV) =>
                        updatePop({ ar_ii_excitation_temperature_eV })
                      }
                    />
                  </Field>
                </>
              )}
            </div>
            {abundanceNote && <p className="text-[11px] text-slate-600">{abundanceNote}</p>}
          </div>
        )}

        {pop.kind === 'reduced_cr_steady' && (
          <div className="space-y-3">
            <div className="grid gap-3 sm:grid-cols-3 lg:grid-cols-6">
              {pop.eedf_model === 'maxwellian' && (
                <Field label="电子温度 T_e (eV)" hint="核验区间 1–5 eV">
                  <NumberInput
                    value={pop.electron_temperature_eV ?? 2.5}
                    min={0.3}
                    max={15}
                    step={0.1}
                    onChange={(electron_temperature_eV) => updatePop({ electron_temperature_eV })}
                  />
                </Field>
              )}
              <Field label="电子密度 n_e (m⁻³)">
                <NumberInput
                  value={pop.electron_density_m3}
                  onChange={(electron_density_m3) => updatePop({ electron_density_m3 })}
                />
              </Field>
              <Field label="中性氩密度 n_Ar (m⁻³)">
                <NumberInput
                  value={pop.neutral_argon_density_m3}
                  onChange={(neutral_argon_density_m3) => updatePop({ neutral_argon_density_m3 })}
                />
              </Field>
              <Field label="光程 L (m)">
                <NumberInput
                  value={pop.line_of_sight_m}
                  step={0.01}
                  onChange={(line_of_sight_m) => updatePop({ line_of_sight_m })}
                />
              </Field>
              <Field label="逃逸因子 β(1s4)">
                <NumberInput
                  value={pop.beta_1s4 ?? 0.01}
                  min={0}
                  max={1}
                  step={0.01}
                  onChange={(beta_1s4) => updatePop({ beta_1s4 })}
                />
              </Field>
              <Field label="逃逸因子 β(1s2)">
                <NumberInput
                  value={pop.beta_1s2 ?? 0.1}
                  min={0}
                  max={1}
                  step={0.01}
                  onChange={(beta_1s2) => updatePop({ beta_1s2 })}
                />
              </Field>
            </div>
            {pop.eedf_model === 'tabulated_eedf' && (
              <div className="grid gap-3 md:grid-cols-2">
                <Field label="逆向速率能隙约定（未审核）">
                  <SelectInput
                    value={(pop.energy_gap_convention ?? 'atomic_gap') as 'atomic_gap' | 'nominal_threshold'}
                    options={[
                      { value: 'atomic_gap', label: '原子能级差 (atomic_gap)' },
                      { value: 'nominal_threshold', label: '截面名义阈值 (nominal_threshold)' },
                    ]}
                    onChange={(energy_gap_convention) => updatePop({ energy_gap_convention })}
                  />
                </Field>
                <Field label="表格 EEDF JSON（energy_eV, probability_per_eV）" hint="须从 0 eV 起严格递增">
                  <textarea
                    rows={3}
                    defaultValue={JSON.stringify(pop.eedf_distribution ?? {}, null, 2)}
                    onBlur={(e) => {
                      try {
                        const parsed = JSON.parse(e.target.value) as Record<string, unknown>
                        setEedfJsonError(null)
                        updatePop({ eedf_distribution: parsed })
                      } catch (err) {
                        setEedfJsonError(err instanceof Error ? err.message : 'JSON 解析失败')
                      }
                    }}
                    className="workbench-input w-full font-mono text-[11px]"
                  />
                  {eedfJsonError && <span className="text-[11px] text-red-600">{eedfJsonError}</span>}
                </Field>
              </div>
            )}
          </div>
        )}

        {pop.kind === 'molecular_rotational_boltzmann' && (
          <div className="grid gap-3 sm:grid-cols-3">
            <Field label="转动温度 T_rot (K)">
              <NumberInput
                value={pop.rotational_temperature_K}
                min={150}
                max={3000}
                step={10}
                onChange={(rotational_temperature_K) => updatePop({ rotational_temperature_K })}
              />
            </Field>
            <Field label="上态 v'=0 柱密度 (m⁻²)">
              <NumberInput
                value={pop.upper_v0_column_density_m2}
                onChange={(upper_v0_column_density_m2) => updatePop({ upper_v0_column_density_m2 })}
              />
            </Field>
            <Field label="分子精细结构耦合">
              <SelectInput
                value={(rad.molecular_coupling ?? 'hund_case_b_spin_summed') as 'hund_case_b_spin_summed' | 'exact_3pi_triplet_reference'}
                options={[
                  { value: 'hund_case_b_spin_summed', label: 'Hund case (b) 自旋求和' },
                  { value: 'exact_3pi_triplet_reference', label: '精确 3×3 ³Π 三重态参考谱' },
                ]}
                onChange={(molecular_coupling) => updateRad({ molecular_coupling })}
              />
            </Field>
          </div>
        )}

        {pop.kind === 'prescribed_ar_n2_superposition' && (
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
            <Field label="N₂ 转动温度 T_rot (K)">
              <NumberInput
                value={pop.n2_rotational_temperature_K}
                min={150}
                max={3000}
                onChange={(n2_rotational_temperature_K) => updatePop({ n2_rotational_temperature_K })}
              />
            </Field>
            <Field label="N₂ v'=0 柱密度 (m⁻²)">
              <NumberInput
                value={pop.n2_upper_v0_column_density_m2}
                onChange={(n2_upper_v0_column_density_m2) => updatePop({ n2_upper_v0_column_density_m2 })}
              />
            </Field>
            <Field label="Ar 混线态密度 (m⁻³)">
              <NumberInput
                value={pop.ar_blend_upper_density_m3}
                onChange={(ar_blend_upper_density_m3) => updatePop({ ar_blend_upper_density_m3 })}
              />
            </Field>
            <Field label="Ar 孤立线态密度 (m⁻³)">
              <NumberInput
                value={pop.ar_isolated_upper_density_m3}
                onChange={(ar_isolated_upper_density_m3) => updatePop({ ar_isolated_upper_density_m3 })}
              />
            </Field>
            <Field label="N₂ 耦合模型">
              <SelectInput
                value={(rad.molecular_coupling ?? 'hund_case_b_spin_summed') as 'hund_case_b_spin_summed' | 'exact_3pi_triplet_reference'}
                options={[
                  { value: 'hund_case_b_spin_summed', label: 'Hund case (b)' },
                  { value: 'exact_3pi_triplet_reference', label: '精确 ³Π 三重态' },
                ]}
                onChange={(molecular_coupling) => updateRad({ molecular_coupling })}
              />
            </Field>
          </div>
        )}

        {pop.kind === 'reduced_cr_transient' && (
          <div className="grid gap-3 md:grid-cols-2 lg:grid-cols-4">
            <Field label="刚性积分方法">
              <SelectInput
                value={(pop.method ?? 'Radau') as 'Radau' | 'BDF'}
                options={[
                  { value: 'Radau', label: 'Radau（解析 Jacobian）' },
                  { value: 'BDF', label: 'BDF（解析 Jacobian）' },
                ]}
                onChange={(method) => updatePop({ method })}
              />
            </Field>
            <Field label="中性氩密度 (m⁻³)">
              <NumberInput
                value={pop.neutral_argon_density_m3}
                onChange={(neutral_argon_density_m3) => updatePop({ neutral_argon_density_m3 })}
              />
            </Field>
            <Field label="光程 L (m)">
              <NumberInput
                value={pop.line_of_sight_m}
                step={0.01}
                onChange={(line_of_sight_m) => updatePop({ line_of_sight_m })}
              />
            </Field>
            <Field label="时间轴节点 time_s (逗号分隔, s)">
              <input
                type="text"
                defaultValue={pop.time_s.join(', ')}
                onBlur={(e) => {
                  const vals = parseNumberSeries(e.target.value)
                  if (vals.length >= 2) updatePop({ time_s: vals })
                }}
                className="workbench-input w-full font-mono text-xs"
              />
            </Field>
            <Field label="电子温度波形 T_e(t) (eV)">
              <input
                type="text"
                defaultValue={pop.electron_temperature_eV.join(', ')}
                onBlur={(e) => {
                  const vals = parseNumberSeries(e.target.value)
                  if (vals.length >= 2) updatePop({ electron_temperature_eV: vals })
                }}
                className="workbench-input w-full font-mono text-xs"
              />
            </Field>
            <Field label="电子密度波形 n_e(t) (m⁻³)">
              <input
                type="text"
                defaultValue={pop.electron_density_m3.join(', ')}
                onBlur={(e) => {
                  const vals = parseNumberSeries(e.target.value)
                  if (vals.length >= 2) updatePop({ electron_density_m3: vals })
                }}
                className="workbench-input w-full font-mono text-xs"
              />
            </Field>
          </div>
        )}
      </div>

      {/* Section C: Radiation & Transfer (for Ar Boltzmann / Discharge broadband) */}
      {(pop.kind === 'boltzmann_upper_column' || pop.kind === 'boltzmann_neutral_gas') && (
        <div className="space-y-3 border-t border-slate-100 pt-4">
          <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500">
            辐射展宽、连续谱与辐射传输（RadiationStructureSpec · TransferModelSpec）
          </h3>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <Field label="展宽机制">
              <SelectInput<'doppler_gas_temperature' | 'physical_plasma' | 'manual'>
                value={(rad.broadening_mode ?? 'doppler_gas_temperature') as 'doppler_gas_temperature' | 'physical_plasma' | 'manual'}
                options={[
                  { value: 'doppler_gas_temperature', label: '热多普勒展宽 (T_g)' },
                  { value: 'physical_plasma', label: '物理等离子体展宽 (多普勒+自然+vdW+斯塔克)' },
                  { value: 'manual', label: '手动线宽' },
                ]}
                onChange={(broadening_mode) =>
                  updateRad({
                    broadening_mode,
                    gas_temperature_K: rad.gas_temperature_K ?? 500,
                    ...(broadening_mode === 'physical_plasma'
                      ? {
                          electron_density_m3: rad.electron_density_m3 ?? 5e16,
                          electron_temperature_eV: rad.electron_temperature_eV ?? 2.5,
                        }
                      : {}),
                  })
                }
              />
            </Field>
            {rad.broadening_mode !== 'manual' && (
              <Field label="气体温度 T_g (K)">
                <NumberInput
                  value={rad.gas_temperature_K ?? 600}
                  min={250}
                  max={5000}
                  step={10}
                  onChange={(gas_temperature_K) => updateRad({ gas_temperature_K })}
                />
              </Field>
            )}
            {rad.broadening_mode === 'physical_plasma' && (
              <>
                <Field label="电子密度 n_e (m⁻³)">
                  <NumberInput
                    value={rad.electron_density_m3 ?? 5e16}
                    onChange={(electron_density_m3) => updateRad({ electron_density_m3 })}
                  />
                </Field>
                <Field label="电子温度 T_e (eV)">
                  <NumberInput
                    value={rad.electron_temperature_eV ?? 2.5}
                    min={0.1}
                    max={15}
                    step={0.1}
                    onChange={(electron_temperature_eV) => updateRad({ electron_temperature_eV })}
                  />
                </Field>
              </>
            )}
            <Field label="辐射传输 / 自吸收">
              <SelectInput<'none' | 'boltzmann_lower_levels' | 'explicit_4s_metastable_override'>
                value={(trans.self_absorption_mode ?? 'none') as 'none' | 'boltzmann_lower_levels' | 'explicit_4s_metastable_override'}
                options={[
                  { value: 'none', label: '光学薄（无自吸收）' },
                  { value: 'boltzmann_lower_levels', label: '均匀平板自吸收（下态玻尔兹曼）' },
                  { value: 'explicit_4s_metastable_override', label: '均匀平板自吸收（显式 4s 亚稳态密度）' },
                ]}
                onChange={(self_absorption_mode) =>
                  updateTransfer({
                    mode: self_absorption_mode === 'none' ? 'optically_thin' : 'uniform_slab',
                    self_absorption_mode,
                    metastable_4s_density_m3:
                      self_absorption_mode === 'explicit_4s_metastable_override'
                        ? (trans.metastable_4s_density_m3 ?? 5e16)
                        : null,
                  })
                }
              />
            </Field>
            {trans.self_absorption_mode === 'explicit_4s_metastable_override' && (
              <Field label="4s 亚稳态总密度 n_4s (m⁻³)" hint="仅适用于空气波长宽波段表">
                <NumberInput
                  value={trans.metastable_4s_density_m3 ?? 5e16}
                  onChange={(metastable_4s_density_m3) => updateTransfer({ metastable_4s_density_m3 })}
                />
              </Field>
            )}
            <div className="flex items-end pb-1">
              <label className="flex items-center gap-2 text-xs text-slate-700">
                <input
                  type="checkbox"
                  checked={Boolean(rad.include_continuum)}
                  onChange={(e) => updateRad({ include_continuum: e.target.checked })}
                />
                启用电子–离子连续谱 (free-free + free-bound)
              </label>
            </div>
          </div>
        </div>
      )}

      {/* Actions */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-100 pt-4">
        <label className="flex items-center gap-2 text-xs text-slate-700">
          <input
            type="checkbox"
            checked={saveArtifacts}
            onChange={(e) => onToggleSave(e.target.checked)}
          />
          归档本次纯物理源谱运行产物（支持冷重放校验）
        </label>
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            disabled={pending}
            onClick={onCheckCompatibility}
            className="workbench-secondary"
          >
            兼容性预检
          </button>
          <button
            type="button"
            disabled={pending}
            onClick={onSynthesize}
            className="rounded-md bg-[#184b54] px-4 py-1.5 text-sm font-medium text-white hover:bg-[#133b42] disabled:opacity-50"
          >
            {pending ? '计算物理源谱中…' : '合成物理源谱'}
          </button>
        </div>
      </div>
    </div>
  )
}
