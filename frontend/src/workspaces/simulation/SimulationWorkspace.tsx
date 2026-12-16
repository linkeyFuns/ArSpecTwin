import { useWorkbench } from '../../hooks/useWorkbench.ts'
import { ErrorAlert, InfoBadge } from '../../components/shared/StatusBanner.tsx'
import { ModelSpecForm } from './ModelSpecForm.tsx'
import { SourceResultView } from './SourceResultView.tsx'

export function SimulationWorkspace({
  onOpenVirtualExperiments,
}: {
  onOpenVirtualExperiments: () => void
}) {
  const { state, controller } = useWorkbench()
  const { scientificModel } = state

  if (!scientificModel.spec) {
    return (
      <div className="workbench-card space-y-2 text-sm text-slate-600">
        <ErrorAlert message={scientificModel.error} />
        {!scientificModel.error && <p>正在从后端加载科学模型预设与能力目录…</p>}
      </div>
    )
  }

  return (
    <div className="space-y-5">
      <ErrorAlert message={scientificModel.error} />

      <ModelSpecForm
        templateId={scientificModel.templateId}
        templates={scientificModel.presetTemplates}
        spec={scientificModel.spec}
        saveArtifacts={scientificModel.saveArtifacts}
        pending={scientificModel.pending}
        onSelectTemplate={(id) => void controller.loadPresetTemplate(id)}
        onChangeSpec={(spec) => controller.updateScientificSpec(spec)}
        onToggleSave={(save) => controller.setSourceSaveArtifacts(save)}
        onCheckCompatibility={() => void controller.checkCompatibility()}
        onSynthesize={() => void controller.synthesizeSource()}
      />

      {scientificModel.compatibility && (
        <div className="workbench-card space-y-2 text-xs">
          <div className="flex items-center gap-2">
            <InfoBadge tone={scientificModel.compatibility.compatible ? 'ok' : 'blocked'}>
              {scientificModel.compatibility.compatible ? '兼容性预检通过' : '兼容性预检阻塞'}
            </InfoBadge>
            <span className="font-mono text-slate-600">
              {scientificModel.compatibility.capability_id}
            </span>
            {scientificModel.compatibility.effective_wavelength_domain_nm && (
              <span className="text-slate-500">
                有效波段交集：{scientificModel.compatibility.effective_wavelength_domain_nm.join(' – ')} nm
              </span>
            )}
          </div>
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
