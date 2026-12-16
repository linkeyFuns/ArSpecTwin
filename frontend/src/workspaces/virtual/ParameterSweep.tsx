import { useState, type FormEvent } from 'react'
import { requestJson } from '../../api/client'
import type { ApiSchemas } from '../../types/api.generated'
import type { VirtualLabState } from './useVirtualLab'

type SweepResult = ApiSchemas['WorkbenchSweepResponse']
type SweepProps = VirtualLabState['sweep'] & { openSource: () => void }

const parameterLabel = {
  excitation_temperature_eV: '激发温度',
  n2_rotational_temperature_K: '转动温度',
}

export function ParameterSweep({ physics, candidates, parameter, quantities, openSource }: SweepProps) {
  const [text, setText] = useState('')
  const [selected, setSelected] = useState<string[]>([])
  const [error, setError] = useState<string | null>(null)
  const [pending, setPending] = useState(false)
  const [saveArtifacts, setSaveArtifacts] = useState(true)
  const [result, setResult] = useState<SweepResult | null>(null)
  const instruments = candidates.filter(({ kind }) => kind !== 'ideal_spectrum')
  const unit = quantities.find(({ field_name }) => field_name === parameter)?.unit

  async function execute(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!parameter) return
    setPending(true)
    setError(null)
    setResult(null)
    try {
      const start = physics.source_min_nm
      const stop = physics.source_max_nm
      if (start === undefined || stop === undefined) throw new Error('请先选择源谱波段。')
      const values = text.trim().split(/[\s,，]+/).map(Number)
      if (!text.trim() || values.some((value) => !Number.isFinite(value))) {
        throw new Error('请输入由逗号或空格分隔的有限数值。')
      }
      const configs = await Promise.all(instruments.filter(({ config_id }) => selected.includes(config_id)).map((instrument) => (
        requestJson('POST /api/scene-lab/virtual/adapt-instrument-window', {
          body: { source_min_nm: start, source_max_nm: stop, instrument },
        })
      )))
      setResult(await requestJson('POST /api/scene-lab/virtual/sweep', {
        body: { physics, parameter, values, instruments: configs, save_artifacts: saveArtifacts },
      }))
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setPending(false)
    }
  }

  return (
    <section className="workbench-card space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-sm font-semibold">物理状态 × 仪器配置</h2>
        <button type="button" onClick={openSource} className="workbench-secondary">编辑物理条件</button>
      </div>
      {!parameter ? <p className="text-sm text-slate-600">当前源谱未开放参数扫描。请选择 Ar 玻尔兹曼或 N₂ 分子带模型。</p> : (
        <form onSubmit={execute} className="space-y-4">
          <label className="grid gap-1.5 text-sm">
            {parameterLabel[parameter]}{unit ? ' / ' + unit : ''}
            <input className="workbench-input" value={text} onChange={(event) => setText(event.target.value)}
              placeholder="输入多个值，用逗号或空格分隔" required />
          </label>
          <fieldset className="space-y-2 text-sm" disabled={pending}>
            <legend className="mb-2 font-medium">仪器预设</legend>
            {instruments.map((item) => (
              <label key={item.config_id} className="flex items-center gap-2">
                <input type="checkbox" checked={selected.includes(item.config_id)}
                  onChange={(event) => {
                    const checked = event.target.checked
                    setSelected((previous) => checked ? [...previous, item.config_id] : previous.filter((id) => id !== item.config_id))
                  }} />
                {item.label}
              </label>
            ))}
          </fieldset>
          <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" checked={saveArtifacts} disabled={pending}
              onChange={(event) => setSaveArtifacts(event.target.checked)} />
            归档扫描数据集
          </label>
          <button type="submit" className="workbench-secondary disabled:opacity-50" disabled={pending || !selected.length}>
            {pending ? '扫描中…' : '运行扫描'}
          </button>
        </form>
      )}
      {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
      {result && (
        <div className="space-y-2 text-sm">
          <p role="status">
            {result.physical_synthesis_count} 次物理合成 · {result.total_observations} 组观测 ·
            分组泄漏审计{result.leakage_audit.passed ? '通过' : '未通过'}
          </p>
          <ul className="space-y-1 font-mono text-xs text-slate-700">
            {result.records.map((item) => (
              <li key={item.record_id}>{item.physical_group_id} · {item.instrument_config_id} · {item.split}</li>
            ))}
          </ul>
          {result.run_id && (
            <div className="flex flex-wrap items-center gap-3 text-xs">
              <span>已归档 <span className="font-mono">{result.run_id}</span></span>
              {Object.entries(result.artifacts ?? {}).map(([name, url]) => (
                <a key={name} href={url} download className="text-[#184b54] underline">{name}</a>
              ))}
            </div>
          )}
        </div>
      )}
    </section>
  )
}
