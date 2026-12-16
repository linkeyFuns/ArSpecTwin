import type { SourceMode } from '../types/simulation'
import { RunManager } from '../workspaces/RunManager'
import { InstrumentForm } from '../workspaces/virtual/InstrumentForm'
import { ObservationResults } from '../workspaces/virtual/ObservationResults'
import { SourceForm } from '../workspaces/virtual/SourceForm'
import { ParameterSweep } from '../workspaces/virtual/ParameterSweep'
import { cardCls, fieldCls } from '../workspaces/virtual/styles'
import { useVirtualLab } from '../workspaces/virtual/useVirtualLab'

export type VirtualLabView = 'source' | 'instrument' | 'results' | 'sweep' | 'hidden'

interface VirtualInstrumentLabProps {
  view: VirtualLabView
  broadband: boolean
  setBroadband: (selected: boolean) => void
  openInstrument: () => void
  openResults: () => void
  openSource: () => void
}

export function VirtualInstrumentLab({
  view, broadband, setBroadband, openInstrument, openResults, openSource,
}: VirtualInstrumentLabProps) {
  const { source, instrument, page, sweep } = useVirtualLab()
  const {
    presets, speciesMode, capability, onSpeciesChange, physicsResult, observeResult,
    physicsIsCurrent, error, message,
  } = page

  if (view === 'hidden') return null
  if (view === 'sweep') return <ParameterSweep {...sweep} openSource={openSource} />

  return (
    <div className="grid gap-4">
      {view === 'results' && <RunManager source={physicsResult} observation={observeResult} />}
      {view === 'source' && (
        <label className="workbench-card grid gap-2 text-sm font-semibold" htmlFor="source-model">
          物种与物理模型
          <select id="source-model" className={fieldCls} value={broadband ? 'broadband_ar_i' : speciesMode}
            onChange={(event) => {
              const selected = event.target.value
              setBroadband(selected === 'broadband_ar_i')
              if (selected !== 'broadband_ar_i' && selected !== speciesMode) onSpeciesChange(selected as SourceMode)
            }}>
            {presets?.scientific_presets?.map((preset) => {
              const config = presets.workbench_presets?.find((item) => item.preset_id === preset.preset_id)
              return (
                <option key={preset.preset_id} value={preset.preset_id} disabled={!config?.available}>
                  {preset.label}{config?.available ? '' : '（本地数据未就绪）'}
                </option>
              )
            })}
            <option value="broadband_ar_i">Ar I 宽波段辐射（连续谱与自吸收）</option>
          </select>
          {!broadband && capability && (
            <span className="text-xs font-normal text-slate-600">
              {capability.computable_transitions} · {capability.evidence_level}
              {capability.review_status === 'unreviewed' ? ' · 未审核' : ''}
            </span>
          )}
        </label>
      )}
      {view === 'instrument' && (
        <section className={cardCls}>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="text-sm font-semibold">当前物理源谱</h2>
              <p className="mt-1 text-xs text-slate-600">
                {physicsIsCurrent ? '可复用缓存' : physicsResult ? '参数已修改，需重新计算' : '尚未计算'}
                {physicsResult ? ` · ${physicsResult.physics_cache_id}` : ''}
              </p>
            </div>
            <button type="button" onClick={openSource} className="workbench-secondary">
              编辑物理条件
            </button>
          </div>
        </section>
      )}

      {!(view === 'source' && broadband) && <>
      <div className="grid gap-4">
        {view === 'source' && <SourceForm {...source} openInstrument={openInstrument} openResults={openResults} />}
        {view === 'instrument' && <InstrumentForm {...instrument} openResults={openResults} />}
      </div>

      {view === 'results' && !physicsResult && !observeResult && (
        <section className={cardCls}>
          <p className="text-sm text-slate-600">当前会话还没有源谱或虚拟观测结果。</p>
          <button type="button" onClick={openSource} className="workbench-secondary mt-3">
            开始科学模拟
          </button>
        </section>
      )}
      {error && (
        <div className="rounded border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
          {error}
        </div>
      )}
      {message && (
        <div className="rounded border border-emerald-200 bg-emerald-50 px-3 py-2 text-xs text-emerald-800">
          {message}
        </div>
      )}

      <ObservationResults physicsResult={physicsResult}
        visibleObservation={view === 'source' ? null : observeResult}
        physicsIsCurrent={physicsIsCurrent} showArtifacts={view === 'instrument'} />
      </>}
    </div>
  )
}
