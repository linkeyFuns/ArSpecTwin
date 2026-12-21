import { useEffect, useState } from 'react'
import {
  BoltzmannNeutralGasPopulationSpecBounds,
  BoltzmannUpperColumnPopulationSpecBounds,
  MolecularRotationalBoltzmannSpecBounds,
  NumericalSynthesisOptionsBounds,
  NumericalSynthesisOptionsDefaults,
  PrescribedArN2SuperpositionSpecBounds,
  RadiationStructureSpecBounds,
  RadiationStructureSpecDefaults,
  ReducedCRSteadyPopulationSpecBounds,
  ReducedCRSteadyPopulationSpecDefaults,
  ReducedCRTransientPopulationSpecBounds,
  SpectralRepresentationSpecBounds,
  SpectralRepresentationSpecDefaults,
  TransferModelSpecBounds,
} from '../../api/generated/api.generated.ts'
import type { ApiSchemas } from '../../api/generated/api.generated.ts'
import { simulationApi } from '../../api/services/simulation.ts'
import { Field, NumberInput, SelectInput } from '../../components/forms/Field.tsx'
import { InfoBadge } from '../../components/shared/StatusBanner.tsx'
import type {
  ModelCapability,
  NumericalSynthesisOptions,
  PresetTemplateDescriptor,
  PresetTemplateId,
  ScientificModelSpec,
} from '../../types/scientific-model.ts'
import { parseNumberSeries } from '../../utils/format.ts'

interface ModelSpecFormProps {
  templateId: PresetTemplateId
  templates: PresetTemplateDescriptor[]
  capability: ModelCapability | null
  spec: ScientificModelSpec
  numericalOptions: NumericalSynthesisOptions
  saveArtifacts: boolean
  pending: boolean
  onSelectTemplate: (templateId: PresetTemplateId) => void
  onChangeSpec: (spec: ScientificModelSpec) => void
  onChangeNumericalOptions: (options: NumericalSynthesisOptions) => void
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
  species_catalog: '物种目录合成基准（E3）',
}

const PHOTON_ENERGY_OPTIONS: ReadonlyArray<{
  value: 'level_energy_difference' | 'hc_over_tabulated_wavelength'
  label: string
}> = [
  { value: 'level_energy_difference', label: '能级能量差 ΔE（默认）' },
  { value: 'hc_over_tabulated_wavelength', label: 'hc / λ_tabulated（历史口径）' },
]

function formatRange(range: [number, number] | null | undefined): string {
  if (!range) return '未开放'
  return `${range[0]} – ${range[1]} nm`
}

function inputBounds(bounds: {
  minimum?: number; maximum?: number; exclusiveMinimum?: number; exclusiveMaximum?: number;
}) {
  return { min: bounds.minimum ?? bounds.exclusiveMinimum, max: bounds.maximum ?? bounds.exclusiveMaximum }
}

export function ModelSpecForm({
  templateId,
  templates,
  capability,
  spec,
  numericalOptions,
  saveArtifacts,
  pending,
  onSelectTemplate,
  onChangeSpec,
  onChangeNumericalOptions,
  onToggleSave,
  onCheckCompatibility,
  onSynthesize,
}: ModelSpecFormProps) {
  const [eedfJsonError, setEedfJsonError] = useState<string | null>(null)
  const [waveformErrors, setWaveformErrors] = useState<Partial<Record<
    'time_s' | 'electron_temperature_eV' | 'electron_density_m3', string
  >>>({})
  const [abundance, setAbundance] = useState<{
    template: PresetTemplateId; input: ApiSchemas['ArIIAbundance'];
    output: ApiSchemas['ArIIAbundance'] | null; error?: string;
  } | null>(null)
  const pop = spec.population_model
  const rad = spec.radiation_structure
  const trans: NonNullable<ScientificModelSpec['transfer_model']> = spec.transfer_model ?? {
    mode: 'optically_thin',
    self_absorption_mode: 'none',
    metastable_4s_density_m3: null,
    line_of_sight_m: null,
  }
  const rep = spec.spectral_representation
  const hasArII = spec.species_composition.species.includes('Ar II')
  const freeFree = rad.include_free_free ?? RadiationStructureSpecDefaults.include_free_free
  const freeBound = rad.include_free_bound ?? RadiationStructureSpecDefaults.include_free_bound
  const continuumActive = rad.include_continuum && (freeFree || freeBound)
  const electronRadiationInputs = continuumActive || (
    rad.broadening_mode === 'physical_plasma' && rad.include_stark_broadening !== false
  )
  const closureEnforced = pop.kind === 'boltzmann_neutral_gas' &&
    pop.charge_balance_mode === 'require_quasineutral_argon_only'

  const execRange = capability?.executable_coverage_nm
  const validRange: [number, number] | null = capability?.validated_coverage_nm ?? null
  const catalogRange: [number, number] | null = capability?.catalog_coverage_nm ?? null
  const diagRange: [number, number] | null = capability?.diagnostic_coverage_nm ?? null
  const supportedMedia = capability?.supported_wavelength_media ?? ['vacuum', 'air']
  const isSpeciesGeneral = pop.kind === 'species_independent_population'
  const hasCatalogPhysicsData = Boolean(spec.species_catalog?.physics_data)
  const canSpeciesSelfAbsorb =
    !isSpeciesGeneral ||
    (pop.kind === 'species_independent_population' &&
      pop.components.every((component) => component.kind !== 'boltzmann_upper_column'))
  const canSpeciesContinuum =
    !isSpeciesGeneral ||
    (hasCatalogPhysicsData &&
      pop.kind === 'species_independent_population' &&
      Boolean(pop.inventory))
  const isBoltzmann =
    pop.kind === 'boltzmann_upper_column' ||
    pop.kind === 'boltzmann_neutral_gas' ||
    isSpeciesGeneral

  const outsideExecutable =
    (execRange !== undefined &&
      (rep.source_min_nm < execRange[0] || rep.source_max_nm > execRange[1])) ||
    rep.source_max_nm <= rep.source_min_nm
  const outsideValidated =
    !outsideExecutable &&
    validRange !== null &&
    (rep.source_min_nm < validRange[0] || rep.source_max_nm > validRange[1])
  const airOutsidePeckReeder =
    (rep.wavelength_medium ?? 'vacuum') === 'air' &&
    (rep.source_min_nm < 185 || rep.source_max_nm > 1700)

  const updatePop = (patch: Record<string, unknown>) => {
    onChangeSpec({
      ...spec,
      population_model: { ...pop, ...patch } as ScientificModelSpec['population_model'],
    })
  }

  const updateGenericComponent = (index: number, patch: Record<string, unknown>) => {
    if (pop.kind !== 'species_independent_population') return
    const components = pop.components.map((component, idx) =>
      idx === index ? ({ ...component, ...patch } as typeof component) : component,
    )
    onChangeSpec({
      ...spec,
      population_model: { ...pop, components } as ScientificModelSpec['population_model'],
    })
  }

  const updateWaveform = (field: keyof typeof waveformErrors, value: string) => {
    const samples = parseNumberSeries(value, { strict: true })
    const valid = samples.length >= 2 && samples.every(Number.isFinite)
    setWaveformErrors((errors) => ({
      ...errors, [field]: valid ? undefined : '请至少输入两个有效数值。',
    }))
    if (valid) updatePop({ [field]: samples })
    else onChangeSpec(spec)
  }

  const updateRad = (patch: Partial<ScientificModelSpec['radiation_structure']>) => {
    onChangeSpec({ ...spec, radiation_structure: { ...rad, ...patch } })
  }

  const changeMolecularCoupling = (molecular_coupling: NonNullable<typeof rad.molecular_coupling>) => {
    const preset_id = pop.kind === 'molecular_rotational_boltzmann'
      ? (molecular_coupling === 'exact_3pi_triplet_reference' ? 'n2_triplet' : 'n2_sps')
      : spec.preset_id
    onChangeSpec({ ...spec, preset_id, radiation_structure: { ...rad, molecular_coupling } })
  }

  const updateTransfer = (patch: Partial<ScientificModelSpec['transfer_model']>) => {
    onChangeSpec({ ...spec, transfer_model: { ...trans, ...patch } })
  }

  const updateRep = (patch: Partial<ScientificModelSpec['spectral_representation']>) => {
    onChangeSpec({ ...spec, spectral_representation: { ...rep, ...patch } })
  }

  const handleBroadeningModeChange = (
    broadening_mode: 'doppler_gas_temperature' | 'physical_plasma' | 'manual',
  ) => {
    const physical = broadening_mode === 'physical_plasma'
    const keepElectron = continuumActive || (physical && rad.include_stark_broadening !== false)
    updateRad({
      broadening_mode,
      gas_temperature_K: broadening_mode === 'manual' ? null : rad.gas_temperature_K ?? null,
      gaussian_sigma_m: broadening_mode === 'manual' ? rad.gaussian_sigma_m ?? null : null,
      electron_density_m3: keepElectron || closureEnforced ? rad.electron_density_m3 ?? null : null,
      electron_temperature_eV: keepElectron ? rad.electron_temperature_eV ?? null : null,
      ...(physical ? { lorentz_hwhm_m: RadiationStructureSpecDefaults.lorentz_hwhm_m } : {
        include_natural_broadening: RadiationStructureSpecDefaults.include_natural_broadening,
        include_vdw_broadening: RadiationStructureSpecDefaults.include_vdw_broadening,
        include_stark_broadening: RadiationStructureSpecDefaults.include_stark_broadening,
      }),
    })
  }

  const handleContinuumToggle = (checked: boolean) => {
    const needsElectron = checked || (
      rad.broadening_mode === 'physical_plasma' && rad.include_stark_broadening !== false
    )
    const nextRad: ScientificModelSpec['radiation_structure'] = {
      ...rad,
      include_continuum: checked,
      electron_density_m3: needsElectron || closureEnforced ? rad.electron_density_m3 ?? null : null,
      electron_temperature_eV: needsElectron ? rad.electron_temperature_eV ?? null : null,
      ...(checked
        ? {}
        : {
            continuum_gaunt_ff: RadiationStructureSpecDefaults.continuum_gaunt_ff,
            continuum_biberman_xi_fb: RadiationStructureSpecDefaults.continuum_biberman_xi_fb,
            include_free_free: RadiationStructureSpecDefaults.include_free_free,
            include_free_bound: RadiationStructureSpecDefaults.include_free_bound,
          }),
    }
    const needsTransferLos =
      (pop.kind === 'boltzmann_upper_column' || isSpeciesGeneral) &&
      (checked || (trans.self_absorption_mode ?? 'none') !== 'none')
    const nextTransfer: NonNullable<ScientificModelSpec['transfer_model']> = {
      ...trans,
      line_of_sight_m: needsTransferLos ? trans.line_of_sight_m ?? null : null,
    }
    onChangeSpec({
      ...spec,
      radiation_structure: nextRad,
      transfer_model: nextTransfer,
    })
  }

  const handleSelfAbsorptionChange = (
    self_absorption_mode: 'none' | 'boltzmann_lower_levels' | 'explicit_4s_metastable_override',
  ) => {
    const needsTransferLos =
      (pop.kind === 'boltzmann_upper_column' || isSpeciesGeneral) &&
      (self_absorption_mode !== 'none' || continuumActive)
    updateTransfer({
      mode: self_absorption_mode === 'none' ? 'optically_thin' : 'uniform_slab',
      self_absorption_mode,
      metastable_4s_density_m3:
        self_absorption_mode === 'explicit_4s_metastable_override'
          ? trans.metastable_4s_density_m3 ?? null
          : null,
      line_of_sight_m: needsTransferLos ? trans.line_of_sight_m ?? null : null,
    })
  }

  const activeDesc = templates.find((t) => t.template_id === templateId)
  const neutralGas = pop.kind === 'boltzmann_neutral_gas' && hasArII ? pop : null
  const abundanceInputMode = neutralGas?.single_ionization_fraction != null
    ? 'ionization_fraction' : 'density_ratio'
  const abundanceValue = neutralGas?.single_ionization_fraction ?? neutralGas?.ar_ii_to_ar_i_density_ratio
  useEffect(() => {
    if (abundanceValue == null) return
    const input = { kind: abundanceInputMode, value: abundanceValue } as const
    let active = true
    void simulationApi.convertArIIAbundance(input).then(
      (output) => { if (active) setAbundance({ template: templateId, input, output }) },
      (err: unknown) => {
        if (active) setAbundance({
          template: templateId, input, output: null,
          error: err instanceof Error ? err.message : String(err),
        })
      },
    )
    return () => { active = false }
  }, [abundanceInputMode, abundanceValue, templateId])

  const currentAbundance = abundance?.template === templateId &&
    abundance.input.kind === abundanceInputMode && abundance.input.value === abundanceValue
    ? abundance : null
  const convertedAbundance = currentAbundance?.output
  const densityRatioMax = BoltzmannNeutralGasPopulationSpecBounds.ar_ii_to_ar_i_density_ratio.maximum
  const conversionFitsSpec = convertedAbundance && (
    convertedAbundance.kind !== 'density_ratio' || convertedAbundance.value <= densityRatioMax
  )
  const abundanceNote = currentAbundance?.error ?? (convertedAbundance && (
    convertedAbundance.kind === 'ionization_fraction'
      ? `后端换算单电离分数 f_ion = ${convertedAbundance.value.toPrecision(4)}`
      : `后端换算离子密度比 n(Ar II)/n(Ar I) = ${convertedAbundance.value.toPrecision(4)}${conversionFitsSpec ? '' : '，超出直接密度比输入范围'}`
  ))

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
              onChange={(e) => {
                setEedfJsonError(null)
                setWaveformErrors({})
                onSelectTemplate(e.target.value as PresetTemplateId)
              }}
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

      {/* Section A: Spectral Representation & Four-Tier Coverage */}
      <div className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500">
            光谱坐标与波段（SpectralRepresentationSpec）
          </h3>
          {capability && (
            <InfoBadge tone={capability.review_status === 'unreviewed' ? 'warn' : 'ok'}>
              {capability.evidence_level} · {capability.review_status}
            </InfoBadge>
          )}
        </div>
        <div className="grid gap-3 sm:grid-cols-4">
          <Field label="波长介质" hint={(rep.wavelength_medium ?? 'vacuum') === 'air' ? '空气色散域 185–1700 nm' : '真空波长'}>
            <SelectInput<'vacuum' | 'air'>
              value={(rep.wavelength_medium ?? 'vacuum') as 'vacuum' | 'air'}
              options={(
                [
                  { value: 'vacuum', label: '真空波长 (vacuum)' },
                  { value: 'air', label: '空气波长 (air)' },
                ] as ReadonlyArray<{ value: 'vacuum' | 'air'; label: string }>
              ).filter((opt) => supportedMedia.includes(opt.value))}
              onChange={(wavelength_medium) => updateRep({ wavelength_medium })}
            />
          </Field>
          <Field label="起始波长 (nm)" hint={execRange ? `可执行下界 ${execRange[0]} nm` : undefined}>
            <NumberInput
              value={rep.source_min_nm}
              min={execRange?.[0] ?? SpectralRepresentationSpecBounds.source_min_nm.minimum}
              max={execRange?.[1] ?? SpectralRepresentationSpecBounds.source_min_nm.exclusiveMaximum}
              onChange={(source_min_nm) => updateRep({ source_min_nm })}
            />
          </Field>
          <Field label="终止波长 (nm)" hint={execRange ? `可执行上界 ${execRange[1]} nm` : undefined}>
            <NumberInput
              value={rep.source_max_nm}
              min={execRange?.[0] ?? SpectralRepresentationSpecBounds.source_max_nm.exclusiveMinimum}
              max={execRange?.[1] ?? SpectralRepresentationSpecBounds.source_max_nm.maximum}
              onChange={(source_max_nm) => updateRep({ source_max_nm })}
            />
          </Field>
          <Field label="采样分辨率参考 (nm)">
            <NumberInput
              value={rep.source_sampling_fwhm_nm ?? SpectralRepresentationSpecDefaults.source_sampling_fwhm_nm}
              min={SpectralRepresentationSpecBounds.source_sampling_fwhm_nm.minimum}
              max={SpectralRepresentationSpecBounds.source_sampling_fwhm_nm.maximum}
              step={0.01}
              onChange={(source_sampling_fwhm_nm) => updateRep({ source_sampling_fwhm_nm })}
            />
          </Field>
        </div>

        {/* Four-tier capability coverage summary (V0.9.2 C07) */}
        {capability && (
          <div className="rounded-md border border-slate-200 bg-slate-50/80 px-3 py-2 text-[11px] text-slate-700">
            <div className="flex flex-wrap items-center gap-x-4 gap-y-1">
              <span>
                <strong className="text-slate-800">目录覆盖：</strong>
                <span className="font-mono">{formatRange(catalogRange)}</span>
              </span>
              <span>
                <strong className="text-slate-800">可执行覆盖：</strong>
                <span className="font-mono text-[#184b54]">{formatRange(execRange)}</span>
              </span>
              <span>
                <strong className="text-slate-800">核验覆盖：</strong>
                <span className="font-mono">{formatRange(validRange)}</span>
              </span>
              <span>
                <strong className="text-slate-800">诊断覆盖：</strong>
                <span className="font-mono">{formatRange(diagRange)}</span>
              </span>
            </div>
            {outsideExecutable && (
              <p className="mt-1 font-medium text-red-700">
                当前波段 [{rep.source_min_nm}, {rep.source_max_nm}] nm 超出当前算子可执行覆盖域 {formatRange(execRange)}，预检与计算将被阻塞。
              </p>
            )}
            {outsideValidated && (
              <p className="mt-1 text-amber-800">
                当前波段处于可执行边缘区（超出核验覆盖 {formatRange(validRange)}），允许试算但将输出外推警告。
              </p>
            )}
            {airOutsidePeckReeder && (
              <p className="mt-1 font-medium text-red-700">
                空气波长色散转换（Peck–Reeder）仅在 185–1700 nm 有效，当前波段越界。
              </p>
            )}
          </div>
        )}
      </div>

      {/* Section B: Population Model */}
      <div className="space-y-2 border-t border-slate-100 pt-4">
        <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500">
          粒子布居与动力学模型（PopulationModelSpec · {pop.kind}）
        </h3>

        {pop.kind === 'species_independent_population' && (
          <div className="space-y-3">
            <div className="rounded-md border border-slate-200 bg-slate-50/80 px-3 py-2 text-[11px] text-slate-700">
              <div className="font-medium text-slate-800">
                物种目录（{spec.species_catalog?.catalog_id ?? '未加载'}）
              </div>
              <p className="mt-0.5">
                参与物种：{spec.species_composition.species.join('、')}；目录来源：
                {(spec.species_catalog?.sources ?? []).map((source) => `${source.source_id} (${source.scientific_review_status})`).join('、')}
              </p>
              <p className="mt-0.5 text-amber-800">
                给定布居 / 独立叠加不是自洽多物种动力学；合成基准不代表真实 Al/Cu 原子数据或 E4–E6。
              </p>
            </div>
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              {pop.components.map((component, index) => (
                <div key={`${component.species_id}-${index}`} className="rounded-md border border-slate-200 p-3 text-xs">
                  <div className="mb-2 flex items-center justify-between gap-2">
                    <span className="font-medium text-slate-800">{component.species_id}</span>
                    <span className="font-mono text-[10px] text-slate-500">{component.kind}</span>
                  </div>
                  {'excitation_temperature_eV' in component && (
                    <Field label="激发温度 T_exc (eV)">
                      <NumberInput
                        value={component.excitation_temperature_eV}
                        min={0.1}
                        max={20}
                        step={0.05}
                        onChange={(excitation_temperature_eV) =>
                          updateGenericComponent(index, { excitation_temperature_eV })
                        }
                      />
                    </Field>
                  )}
                  {'total_upper_column_density_m2' in component && (
                    <Field label="上态总柱密度 (m⁻²)">
                      <NumberInput
                        value={component.total_upper_column_density_m2}
                        min={1e-6}
                        max={1e26}
                        onChange={(total_upper_column_density_m2) =>
                          updateGenericComponent(index, { total_upper_column_density_m2 })
                        }
                      />
                    </Field>
                  )}
                  {'species_number_density_m3' in component && (
                    <Field label="物种数密度 (m⁻³)">
                      <NumberInput
                        value={component.species_number_density_m3}
                        min={1e-6}
                        max={1e28}
                        onChange={(species_number_density_m3) =>
                          updateGenericComponent(index, { species_number_density_m3 })
                        }
                      />
                    </Field>
                  )}
                  {'line_of_sight_m' in component && (
                    <Field label="光程 L (m)">
                      <NumberInput
                        value={component.line_of_sight_m}
                        min={1e-6}
                        max={100}
                        step={0.01}
                        onChange={(line_of_sight_m) =>
                          updateGenericComponent(index, { line_of_sight_m })
                        }
                      />
                    </Field>
                  )}
                  {component.kind === 'prescribed_state_population' && (
                    <p className="text-slate-600">给定态柱密度数量：{component.populations.length}</p>
                  )}
                </div>
              ))}
            </div>
          </div>
        )}

        {pop.kind === 'boltzmann_upper_column' && (
          <div className="grid gap-3 sm:grid-cols-4">
            <Field label="激发温度 T_exc (eV)">
              <NumberInput
                value={pop.excitation_temperature_eV}
                {...inputBounds(BoltzmannUpperColumnPopulationSpecBounds.excitation_temperature_eV)}
                step={0.05}
                onChange={(excitation_temperature_eV) => updatePop({ excitation_temperature_eV })}
              />
            </Field>
            <Field label="上态总柱密度 N_upper (m⁻²)">
              <NumberInput
                value={pop.total_upper_column_density_m2}
                {...inputBounds(BoltzmannUpperColumnPopulationSpecBounds.total_upper_column_density_m2)}
                onChange={(total_upper_column_density_m2) => updatePop({ total_upper_column_density_m2 })}
              />
            </Field>
            {hasArII && (
              <>
                <Field label="Ar II / Ar I 上态柱密度比">
                  <NumberInput
                    value={pop.ar_ii_to_ar_i_upper_column_ratio ?? null}
                    {...inputBounds(BoltzmannUpperColumnPopulationSpecBounds.ar_ii_to_ar_i_upper_column_ratio)}
                    step={0.01}
                    onChange={(ar_ii_to_ar_i_upper_column_ratio) =>
                      updatePop({ ar_ii_to_ar_i_upper_column_ratio })
                    }
                  />
                </Field>
                <Field label="Ar II 激发温度 (eV)">
                  <NumberInput
                    value={pop.ar_ii_excitation_temperature_eV ?? null}
                    {...inputBounds(BoltzmannUpperColumnPopulationSpecBounds.ar_ii_excitation_temperature_eV)}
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
            <div className="grid gap-3 sm:grid-cols-3 lg:grid-cols-6">
              <Field label="激发温度 T_exc (eV)">
                <NumberInput
                  value={pop.excitation_temperature_eV}
                  {...inputBounds(BoltzmannNeutralGasPopulationSpecBounds.excitation_temperature_eV)}
                  step={0.05}
                  onChange={(excitation_temperature_eV) => updatePop({ excitation_temperature_eV })}
                />
              </Field>
              <Field label="中性氩密度 n_Ar (m⁻³)">
                <NumberInput
                  value={pop.neutral_argon_density_m3}
                  {...inputBounds(BoltzmannNeutralGasPopulationSpecBounds.neutral_argon_density_m3)}
                  onChange={(neutral_argon_density_m3) => updatePop({ neutral_argon_density_m3 })}
                />
              </Field>
              <Field label="视线光程 L (m)">
                <NumberInput
                  value={pop.line_of_sight_m}
                  {...inputBounds(BoltzmannNeutralGasPopulationSpecBounds.line_of_sight_m)}
                  step={0.01}
                  onChange={(line_of_sight_m) => updatePop({ line_of_sight_m })}
                />
              </Field>
              {hasArII && (
                <>
                  <Field label="Ar II 丰度输入口径">
                    <SelectInput<'density_ratio' | 'ionization_fraction'>
                      value={abundanceInputMode}
                      disabled={!conversionFitsSpec}
                      options={[
                        { value: 'density_ratio', label: '离子密度比 n(Ar II)/n(Ar I)' },
                        { value: 'ionization_fraction', label: '单电离分数 f_ion' },
                      ]}
                      onChange={(mode) => {
                        if (!conversionFitsSpec || convertedAbundance.kind !== mode) return
                        updatePop({
                          ar_ii_to_ar_i_density_ratio: mode === 'density_ratio' ? convertedAbundance.value : null,
                          single_ionization_fraction: mode === 'ionization_fraction' ? convertedAbundance.value : null,
                        })
                      }}
                    />
                  </Field>
                  {abundanceInputMode === 'density_ratio' ? (
                    <Field label="Ar II / Ar I 密度比">
                      <NumberInput
                        value={pop.ar_ii_to_ar_i_density_ratio ?? null}
                        {...inputBounds(BoltzmannNeutralGasPopulationSpecBounds.ar_ii_to_ar_i_density_ratio)}
                        step={0.005}
                        onChange={(val) => updatePop({ ar_ii_to_ar_i_density_ratio: val, single_ionization_fraction: null })}
                      />
                    </Field>
                  ) : (
                    <Field label="单电离分数 f_ion">
                      <NumberInput
                        value={pop.single_ionization_fraction ?? null}
                        {...inputBounds(BoltzmannNeutralGasPopulationSpecBounds.single_ionization_fraction)}
                        step={0.005}
                        onChange={(val) => updatePop({ ar_ii_to_ar_i_density_ratio: null, single_ionization_fraction: val })}
                      />
                    </Field>
                  )}
                  <Field label="Ar II 激发温度 (eV)">
                    <NumberInput
                      value={pop.ar_ii_excitation_temperature_eV ?? null}
                      {...inputBounds(BoltzmannNeutralGasPopulationSpecBounds.ar_ii_excitation_temperature_eV)}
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
            <div className="grid items-start gap-3 sm:grid-cols-2">
              {hasArII && (
                <Field label="电荷约束模式" hint="准中性要求输入电子密度与显式 Ar⁺ 密度一致。用兼容性预检查看残差。">
                  <SelectInput
                    value={pop.charge_balance_mode ?? 'independent'}
                    options={[
                      { value: 'independent', label: '独立模式' },
                      { value: 'require_quasineutral_argon_only', label: '强制准中性（仅氩）' },
                    ]}
                    onChange={(charge_balance_mode) => onChangeSpec({
                      ...spec,
                      population_model: { ...pop, charge_balance_mode },
                      radiation_structure: {
                        ...rad,
                        electron_density_m3: charge_balance_mode === 'independent' && !electronRadiationInputs
                          ? null : rad.electron_density_m3,
                      },
                    })}
                  />
                </Field>
              )}
              <div className="space-y-1">
                <Field label="声明总氩密度 (m⁻³)" hint="可选。声明后，中性氩与 Ar⁺ 的密度和须通过粒子数预检。">
                  <NumberInput
                    value={pop.total_argon_density_m3 ?? null}
                    {...inputBounds(BoltzmannNeutralGasPopulationSpecBounds.total_argon_density_m3)}
                    onChange={(total_argon_density_m3) => updatePop({ total_argon_density_m3 })}
                  />
                </Field>
                {pop.total_argon_density_m3 != null && (
                  <button type="button" className="workbench-secondary text-xs" onClick={() => updatePop({ total_argon_density_m3: null })}>
                    清除总氩密度声明
                  </button>
                )}
              </div>
            </div>
          </div>
        )}

        {pop.kind === 'reduced_cr_steady' && (
          <div className="space-y-3">
            <div className="grid gap-3 sm:grid-cols-3 lg:grid-cols-6">
              {pop.eedf_model === 'maxwellian' && (
                <>
                  <Field label="电子温度 T_e (eV)" hint="核验区间 1–5 eV">
                    <NumberInput
                      value={pop.electron_temperature_eV ?? null}
                      {...inputBounds(ReducedCRSteadyPopulationSpecBounds.electron_temperature_eV)}
                      step={0.1}
                      onChange={(electron_temperature_eV) => updatePop({ electron_temperature_eV })}
                    />
                  </Field>
                  <Field label="阈值起始策略 (onset_policy)">
                    <SelectInput<'zero_onset' | 'clipped_table'>
                      value={(pop.onset_policy ?? 'zero_onset') as 'zero_onset' | 'clipped_table'}
                      options={[
                        { value: 'zero_onset', label: '零起始 (zero_onset)' },
                        { value: 'clipped_table', label: '截断表 (clipped_table)' },
                      ]}
                      onChange={(onset_policy) => updatePop({ onset_policy })}
                    />
                  </Field>
                </>
              )}
              <Field label="电子密度 n_e (m⁻³)">
                <NumberInput
                  value={pop.electron_density_m3}
                  {...inputBounds(ReducedCRSteadyPopulationSpecBounds.electron_density_m3)}
                  onChange={(electron_density_m3) => updatePop({ electron_density_m3 })}
                />
              </Field>
              <Field label="中性氩密度 n_Ar (m⁻³)">
                <NumberInput
                  value={pop.neutral_argon_density_m3}
                  {...inputBounds(ReducedCRSteadyPopulationSpecBounds.neutral_argon_density_m3)}
                  onChange={(neutral_argon_density_m3) => updatePop({ neutral_argon_density_m3 })}
                />
              </Field>
              <Field label="光程 L (m)">
                <NumberInput
                  value={pop.line_of_sight_m}
                  {...inputBounds(ReducedCRSteadyPopulationSpecBounds.line_of_sight_m)}
                  step={0.01}
                  onChange={(line_of_sight_m) => updatePop({ line_of_sight_m })}
                />
              </Field>
              <Field label="逃逸因子 β(1s4)">
                <NumberInput
                  value={pop.beta_1s4 ?? ReducedCRSteadyPopulationSpecDefaults.beta_1s4}
                  {...inputBounds(ReducedCRSteadyPopulationSpecBounds.beta_1s4)}
                  step={0.01}
                  onChange={(beta_1s4) => updatePop({ beta_1s4 })}
                />
              </Field>
              <Field label="逃逸因子 β(1s2)">
                <NumberInput
                  value={pop.beta_1s2 ?? ReducedCRSteadyPopulationSpecDefaults.beta_1s2}
                  {...inputBounds(ReducedCRSteadyPopulationSpecBounds.beta_1s2)}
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
                <Field
                  label="表格 EEDF JSON（energy_eV, probability_per_eV）"
                  hint="须从 0 eV 起严格递增；失焦后生效"
                >
                  <textarea
                    key={`eedf-${templateId}`}
                    rows={3}
                    defaultValue={JSON.stringify(pop.eedf_distribution ?? {}, null, 2)}
                    onBlur={(e) => {
                      try {
                        const parsed = JSON.parse(e.target.value) as Record<string, unknown>
                        setEedfJsonError(null)
                        updatePop({ eedf_distribution: parsed })
                      } catch (err) {
                        setEedfJsonError(err instanceof Error ? err.message : 'JSON 解析失败')
                        onChangeSpec(spec)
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
                {...inputBounds(MolecularRotationalBoltzmannSpecBounds.rotational_temperature_K)}
                step={10}
                onChange={(rotational_temperature_K) => updatePop({ rotational_temperature_K })}
              />
            </Field>
            <Field label="上态 v'=0 柱密度 (m⁻²)">
              <NumberInput
                value={pop.upper_v0_column_density_m2}
                {...inputBounds(MolecularRotationalBoltzmannSpecBounds.upper_v0_column_density_m2)}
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
                onChange={changeMolecularCoupling}
              />
            </Field>
          </div>
        )}

        {pop.kind === 'prescribed_ar_n2_superposition' && (
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-6">
            <Field label="N₂ 转动温度 T_rot (K)">
              <NumberInput
                value={pop.n2_rotational_temperature_K}
                {...inputBounds(PrescribedArN2SuperpositionSpecBounds.n2_rotational_temperature_K)}
                onChange={(n2_rotational_temperature_K) => updatePop({ n2_rotational_temperature_K })}
              />
            </Field>
            <Field label="N₂ v'=0 柱密度 (m⁻²)">
              <NumberInput
                value={pop.n2_upper_v0_column_density_m2}
                {...inputBounds(PrescribedArN2SuperpositionSpecBounds.n2_upper_v0_column_density_m2)}
                onChange={(n2_upper_v0_column_density_m2) => updatePop({ n2_upper_v0_column_density_m2 })}
              />
            </Field>
            <Field label="Ar 混线态密度 (m⁻³)">
              <NumberInput
                value={pop.ar_blend_upper_density_m3}
                {...inputBounds(PrescribedArN2SuperpositionSpecBounds.ar_blend_upper_density_m3)}
                onChange={(ar_blend_upper_density_m3) => updatePop({ ar_blend_upper_density_m3 })}
              />
            </Field>
            <Field label="Ar 孤立线态密度 (m⁻³)">
              <NumberInput
                value={pop.ar_isolated_upper_density_m3}
                {...inputBounds(PrescribedArN2SuperpositionSpecBounds.ar_isolated_upper_density_m3)}
                onChange={(ar_isolated_upper_density_m3) => updatePop({ ar_isolated_upper_density_m3 })}
              />
            </Field>
            <Field label="视线光程 L (m)">
              <NumberInput
                value={pop.line_of_sight_m}
                {...inputBounds(PrescribedArN2SuperpositionSpecBounds.line_of_sight_m)}
                step={0.01}
                onChange={(line_of_sight_m) => updatePop({ line_of_sight_m })}
              />
            </Field>
            <Field label="N₂ 耦合模型">
              <SelectInput
                value={(rad.molecular_coupling ?? 'hund_case_b_spin_summed') as 'hund_case_b_spin_summed' | 'exact_3pi_triplet_reference'}
                options={[
                  { value: 'hund_case_b_spin_summed', label: 'Hund case (b)' },
                  { value: 'exact_3pi_triplet_reference', label: '精确 ³Π 三重态' },
                ]}
                onChange={changeMolecularCoupling}
              />
            </Field>
          </div>
        )}

        {pop.kind === 'reduced_cr_transient' && (
          <div className="grid gap-3 md:grid-cols-2 lg:grid-cols-3">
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
                {...inputBounds(ReducedCRTransientPopulationSpecBounds.neutral_argon_density_m3)}
                onChange={(neutral_argon_density_m3) => updatePop({ neutral_argon_density_m3 })}
              />
            </Field>
            <Field label="光程 L (m)">
              <NumberInput
                value={pop.line_of_sight_m}
                {...inputBounds(ReducedCRTransientPopulationSpecBounds.line_of_sight_m)}
                step={0.01}
                onChange={(line_of_sight_m) => updatePop({ line_of_sight_m })}
              />
            </Field>
            <Field label="时间轴节点 time_s (逗号分隔, s)">
              <input
                key={`tr-t-${templateId}-${pop.time_s.join(',')}`}
                type="text"
                defaultValue={pop.time_s.join(', ')}
                onBlur={(e) => updateWaveform('time_s', e.target.value)}
                className="workbench-input w-full font-mono text-xs"
              />
              {waveformErrors.time_s && <span role="alert">{waveformErrors.time_s}</span>}
            </Field>
            <Field label="电子温度波形 T_e(t) (eV)">
              <input
                key={`tr-te-${templateId}-${pop.electron_temperature_eV.join(',')}`}
                type="text"
                defaultValue={pop.electron_temperature_eV.join(', ')}
                onBlur={(e) => updateWaveform('electron_temperature_eV', e.target.value)}
                className="workbench-input w-full font-mono text-xs"
              />
              {waveformErrors.electron_temperature_eV && <span role="alert">{waveformErrors.electron_temperature_eV}</span>}
            </Field>
            <Field label="电子密度波形 n_e(t) (m⁻³)">
              <input
                key={`tr-ne-${templateId}-${pop.electron_density_m3.join(',')}`}
                type="text"
                defaultValue={pop.electron_density_m3.join(', ')}
                onBlur={(e) => updateWaveform('electron_density_m3', e.target.value)}
                className="workbench-input w-full font-mono text-xs"
              />
              {waveformErrors.electron_density_m3 && <span role="alert">{waveformErrors.electron_density_m3}</span>}
            </Field>
          </div>
        )}
      </div>

      {/* Section C: Radiation, Transfer & Numerical Options (all 7 operators, aligned with C02 matrix) */}
      <div className="space-y-3 border-t border-slate-100 pt-4">
        <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500">
          辐射展宽、光子能量口径与数值选项（RadiationStructureSpec · NumericalSynthesisOptions）
        </h3>

        {isBoltzmann && (
          <div className="space-y-3">
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
              <Field label="展宽机制">
                <SelectInput<'doppler_gas_temperature' | 'physical_plasma' | 'manual'>
                  value={(rad.broadening_mode ?? 'doppler_gas_temperature') as 'doppler_gas_temperature' | 'physical_plasma' | 'manual'}
                  options={[
                    ...(isSpeciesGeneral ? [] : [{ value: 'doppler_gas_temperature' as const, label: '热多普勒展宽 (T_g)' }]),
                    ...(!isSpeciesGeneral || hasCatalogPhysicsData
                      ? [{ value: 'physical_plasma' as const, label: '物理等离子体展宽 (多普勒+自然+vdW+斯塔克)' }]
                      : []),
                    { value: 'manual', label: '手动线宽 (manual)' },
                  ]}
                  onChange={handleBroadeningModeChange}
                />
              </Field>
              {rad.broadening_mode !== 'manual' && (
                <Field label="气体温度 T_g (K)">
                  <NumberInput
                    value={rad.gas_temperature_K ?? null}
                    min={RadiationStructureSpecBounds.gas_temperature_K.minimum}
                    max={RadiationStructureSpecBounds.gas_temperature_K.maximum}
                    step={10}
                    onChange={(gas_temperature_K) => updateRad({ gas_temperature_K })}
                  />
                </Field>
              )}
              {rad.broadening_mode === 'manual' && (
                <Field label="手动高斯展宽 σ (pm)">
                  <NumberInput
                    value={rad.gaussian_sigma_m == null ? null : rad.gaussian_sigma_m * 1e12}
                    min={RadiationStructureSpecBounds.gaussian_sigma_m.minimum}
                    step={1}
                    onChange={(pm) => updateRad({ gaussian_sigma_m: pm * 1e-12 })}
                  />
                </Field>
              )}
              {rad.broadening_mode !== 'physical_plasma' && (
                <Field label="附加洛伦兹半宽 γ (pm)" hint="0 表示纯高斯">
                  <NumberInput
                    value={Number(((rad.lorentz_hwhm_m ?? 0) * 1e12).toPrecision(6))}
                    min={0}
                    max={5000}
                    step={0.5}
                    onChange={(pm) => updateRad({ lorentz_hwhm_m: pm * 1e-12 })}
                  />
                </Field>
              )}
              {(electronRadiationInputs || closureEnforced) && (
                  <Field label="电子密度 n_e (m⁻³)" hint={closureEnforced ? '准中性约束变量，须与显式 Ar⁺ 密度一致。' : undefined}>
                    <NumberInput
                      value={rad.electron_density_m3 ?? null}
                      min={RadiationStructureSpecBounds.electron_density_m3.minimum}
                      max={RadiationStructureSpecBounds.electron_density_m3.maximum}
                      onChange={(electron_density_m3) => updateRad({ electron_density_m3 })}
                    />
                  </Field>
              )}
              {electronRadiationInputs && (
                  <Field label="电子温度 T_e (eV)">
                    <NumberInput
                      value={rad.electron_temperature_eV ?? null}
                      min={RadiationStructureSpecBounds.electron_temperature_eV.exclusiveMinimum}
                      max={RadiationStructureSpecBounds.electron_temperature_eV.maximum}
                      step={0.1}
                      onChange={(electron_temperature_eV) => updateRad({ electron_temperature_eV })}
                    />
                  </Field>
              )}
              <Field label="辐射传输 / 自吸收">
                <SelectInput<'none' | 'boltzmann_lower_levels' | 'explicit_4s_metastable_override'>
                  value={(trans.self_absorption_mode ?? 'none') as 'none' | 'boltzmann_lower_levels' | 'explicit_4s_metastable_override'}
                  options={[
                    { value: 'none', label: '光学薄（无自吸收）' },
                    ...(!isSpeciesGeneral || canSpeciesSelfAbsorb
                      ? [{ value: 'boltzmann_lower_levels' as const, label: '均匀平板自吸收（下态玻尔兹曼）' }]
                      : []),
                    ...(isSpeciesGeneral ? [] : [{
                      value: 'explicit_4s_metastable_override' as const,
                      label: '均匀平板自吸收（显式 4s 亚稳态密度）',
                    }]),
                  ]}
                  onChange={handleSelfAbsorptionChange}
                />
              </Field>
              {trans.self_absorption_mode === 'explicit_4s_metastable_override' && (
                <Field label="4s 亚稳态总密度 n_4s (m⁻³)" hint="仅适用于空气波长宽波段表">
                  <NumberInput
                    value={trans.metastable_4s_density_m3 ?? null}
                    min={TransferModelSpecBounds.metastable_4s_density_m3.minimum}
                    max={TransferModelSpecBounds.metastable_4s_density_m3.maximum}
                    onChange={(metastable_4s_density_m3) => updateTransfer({ metastable_4s_density_m3 })}
                  />
                </Field>
              )}
              {(pop.kind === 'boltzmann_upper_column' || isSpeciesGeneral) &&
                ((trans.self_absorption_mode ?? 'none') !== 'none' || Boolean(rad.include_continuum)) && (
                  <Field label="传输光程 L (m)" hint="自吸收或连续谱需要显式光程">
                    <NumberInput
                      value={trans.line_of_sight_m ?? null}
                      min={TransferModelSpecBounds.line_of_sight_m.exclusiveMinimum}
                      max={TransferModelSpecBounds.line_of_sight_m.maximum}
                      step={0.01}
                      onChange={(line_of_sight_m) => updateTransfer({ line_of_sight_m })}
                    />
                  </Field>
                )}
              <Field label="光子能量约定">
                <SelectInput
                  value={(rad.photon_energy_convention ?? 'level_energy_difference') as 'level_energy_difference' | 'hc_over_tabulated_wavelength'}
                  options={PHOTON_ENERGY_OPTIONS}
                  onChange={(photon_energy_convention) => updateRad({ photon_energy_convention })}
                />
              </Field>
            </div>

            {rad.broadening_mode === 'physical_plasma' && (
              <div className="flex flex-wrap gap-4 text-xs text-slate-700">
                <label className="flex items-center gap-1.5">
                  <input
                    type="checkbox"
                    checked={rad.include_natural_broadening ?? true}
                    onChange={(e) => updateRad({ include_natural_broadening: e.target.checked })}
                  />
                  自然展宽
                </label>
                <label className="flex items-center gap-1.5">
                  <input
                    type="checkbox"
                    checked={rad.include_vdw_broadening ?? true}
                    onChange={(e) => updateRad({ include_vdw_broadening: e.target.checked })}
                  />
                  范德华展宽 (vdW)
                </label>
                <label className="flex items-center gap-1.5">
                  <input
                    type="checkbox"
                    checked={rad.include_stark_broadening ?? RadiationStructureSpecDefaults.include_stark_broadening}
                    onChange={(e) => {
                      const include_stark_broadening = e.target.checked
                      const keepElectron = include_stark_broadening || continuumActive
                      updateRad({
                        include_stark_broadening,
                        electron_density_m3: keepElectron || closureEnforced ? rad.electron_density_m3 : null,
                        electron_temperature_eV: keepElectron ? rad.electron_temperature_eV : null,
                      })
                    }}
                  />
                  斯塔克展宽 (Stark)
                </label>
              </div>
            )}

            <div className="flex flex-wrap items-center gap-4 text-xs text-slate-700">
              {(!isSpeciesGeneral || canSpeciesContinuum) && (
                <label className="flex items-center gap-2">
                  <input
                    type="checkbox"
                    checked={Boolean(rad.include_continuum)}
                    onChange={(e) => handleContinuumToggle(e.target.checked)}
                  />
                  启用电子–离子连续谱 (free-free + free-bound)
                </label>
              )}
              {isSpeciesGeneral && !canSpeciesContinuum && (
                <span className="text-[11px] text-slate-600">
                  通用物种连续谱需目录 physics_data 与粒子库存；当前目录配置不满足，选项已隐藏。
                </span>
              )}
              {rad.include_continuum && (
                <>
                  <label className="flex items-center gap-1.5">
                    <input
                      type="checkbox"
                      checked={freeFree}
                      onChange={(e) => {
                        if (!e.target.checked && !freeBound) handleContinuumToggle(false)
                        else updateRad({
                          include_free_free: e.target.checked,
                          continuum_gaunt_ff: e.target.checked ? rad.continuum_gaunt_ff : RadiationStructureSpecDefaults.continuum_gaunt_ff,
                        })
                      }}
                    />
                    自由–自由 (ff)
                  </label>
                  <label className="flex items-center gap-1.5">
                    <input
                      type="checkbox"
                      checked={freeBound}
                      onChange={(e) => {
                        if (!e.target.checked && !freeFree) handleContinuumToggle(false)
                        else updateRad({
                          include_free_bound: e.target.checked,
                          continuum_biberman_xi_fb: e.target.checked ? rad.continuum_biberman_xi_fb : RadiationStructureSpecDefaults.continuum_biberman_xi_fb,
                        })
                      }}
                    />
                    自由–束缚 (fb)
                  </label>
                </>
              )}
            </div>

            {rad.include_continuum && !isSpeciesGeneral && (
              <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                {freeFree && <Field label="自由–自由 Gaunt 因子 g_ff">
                  <NumberInput
                    value={rad.continuum_gaunt_ff ?? RadiationStructureSpecDefaults.continuum_gaunt_ff}
                    min={RadiationStructureSpecBounds.continuum_gaunt_ff.minimum}
                    max={RadiationStructureSpecBounds.continuum_gaunt_ff.maximum}
                    step={0.1}
                    onChange={(continuum_gaunt_ff) => updateRad({ continuum_gaunt_ff })}
                  />
                </Field>}
                {freeBound && <Field label="自由–束缚 Biberman 因子 ξ_fb">
                  <NumberInput
                    value={rad.continuum_biberman_xi_fb ?? RadiationStructureSpecDefaults.continuum_biberman_xi_fb}
                    min={RadiationStructureSpecBounds.continuum_biberman_xi_fb.minimum}
                    max={RadiationStructureSpecBounds.continuum_biberman_xi_fb.maximum}
                    step={0.1}
                    onChange={(continuum_biberman_xi_fb) => updateRad({ continuum_biberman_xi_fb })}
                  />
                </Field>}
              </div>
            )}
            {rad.include_continuum && isSpeciesGeneral && (
              <p className="text-[11px] text-slate-600">
                连续谱参数 g_ff / ξ_fb 来自物种目录 physics_data.continuum_data，不在前端覆盖全局默认值。
              </p>
            )}
          </div>
        )}

        {pop.kind === 'reduced_cr_steady' && (
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <Field label="本征高斯展宽 σ (pm)">
              <NumberInput
                value={rad.gaussian_sigma_m == null ? null : rad.gaussian_sigma_m * 1e12}
                min={RadiationStructureSpecBounds.gaussian_sigma_m.minimum}
                step={1}
                onChange={(pm) => updateRad({ gaussian_sigma_m: pm * 1e-12 })}
              />
            </Field>
            <Field label="附加洛伦兹半宽 γ (pm)">
              <NumberInput
                value={Number(((rad.lorentz_hwhm_m ?? 0) * 1e12).toPrecision(6))}
                min={RadiationStructureSpecBounds.lorentz_hwhm_m.minimum}
                step={0.5}
                onChange={(pm) => updateRad({ lorentz_hwhm_m: pm * 1e-12 })}
              />
            </Field>
            <Field label="光子能量约定">
              <SelectInput
                value={(rad.photon_energy_convention ?? 'hc_over_tabulated_wavelength') as 'level_energy_difference' | 'hc_over_tabulated_wavelength'}
                options={PHOTON_ENERGY_OPTIONS}
                onChange={(photon_energy_convention) => updateRad({ photon_energy_convention })}
              />
            </Field>
            <Field label="源谱网格点数（可选）" hint="留空时按采样分辨率自动确定">
              <NumberInput
                value={numericalOptions.source_grid_points ?? null}
                min={NumericalSynthesisOptionsBounds.source_grid_points.minimum}
                max={NumericalSynthesisOptionsBounds.source_grid_points.maximum}
                step={1}
                onChange={(pts) =>
                  onChangeNumericalOptions({
                    ...numericalOptions,
                    source_grid_points: pts,
                  })
                }
              />
            </Field>
            {numericalOptions.source_grid_points != null && <button type="button" className="workbench-secondary" onClick={() => onChangeNumericalOptions({ ...numericalOptions, source_grid_points: null })}>
              恢复自动网格
            </button>}
          </div>
        )}

        {(pop.kind === 'molecular_rotational_boltzmann' ||
          pop.kind === 'prescribed_ar_n2_superposition') && (
          <div className="grid gap-3 sm:grid-cols-3">
            <Field label="分子线型高斯展宽 σ (pm)">
              <NumberInput
                value={rad.gaussian_sigma_m == null ? null : rad.gaussian_sigma_m * 1e12}
                min={RadiationStructureSpecBounds.gaussian_sigma_m.minimum}
                step={1}
                onChange={(pm) => updateRad({ gaussian_sigma_m: pm * 1e-12 })}
              />
            </Field>
            <Field label="附加洛伦兹半宽 γ (pm)">
              <NumberInput
                value={Number(((rad.lorentz_hwhm_m ?? 0) * 1e12).toPrecision(6))}
                min={RadiationStructureSpecBounds.lorentz_hwhm_m.minimum}
                step={0.5}
                onChange={(pm) => updateRad({ lorentz_hwhm_m: pm * 1e-12 })}
              />
            </Field>
            <Field label="最大转动量子数 J_max（可选）" hint="留空时按温度自动截断">
              <NumberInput
                value={rad.max_rotational_quantum ?? null}
                min={RadiationStructureSpecBounds.max_rotational_quantum.minimum}
                max={RadiationStructureSpecBounds.max_rotational_quantum.maximum}
                step={1}
                onChange={(jmax) =>
                  updateRad({ max_rotational_quantum: jmax })
                }
              />
            </Field>
            {rad.max_rotational_quantum != null && <button type="button" className="workbench-secondary" onClick={() => updateRad({ max_rotational_quantum: null })}>
              恢复自动截断
            </button>}
          </div>
        )}

        {pop.kind === 'reduced_cr_transient' && (
          <div className="grid gap-3 sm:grid-cols-3">
            <Field label="光子能量约定">
              <SelectInput
                value={(rad.photon_energy_convention ?? 'hc_over_tabulated_wavelength') as 'level_energy_difference' | 'hc_over_tabulated_wavelength'}
                options={PHOTON_ENERGY_OPTIONS}
                onChange={(photon_energy_convention) => updateRad({ photon_energy_convention })}
              />
            </Field>
            <Field label="ODE 相对容差 (transient_rtol)">
              <NumberInput
                value={numericalOptions.transient_rtol ?? NumericalSynthesisOptionsDefaults.transient_rtol}
                min={NumericalSynthesisOptionsBounds.transient_rtol.exclusiveMinimum}
                max={NumericalSynthesisOptionsBounds.transient_rtol.maximum}
                onChange={(transient_rtol) =>
                  onChangeNumericalOptions({ ...numericalOptions, transient_rtol })
                }
              />
            </Field>
            <Field label="ODE 相对绝对容差 (transient_atol_rel)">
              <NumberInput
                value={numericalOptions.transient_atol_rel ?? NumericalSynthesisOptionsDefaults.transient_atol_rel}
                min={NumericalSynthesisOptionsBounds.transient_atol_rel.exclusiveMinimum}
                max={NumericalSynthesisOptionsBounds.transient_atol_rel.maximum}
                onChange={(transient_atol_rel) =>
                  onChangeNumericalOptions({ ...numericalOptions, transient_atol_rel })
                }
              />
            </Field>
          </div>
        )}
      </div>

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
            disabled={pending || Boolean(eedfJsonError) || Object.values(waveformErrors).some(Boolean)}
            onClick={onCheckCompatibility}
            className="workbench-secondary"
          >
            兼容性预检
          </button>
          <button
            type="button"
            disabled={pending || Boolean(eedfJsonError) || Object.values(waveformErrors).some(Boolean)}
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
