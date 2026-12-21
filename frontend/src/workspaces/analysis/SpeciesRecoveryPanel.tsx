import { useWorkbench } from '../../hooks/useWorkbench.ts'
import { Field, NumberInput, SelectInput } from '../../components/forms/Field.tsx'
import { ErrorAlert, InfoBadge, MetricCard } from '../../components/shared/StatusBanner.tsx'
import { formatFixed, formatSci } from '../../utils/format.ts'

export function SpeciesRecoveryPanel() {
  const { state, controller } = useWorkbench()
  const { scientificModel, analysis } = state
  const recovery = analysis.speciesRecovery
  const spec = scientificModel.spec
  const pop = spec?.population_model
  const boltzmannComponents = pop && pop.kind === 'species_independent_population'
    ? pop.components.filter((component) => component.kind === 'boltzmann_upper_column')
    : []
  const availableSpecies = boltzmannComponents.map((component) => component.species_id)
  const selectedSpecies = availableSpecies.includes(recovery.draft.species_id)
    ? recovery.draft.species_id
    : (availableSpecies[0] ?? '')
  const catalogId = spec?.species_catalog?.catalog_id ?? null
  const catalogSources = spec?.species_catalog?.sources ?? []
  const supported = Boolean(spec) && availableSpecies.length > 0 && recovery.status !== 'pending'
  const result = recovery.result

  const run = () => {
    if (!spec || !selectedSpecies) return
    void controller.runSpeciesRecovery({ ...recovery.draft, species_id: selectedSpecies })
  }

  return (
    <div className="space-y-5">
      <div className="workbench-card space-y-4">
        <div>
          <h2 className="text-sm font-semibold text-slate-900">通用物种单组分 Boltzmann 合成恢复</h2>
          <p className="mt-0.5 text-xs text-slate-600">
            复用当前「科学模拟」ScientificModelSpec 中的物种目录与给定布居，在合成闭环中恢复单一
            boltzmann_upper_column 组分的 T_exc 与上态柱密度（/api/diagnostics/species-recovery）。
            不是自洽动力学、真实原子数据或实验验证（E4–E6）。
          </p>
        </div>

        {!spec ? (
          <p className="rounded border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">
            当前尚无 ScientificModelSpec；请先在「科学模拟」选择物种目录模板。
          </p>
        ) : availableSpecies.length === 0 ? (
          <p className="rounded border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">
            当前模型没有 boltzmann_upper_column 组分。请在「科学模拟」选用通用物种合成基准模板
            （如 Al I/Al II 或 Cu I/Cu II）后再使用恢复诊断。
          </p>
        ) : (
          <>
            <div className="rounded-md border border-slate-200 bg-slate-50/80 p-3 text-xs text-slate-700">
              <div className="font-medium text-slate-800">
                当前目录：{catalogId ?? '无（当前模型不是统一物种目录模型）'}
              </div>
              <div className="mt-1 flex flex-wrap gap-2">
                {catalogSources.map((source) => (
                  <InfoBadge
                    key={source.source_id}
                    tone={source.scientific_review_status === 'synthetic_fixture' ? 'warn' : 'ok'}
                  >
                    {source.source_id} · {source.scientific_review_status ?? 'unknown'} ·{' '}
                    {source.license_status}
                  </InfoBadge>
                ))}
                {catalogSources.length === 0 && <span className="text-slate-500">无目录来源记录</span>}
              </div>
            </div>

            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
              <Field label="恢复目标物种">
                <SelectInput
                  value={selectedSpecies}
                  options={availableSpecies.map((speciesId) => ({
                    value: speciesId, label: speciesId,
                  }))}
                  onChange={(species_id) => controller.editSpeciesRecovery({ species_id })}
                />
              </Field>
              <Field label="合成真值 T_exc (eV)">
                <NumberInput
                  value={recovery.draft.true_excitation_temperature_eV}
                  min={0.11}
                  max={20}
                  step={0.05}
                  onChange={(true_excitation_temperature_eV) => {
                    if (true_excitation_temperature_eV != null) {
                      controller.editSpeciesRecovery({ true_excitation_temperature_eV })
                    }
                  }}
                />
              </Field>
              <Field label="合成真值 N_upper (m⁻²)">
                <NumberInput
                  value={recovery.draft.true_total_upper_column_density_m2}
                  min={1e-6}
                  max={1e26}
                  onChange={(true_total_upper_column_density_m2) => {
                    if (true_total_upper_column_density_m2 != null) {
                      controller.editSpeciesRecovery({ true_total_upper_column_density_m2 })
                    }
                  }}
                />
              </Field>
              <Field label="最大评估次数">
                <NumberInput
                  value={recovery.draft.max_evaluations}
                  min={5}
                  max={600}
                  step={1}
                  onChange={(max_evaluations) => {
                    if (max_evaluations != null) controller.editSpeciesRecovery({ max_evaluations })
                  }}
                />
              </Field>
              <Field label="初值 T_exc (eV)">
                <NumberInput
                  value={recovery.draft.initial_excitation_temperature_eV}
                  min={0.11}
                  max={20}
                  step={0.05}
                  onChange={(initial_excitation_temperature_eV) => {
                    if (initial_excitation_temperature_eV != null) {
                      controller.editSpeciesRecovery({ initial_excitation_temperature_eV })
                    }
                  }}
                />
              </Field>
              <Field label="初值 N_upper (m⁻²)">
                <NumberInput
                  value={recovery.draft.initial_total_upper_column_density_m2}
                  min={1e-6}
                  max={1e26}
                  onChange={(initial_total_upper_column_density_m2) => {
                    if (initial_total_upper_column_density_m2 != null) {
                      controller.editSpeciesRecovery({ initial_total_upper_column_density_m2 })
                    }
                  }}
                />
              </Field>
            </div>

            <div className="flex flex-wrap items-center gap-3">
              <button
                type="button"
                disabled={!supported}
                onClick={run}
                className="rounded-md bg-[#184b54] px-4 py-1.5 text-sm font-medium text-white hover:bg-[#133b42] disabled:opacity-50"
              >
                {recovery.status === 'pending' ? '通用物种合成恢复计算中…' : '运行通用物种合成恢复'}
              </button>
              <span className="text-[11px] text-amber-800">
                恢复结果仅用于合成方法验证；不终止/不触发真实放电或实验标定。
              </span>
            </div>
          </>
        )}
      </div>

      <ErrorAlert message={recovery.error} />
      {recovery.status === 'stale' && (
        <p role="status" className="workbench-card text-xs">科学配置已修改，旧恢复结果已失效，请重新运行。</p>
      )}

      {result && (
        <div className="workbench-card space-y-4">
          <div className="flex flex-wrap items-center gap-2">
            <h3 className="text-sm font-semibold text-slate-900">通用物种恢复结果</h3>
            <InfoBadge tone={result.status === 'fitted' ? 'ok' : 'blocked'}>
              {result.status === 'fitted' ? 'fitted' : 'blocked'}
            </InfoBadge>
            <InfoBadge tone={result.evidence_level === 'E3' ? 'warn' : 'ok'}>
              {result.evidence_level}
            </InfoBadge>
            <InfoBadge tone={result.synthetic_test_only ? 'warn' : 'ok'}>
              {result.synthetic_test_only ? '合成夹具' : '已准入来源'}
            </InfoBadge>
            <InfoBadge>simulation_assumption_only</InfoBadge>
            <InfoBadge>experimental_validation=false</InfoBadge>
          </div>

          {result.status === 'blocked' && (
            <div className="rounded-md border border-amber-300 bg-amber-50 p-3 text-xs text-amber-900">
              <div className="font-medium">恢复被拒诊（reason_code: {result.reason_code ?? 'unknown'}）</div>
              {result.blocking_reasons.length > 0 && (
                <ul className="mt-1 list-disc pl-5">
                  {result.blocking_reasons.map((reason) => <li key={reason}>{reason}</li>)}
                </ul>
              )}
            </div>
          )}

          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <MetricCard
              label="真值 / 拟合 T_exc (eV)"
              value={`${formatFixed(result.true_excitation_temperature_eV, 3)} / ${formatFixed(result.fitted_excitation_temperature_eV, 3)}`}
              sub={`初值 ${formatFixed(result.initial_excitation_temperature_eV, 3)} eV`}
            />
            <MetricCard
              label="真值 / 拟合 N_upper (m⁻²)"
              value={`${formatSci(result.true_total_upper_column_density_m2)} / ${formatSci(result.fitted_total_upper_column_density_m2)}`}
              sub={`初值 ${formatSci(result.initial_total_upper_column_density_m2)}`}
            />
            <MetricCard
              label="目标函数 / 评估次数"
              value={formatSci(result.objective)}
              sub={`${result.evaluations} 次`}
            />
            <MetricCard
              label="物种 / 传输模式"
              value={result.species_id}
              sub={`${result.catalog_id ?? '无目录 ID'} · ${result.transfer_mode}`}
            />
          </div>

          <div className="rounded-md border border-slate-200 bg-slate-50/70 p-3 text-xs">
            <h4 className="font-semibold text-slate-800">来源限制与显式限制声明</h4>
            <ul className="mt-1.5 list-disc space-y-1 pl-5 text-slate-700">
              {result.explicit_limitations.map((item) => <li key={item}>{item}</li>)}
            </ul>
            <p className="mt-2 text-[11px] text-slate-600">
              synthetic_recovery_only 用于合成方法验证；不是自洽等离子体动力学、真实原子数据或实验验证
              （E4–E6）。拟合仅针对单一 boltzmann_upper_column 组分，不改变其余组分与目录来源。
            </p>
          </div>
        </div>
      )}
    </div>
  )
}
