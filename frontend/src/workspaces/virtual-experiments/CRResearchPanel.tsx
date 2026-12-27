import { useState, type FormEvent } from 'react'
import type { ApiResponse } from '../../api/generated/api.generated.ts'
import { coupledCrApi } from '../../api/services/coupledCr.ts'
import { Field } from '../../components/forms/Field.tsx'
import { ErrorAlert } from '../../components/shared/StatusBanner.tsx'

type ResearchResult = ApiResponse<'POST /api/scene-lab/virtual/coupled-cr/research'>

const statusLabels: Record<string, string> = {
  PRIMARY_APPLICABILITY_DOMAIN_CONVERGED: '有限适用域内',
  SCANNED_RESTRICTED_WITH_EXPLICIT_ERROR_BOUNDS: '受限计算',
  OUT_OF_SCANNED_DOMAIN_NOT_CONVERGED: '域外探索',
  VARIANT_OR_MODEL_HAS_NO_DOMAIN_EVIDENCE: '尚无适用域证据',
}

export function CRResearchPanel() {
  const [mode, setMode] = useState<'fixed_ne' | 'quasineutral'>('fixed_ne')
  const [result, setResult] = useState<ResearchResult | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [pending, setPending] = useState(false)

  async function run(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const fields = new FormData(event.currentTarget)
    const number = (name: string) => Number(fields.get(name))
    setPending(true)
    setError(null)
    setResult(null)
    try {
      setResult(await coupledCrApi.research({
        model_id: String(fields.get('model')),
        mode,
        te_eV: number('te'),
        ne_m3: mode === 'fixed_ne' ? number('ne') : null,
        total_ar_m3: number('total'),
        min_nm: number('min'),
        max_nm: number('max'),
        instrument_fwhm_nm: number('fwhm'),
        include_lines: true,
      }))
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : '理论光谱计算失败')
    } finally {
      setPending(false)
    }
  }

  function download(data: ResearchResult) {
    const url = URL.createObjectURL(new Blob([JSON.stringify(data)], { type: 'application/json' }))
    const anchor = document.createElement('a')
    anchor.href = url
    anchor.download = `${data.model_id}-${data.observation_identity.slice(0, 12)}.json`
    anchor.click()
    window.setTimeout(() => URL.revokeObjectURL(url), 1000)
  }

  return (
    <details className="workbench-card space-y-3">
      <summary className="cursor-pointer font-medium">登记模型的氩理论光谱</summary>
      <p className="text-xs text-slate-600">使用本机核验资产。导出本征光谱、虚拟仪器期望计数与完整谱线。</p>
      <form onSubmit={run} onChange={() => setResult(null)} className="space-y-3">
        <fieldset disabled={pending} className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <Field label="科研模型">
            <select name="model" defaultValue="crv12_306state" className="workbench-input">
              <option value="crv12_306state">CR v1.2 · 306 态参考</option>
              <option value="crv13_m10_explicit_560">CR v1.3 M10 · 560 态候选</option>
            </select>
          </Field>
          <Field label="电子密度模式">
            <select name="mode" className="workbench-input" value={mode}
              onChange={(e) => setMode(e.target.value as typeof mode)}>
              <option value="fixed_ne">固定电子密度</option>
              <option value="quasineutral">准中性</option>
            </select>
          </Field>
          <Field label="电子温度（eV）">
            <input name="te" required type="number" min="0.01" step="any" defaultValue="2" className="workbench-input" />
          </Field>
          {mode === 'fixed_ne' && <Field label="电子密度（m⁻³）">
            <input name="ne" required type="number" min="1" step="any" defaultValue="1e18" className="workbench-input" />
          </Field>}
          <Field label="总氩密度（m⁻³）">
            <input name="total" required type="number" min="1" step="any" defaultValue="1e18" className="workbench-input" />
          </Field>
          <Field label="真空波段下限（nm）">
            <input name="min" required type="number" min="200" max="1100" step="any" defaultValue="300" className="workbench-input" />
          </Field>
          <Field label="真空波段上限（nm）">
            <input name="max" required type="number" min="200" max="1100" step="any" defaultValue="900" className="workbench-input" />
          </Field>
          <Field label="仪器线宽 FWHM（nm）">
            <input name="fwhm" required type="number" min="0.01" max="10" step="any" defaultValue="0.2" className="workbench-input" />
          </Field>
        </fieldset>
        <button type="submit" disabled={pending} className="workbench-button">
          {pending ? '计算中…' : '计算理论光谱'}
        </button>
      </form>
      <ErrorAlert message={error} />
      {result && <div className="space-y-2 text-xs" aria-live="polite">
        <p>{result.model_version} · {statusLabels[result.applicability_status] ?? result.applicability_status} · {result.line_count} 条谱线</p>
        <p className="break-all">数据 SHA-256 {result.dataset_sha256}</p>
        <ul className="list-disc pl-4">{result.warnings.map((warning) => <li key={warning}>{warning}</li>)}</ul>
        <button type="button" className="workbench-button" onClick={() => download(result)}>下载结果 JSON</button>
      </div>}
    </details>
  )
}
