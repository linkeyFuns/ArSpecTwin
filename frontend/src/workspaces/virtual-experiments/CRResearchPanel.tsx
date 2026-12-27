import { useEffect, useMemo, useState, type FormEvent } from 'react'
import type { ApiResponse } from '../../api/generated/api.generated.ts'
import { coupledCrApi } from '../../api/services/coupledCr.ts'
import { Field } from '../../components/forms/Field.tsx'
import { ErrorAlert } from '../../components/shared/StatusBanner.tsx'

type ResearchResult = ApiResponse<'POST /api/scene-lab/virtual/coupled-cr/research'>
type ModelCatalog = ApiResponse<'GET /api/scene-lab/virtual/coupled-cr/models'>
type ModelInfo = ModelCatalog['models'][number]

const statusLabels: Record<string, string> = {
  PRIMARY_APPLICABILITY_DOMAIN_CONVERGED: '有限适用域内',
  SCANNED_RESTRICTED_WITH_EXPLICIT_ERROR_BOUNDS: '受限计算（附工况对照差异）',
  OUT_OF_SCANNED_DOMAIN_NOT_CONVERGED: '域外探索',
  VARIANT_OR_MODEL_HAS_NO_DOMAIN_EVIDENCE: '尚无模型专属适用域证据',
}

function sparklinePoints(values: number[], width = 420, height = 72) {
  if (values.length < 2) return ''
  const finite = values.filter((value) => Number.isFinite(value))
  if (finite.length < 2) return ''
  const low = Math.min(...finite)
  const high = Math.max(...finite)
  const span = high - low || 1
  const stride = Math.max(1, Math.ceil(values.length / 600))
  const points: string[] = []
  for (let index = 0; index < values.length; index += stride) {
    const x = (index / (values.length - 1)) * width
    const y = height - ((values[index] - low) / span) * height
    points.push(`${x.toFixed(2)},${y.toFixed(2)}`)
  }
  return points.join(' ')
}

function ModelDetails({ model }: { model: ModelInfo }) {
  return (
    <div className="rounded border border-slate-200 bg-slate-50 p-2 text-[11px] leading-5 text-slate-700">
      <p><strong>{model.version_label}</strong> · role={model.role} · scope={model.model_scope}</p>
      <p className="break-all">SHA-256 {model.dataset_sha256}</p>
      <p>
        数据可用性：{model.availability}（{model.availability_detail}）· 允许模式：{model.supported_modes.join(', ')}
        {model.temperature_bounds_eV ? ` · 硬温度界：${model.temperature_bounds_eV[0]}–${model.temperature_bounds_eV[1]} eV` : ''}
        {model.temperature_domain_eV ? ` · 已扫描证据域：${model.temperature_domain_eV[0]}–${model.temperature_domain_eV[1]} eV` : ''}
      </p>
      <p>证据状态：{model.evidence_status} · 许可/访问：{model.license_access}</p>
      {model.scientific_warnings.map((warning) => <p key={warning}>{warning}</p>)}
    </div>
  )
}

export function CRResearchPanel() {
  const [mode, setMode] = useState<'fixed_ne' | 'quasineutral'>('fixed_ne')
  const [catalog, setCatalog] = useState<ModelCatalog | null>(null)
  const [catalogError, setCatalogError] = useState<string | null>(null)
  const [modelId, setModelId] = useState('')
  const [result, setResult] = useState<ResearchResult | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [pending, setPending] = useState(false)

  useEffect(() => {
    let active = true
    coupledCrApi.listModels().then((data) => {
      if (!active) return
      setCatalog(data)
      setModelId((previous) => previous || data.default_model_id || data.models.find((item) => item.availability === 'available')?.model_id || data.models[0]?.model_id || '')
    }).catch((cause) => {
      if (active) setCatalogError(cause instanceof Error ? cause.message : '模型注册表读取失败')
    })
    return () => { active = false }
  }, [])

  const selectedModel = useMemo(
    () => catalog?.models.find((item) => item.model_id === modelId) ?? null,
    [catalog, modelId],
  )
  const theoryPoints = useMemo(
    () => sparklinePoints(result?.theory_radiance_W_m2_sr_nm ?? []),
    [result],
  )
  const instrumentPoints = useMemo(
    () => sparklinePoints(result?.instrument_expected_counts ?? []),
    [result],
  )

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
      <p className="text-xs text-slate-600">由受控模型注册表提供模型清单与证据状态；使用显式核验资产计算并导出本征光谱、虚拟仪器期望计数与完整谱线。</p>
      <ErrorAlert message={catalogError} />
      <form onSubmit={run} onChange={() => setResult(null)} className="space-y-3">
        <fieldset disabled={pending} className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <Field label="科研模型">
            <select name="model" value={modelId} onChange={(event) => setModelId(event.target.value)} className="workbench-input">
              {(catalog?.models ?? []).map((item) => (
                <option key={item.model_id} value={item.model_id}>
                  {item.version_label} [{item.role}; {item.availability}]
                </option>
              ))}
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
          <Field label={selectedModel?.model_scope === 'internal_ar2_fixed_density_comparison' ? '固定 Ar II 密度（m⁻³）' : '总氩密度（m⁻³）'}>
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
        {selectedModel && <ModelDetails model={selectedModel} />}
        <button type="submit" disabled={pending || !modelId} className="workbench-button">
          {pending ? '计算中…' : '计算理论光谱'}
        </button>
      </form>
      <ErrorAlert message={error} />
      {result && <div className="space-y-3 text-xs" aria-live="polite">
        <p>{result.model_version} · {statusLabels[result.applicability_status] ?? result.applicability_status} · {result.line_count} 条谱线</p>
        <p className="break-all">数据 SHA-256 {result.dataset_sha256} · 条件身份 {result.condition_identity.slice(0, 16)}…</p>
        <p>{result.model_scope} · ne={result.ne_m3.toExponential(3)} m⁻³ · 求解验收：{Object.entries(result.solver_acceptance).map(([key, value]) => `${key}=${String(value)}`).join(' ')}</p>
        <p>温度求值：{result.temperature_evaluation === 'mcelroy-tabulated-nodes/1' ? 'McElroy 表节点（无离网格插值）' : '按现有速率表规则求值'}</p>
        {result.failed_criteria.length > 0 && <p>未通过判据：{result.failed_criteria.join('、')}</p>}
        {result.observed_truncation_differences && <p>模型计算的截断差异：{Object.entries(result.observed_truncation_differences).map(([key, value]) => `${key}=${value.toExponential(3)}`).join('、')}</p>}
        {result.observed_net_flux_abs_differences_m3_s && <p>净通量绝对差（m⁻³ s⁻¹）：{Object.entries(result.observed_net_flux_abs_differences_m3_s).map(([key, value]) => `${key}=${value.toExponential(3)}`).join('、')}</p>}
        <div className="grid gap-2 sm:grid-cols-3">
          {(result.model_scope === 'internal_ar2_fixed_density_comparison' ? ['ArII'] : ['ArI', 'ArII', 'ArIII']).map((species) => (
            <div key={species} className="rounded border border-slate-200 p-2">
              <span className="font-medium">{species} 分数：</span>
              <span className="font-mono">{Number(result.fractions[species] ?? 0).toExponential(4)}</span>
            </div>
          ))}
        </div>
        <div>
          <p className="font-medium">关键谱线</p>
          {(result.key_lines ?? []).length > 0 ? <ul className="list-disc pl-4">
            {(result.key_lines ?? []).map((line) => <li key={line.name}>
              {line.name} · {line.wavelength_nm?.toFixed(4) ?? '—'} nm · {line.status} · {line.radiance_W_m2_sr === null ? '未定义' : `${line.radiance_W_m2_sr.toExponential(4)} W m⁻² sr⁻¹`}
            </li>)}
          </ul> : <p className="text-slate-500">当前模型未定义标准关键线（内部对照或缺失跃迁）。</p>}
        </div>
        {(result.main_lines ?? []).length > 0 && <div>
          <p className="font-medium">主要可见线（结果摘要）</p>
          <ul className="list-disc pl-4">
            {(result.main_lines ?? []).slice(0, 5).map((line) => <li key={line.transition_id}>
              {line.transition_id} · {line.wavelength_nm.toFixed(4)} nm · {line.radiance_W_m2_sr.toExponential(4)} W m⁻² sr⁻¹
            </li>)}
          </ul>
        </div>}
        <div className="grid gap-2 sm:grid-cols-2">
          <div className="rounded border border-slate-200 p-2">
            <p className="font-medium">源谱（理论辐亮度，{result.theory_wavelength_nm.length} 点）</p>
            <svg viewBox="0 0 420 72" className="h-20 w-full" role="img" aria-label="理论源谱">
              <polyline fill="none" stroke="currentColor" strokeWidth="1" points={theoryPoints} />
            </svg>
          </div>
          <div className="rounded border border-slate-200 p-2">
            <p className="font-medium">仪器观测期望计数（{result.instrument_expected_counts.length} 像素）</p>
            <svg viewBox="0 0 420 72" className="h-20 w-full" role="img" aria-label="仪器期望计数">
              <polyline fill="none" stroke="currentColor" strokeWidth="1" points={instrumentPoints} />
            </svg>
          </div>
        </div>
        <ul className="list-disc pl-4">{result.warnings.map((warning) => <li key={warning}>{warning}</li>)}</ul>
        <button type="button" className="workbench-button" onClick={() => download(result)}>下载结果 JSON</button>
      </div>}
    </details>
  )
}
