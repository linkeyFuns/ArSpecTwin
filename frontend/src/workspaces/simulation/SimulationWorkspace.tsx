import { useWorkbench } from '../../hooks/useWorkbench.ts'
import { ErrorAlert, InfoBadge } from '../../components/shared/StatusBanner.tsx'
import { instrumentMediumMismatch } from '../../utils/instrumentEvidence.ts'
import { ModelSpecForm } from './ModelSpecForm.tsx'
import { SourceResultView } from './SourceResultView.tsx'

export function SimulationWorkspace({
  onOpenVirtualExperiments,
}: {
  onOpenVirtualExperiments: () => void
}) {
  const { state, controller } = useWorkbench()
  const { scientificModel, instrument } = state

  if (!scientificModel.spec) {
    return (
      <div className="workbench-card space-y-2 text-sm text-slate-600">
        <ErrorAlert message={scientificModel.error} />
        {!scientificModel.error && <p>正在从后端加载科学模型预设与能力目录…</p>}
      </div>
    )
  }

  const spec = scientificModel.spec
  const capability =
    scientificModel.capabilities.find((c) => c.preset_id === spec.preset_id) ?? null
  const activeCfg = instrument.activeConfig
  const mediumMismatch = activeCfg !== null && instrumentMediumMismatch(activeCfg, spec.spectral_representation)
  const instrumentWindowMismatch =
    instrument.enabled &&
    activeCfg !== null &&
    (activeCfg.band_min_nm < spec.spectral_representation.source_min_nm ||
      activeCfg.band_max_nm > spec.spectral_representation.source_max_nm ||
      mediumMismatch)

  return (
    <div className="space-y-5">
      <ErrorAlert message={scientificModel.error} />
      <ErrorAlert message={scientificModel.compatibilityError} />
      {scientificModel.sourceStatus === 'stale' && (
        <p role="status" className="workbench-card">源谱结果已过期，请按当前物理配置重新合成。</p>
      )}

      {instrument.syncNotice && (
        <div className="rounded-md border border-sky-200 bg-sky-50 px-3.5 py-2 text-xs text-sky-900">
          {instrument.syncNotice}
        </div>
      )}

      {instrumentWindowMismatch && activeCfg && (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-amber-200 bg-amber-50 px-3.5 py-2 text-xs text-amber-900">
          <span>
            当前启用的虚拟仪器观测窗 [{activeCfg.band_min_nm.toFixed(2)}, {activeCfg.band_max_nm.toFixed(2)}] nm（{activeCfg.wavelength_medium ?? 'vacuum'}）与源谱窗口 [{spec.spectral_representation.source_min_nm}, {spec.spectral_representation.source_max_nm}] nm（{spec.spectral_representation.wavelength_medium ?? 'vacuum'}）未对齐。
          </span>
          <button
            type="button"
            disabled={instrument.pending || mediumMismatch}
            onClick={() => void controller.adaptInstrumentWindowToSource()}
            className="workbench-secondary text-xs"
          >
            {instrument.pending ? '适配中…' : '自动适配仪器观测窗口'}
          </button>
        </div>
      )}

      <ModelSpecForm
        templateId={scientificModel.templateId}
        templates={scientificModel.presetTemplates}
        capability={capability}
        spec={spec}
        numericalOptions={scientificModel.numericalOptions}
        saveArtifacts={scientificModel.saveArtifacts}
        pending={scientificModel.pending}
        onSelectTemplate={(id) => void controller.loadPresetTemplate(id)}
        onChangeSpec={(nextSpec) => controller.updateScientificSpec(nextSpec)}
        onChangeNumericalOptions={(opts) => controller.updateNumericalOptions(opts)}
        onToggleSave={(save) => controller.setSourceSaveArtifacts(save)}
        onCheckCompatibility={() => void controller.checkCompatibility()}
        onSynthesize={() => void controller.synthesizeSource()}
      />

      {scientificModel.compatibility && (
        <div className="workbench-card space-y-2 text-xs">
          <div className="flex flex-wrap items-center gap-2">
            <InfoBadge tone={scientificModel.compatibility.compatible ? 'ok' : 'blocked'}>
              {scientificModel.compatibility.compatible ? '兼容性预检通过' : '兼容性预检阻塞'}
            </InfoBadge>
            <span className="font-mono text-slate-600">
              {scientificModel.compatibility.capability_id}
            </span>
            {scientificModel.compatibility.effective_wavelength_domain_nm && (
              <span className="text-slate-600">
                有效波段交集：{scientificModel.compatibility.effective_wavelength_domain_nm.join(' – ')} nm
              </span>
            )}
          </div>
          {scientificModel.compatibility.stage_domains_nm && (
            <div className="flex flex-wrap gap-x-4 gap-y-1 font-mono text-[11px] text-slate-500">
              {Object.entries(scientificModel.compatibility.stage_domains_nm).map(([stage, dom]) => (
                <span key={stage}>
                  {stage}: [{dom[0]}, {dom[1]}] nm
                </span>
              ))}
            </div>
          )}
          {(scientificModel.compatibility.rejection_reasons ?? []).length > 0 && (
            <ul className="list-disc pl-5 text-red-700">
              {(scientificModel.compatibility.rejection_reasons ?? []).map((r) => (
                <li key={r}>{r}</li>
              ))}
            </ul>
          )}
          {(scientificModel.compatibility.warnings ?? []).length > 0 && (
            <ul className="list-disc pl-5 text-amber-800">
              {(scientificModel.compatibility.warnings ?? []).map((w) => (
                <li key={w}>{w}</li>
              ))}
            </ul>
          )}
        </div>
      )}

      {scientificModel.sourceResult && (
        <SourceResultView
          result={scientificModel.sourceResult}
          onOpenVirtualExperiments={onOpenVirtualExperiments}
        />
      )}
    </div>
  )
}
