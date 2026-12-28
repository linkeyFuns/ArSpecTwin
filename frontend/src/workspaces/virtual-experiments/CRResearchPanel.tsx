import { useEffect, useMemo, useRef, useState, type FormEvent } from 'react'
import type { ApiResponse } from '../../api/generated/api.generated.ts'
import { coupledCrApi } from '../../api/services/coupledCr.ts'
import { Field } from '../../components/forms/Field.tsx'
import { ErrorAlert } from '../../components/shared/StatusBanner.tsx'

type ResearchResult = ApiResponse<'POST /api/scene-lab/virtual/coupled-cr/research'>
type ModelCatalog = ApiResponse<'GET /api/scene-lab/virtual/coupled-cr/models'>
type ModelInfo = ModelCatalog['models'][number]
const secondaryButton = 'workbench-secondary disabled:opacity-50'

const statusLabels: Record<string, string> = {
  PRIMARY_APPLICABILITY_DOMAIN_CONVERGED: '有限适用域内',
  SCANNED_RESTRICTED_WITH_EXPLICIT_ERROR_BOUNDS: '受限计算（附工况对照差异）',
  OUT_OF_SCANNED_DOMAIN_NOT_CONVERGED: '域外探索',
  VARIANT_OR_MODEL_HAS_NO_DOMAIN_EVIDENCE: '尚无模型专属适用域证据',
}

const roleLabels: Record<string, string> = {
  current_research_candidate: '当前研究候选',
  explicit_research_candidate: '显式研究候选',
  internal_comparison_only: '内部对照',
  historical_reference: '历史参考',
}
const modeLabels = { fixed_ne: '固定电子密度', quasineutral: '准中性' }
const checkLabels: Record<string, string> = {
  full_matrix_residual_ok: '稳态矩阵残差',
  nonnegative_ok: '有限且非负布居',
  particle_number_conservation_ok: '粒子数守恒',
  charge_neutrality_ok: '电荷中性',
}

function sparklinePoints(values: number[], width = 420, height = 72) {
  if (values.length < 2) return ''
  let low = Infinity
  let high = -Infinity
  for (const value of values) {
    if (!Number.isFinite(value)) return ''
    low = Math.min(low, value)
    high = Math.max(high, value)
  }
  const span = high - low || 1
  const stride = Math.max(1, Math.ceil(values.length / 600))
  const points: string[] = []
  for (let start = 0; start < values.length; start += stride) {
    let index = start
    for (let candidate = start + 1; candidate < Math.min(start + stride, values.length); candidate++) {
      if (values[candidate] > values[index]) index = candidate
    }
    const x = (index / (values.length - 1)) * width
    const y = height - ((values[index] - low) / span) * height
    points.push(`${x.toFixed(2)},${y.toFixed(2)}`)
  }
  return points.join(' ')
}

function saveFile(name: string, content: string, type: string) {
  const url = URL.createObjectURL(new Blob([content], { type }))
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = name
  anchor.click()
  window.setTimeout(() => URL.revokeObjectURL(url), 1000)
}

function saveCsv(result: ResearchResult, table: string, columns: string[], rows: (string | number)[][]) {
  const csv = [columns, ...rows].map((row) => row.map((value) => {
    if (typeof value === 'number') return String(value)
    const text = /^[=+\-@\t\r\n]/.test(value) ? "'" + value : value
    return '"' + text.replaceAll('"', '""') + '"'
  }).join(',')).join('\r\n')
  saveFile(`${result.model_id}-${result.observation_identity.slice(0, 12)}-${table}.csv`, csv, 'text/csv;charset=utf-8')
}

function PopulationTable({ entries }: { entries: [string, number][] }) {
  const [query, setQuery] = useState('')
  const [page, setPage] = useState(0)
  const filtered = entries.filter(([id]) => id.toLowerCase().includes(query.trim().toLowerCase()))
  const pageSize = 20
  return (
    <details>
      <summary className="cursor-pointer font-medium">能级布居（{entries.length} 态）</summary>
      <Field label="按能级 ID 筛选">
        <input className="workbench-input block" value={query} onChange={(event) => { setQuery(event.target.value); setPage(0) }} />
      </Field>
      <table className="w-full text-left">
        <thead><tr><th>能级 ID</th><th>数密度（m⁻³）</th></tr></thead>
        <tbody>{filtered.slice(page * pageSize, (page + 1) * pageSize).map(([id, density]) => (
          <tr key={id}><td>{id}</td><td className="font-mono">{density.toExponential(6)}</td></tr>
        ))}</tbody>
      </table>
      {filtered.length === 0 ? <p>没有匹配的能级。</p> : (
        <div className="flex items-center gap-2">
          <button type="button" className={secondaryButton} disabled={page === 0} onClick={() => setPage(page - 1)}>上一页</button>
          <span>第 {page + 1} / {Math.ceil(filtered.length / pageSize)} 页</span>
          <button type="button" className={secondaryButton} disabled={(page + 1) * pageSize >= filtered.length} onClick={() => setPage(page + 1)}>下一页</button>
        </div>
      )}
    </details>
  )
}

function ModelDetails({ model }: { model: ModelInfo }) {
  return (
    <div className="rounded border border-slate-200 bg-slate-50 p-2 text-[11px] leading-5 text-slate-700">
      <p><strong>{model.version_label}</strong> · {roleLabels[model.role] ?? model.role}</p>
      <p>{model.level_count ?? '—'} 态 · {model.process_count ?? '—'} 个动力学过程</p>
      <p>{model.scientific_meaning}</p>
      {model.source_summary && <p>数据来源记录 {model.source_summary}</p>}
      <p className="break-all">SHA-256 {model.dataset_sha256}</p>
      <p>
        数据可用性：{model.availability === 'available' ? '可用' : '资产不可用'}（{model.availability_detail}）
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
  const activeRequest = useRef<AbortController | null>(null)

  useEffect(() => {
    let active = true
    coupledCrApi.listModels().then((data) => {
      if (!active) return
      setCatalog(data)
      setModelId((previous) => previous || data.default_model_id || data.models.find((item) => item.availability === 'available')?.model_id || data.models[0]?.model_id || '')
    }).catch((cause) => {
      if (active) setCatalogError(cause instanceof Error ? cause.message : '模型注册表读取失败')
    })
    return () => { active = false; activeRequest.current?.abort() }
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
    if (activeRequest.current || selectedModel?.availability !== 'available') return
    const fields = new FormData(event.currentTarget)
    const number = (name: string) => Number(fields.get(name))
    const controller = new AbortController()
    activeRequest.current = controller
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
        los_m: number('los'),
        pixel_count: number('pixels'),
        instrument_fwhm_nm: number('fwhm'),
        include_lines: true,
      }, { signal: controller.signal }))
    } catch (cause) {
      setError(controller.signal.aborted ? '已停止等待本次结果。' : cause instanceof Error ? cause.message : '理论光谱计算失败')
    } finally {
      activeRequest.current = null
      setPending(false)
    }
  }

  function download(data: ResearchResult) {
    saveFile(`${data.model_id}-${data.observation_identity.slice(0, 12)}.json`, JSON.stringify(data), 'application/json')
  }

  return (
    <details className="workbench-card space-y-3">
      <summary className="cursor-pointer font-medium">登记模型的氩理论光谱</summary>
      <p className="text-xs text-slate-600">由受控模型注册表提供模型清单与证据状态；使用显式核验资产计算并导出本征光谱、虚拟仪器期望计数与完整谱线。</p>
      <ErrorAlert message={catalogError} />
      <form onSubmit={run} onChange={() => setResult(null)} className="space-y-3">
        <fieldset disabled={pending} className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4 [&_label]:min-w-0 [&_label>span]:block [&_.workbench-input]:block [&_.workbench-input]:w-full">
          <div className="min-w-0 sm:col-span-2 lg:col-span-4"><Field label="科研模型">
            <select name="model" value={modelId} onChange={(event) => {
              const id = event.target.value
              setModelId(id)
              const modes = catalog?.models.find((item) => item.model_id === id)?.supported_modes
              if (modes && !modes.includes(mode)) setMode(modes.includes('fixed_ne') ? 'fixed_ne' : 'quasineutral')
            }} className="workbench-input">
              {(catalog?.models ?? []).map((item) => (
                <option key={item.model_id} value={item.model_id}>
                  {item.version_label}{item.availability === 'available' ? '' : '（资产不可用）'}
                </option>
              ))}
            </select>
          </Field></div>
          <Field label="电子密度模式">
            <select name="mode" className="workbench-input" value={mode}
              onChange={(e) => setMode(e.target.value as typeof mode)}>
              {Object.entries(modeLabels).map(([value, label]) => <option key={value} value={value}
                disabled={selectedModel !== null && !selectedModel.supported_modes.includes(value)}>{label}</option>)}
            </select>
          </Field>
          <Field label="电子温度（eV）">
            <input name="te" required type="number" min={selectedModel?.temperature_bounds_eV?.[0] ?? 0.01}
              max={selectedModel?.temperature_bounds_eV?.[1]} step="any" defaultValue="2" className="workbench-input" />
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
          <Field label="光程（m）">
            <input name="los" required type="number" min="0" step="any" defaultValue="0.05" className="workbench-input" />
          </Field>
          <Field label="仪器像素数">
            <input name="pixels" required type="number" min="2" max="4096" step="1" defaultValue="2048" className="workbench-input" />
          </Field>
        </fieldset>
        {selectedModel && <ModelDetails model={selectedModel} />}
        <div className="flex flex-wrap gap-2">
          <button type="submit" disabled={pending || selectedModel?.availability !== 'available'}
            className="rounded-md bg-slate-800 px-3 py-2 text-sm font-medium text-white hover:bg-slate-700 disabled:opacity-50">
            {pending ? '计算中…' : '计算理论光谱'}
          </button>
          {pending && <button type="button" className={secondaryButton} onClick={() => activeRequest.current?.abort()}>停止等待</button>}
        </div>
      </form>
      <ErrorAlert message={error} />
      {result && <div className="space-y-3 text-xs" aria-live="polite">
        <p>{result.model_version} · {statusLabels[result.applicability_status] ?? result.applicability_status} · {result.line_count} 条谱线</p>
        <p className="break-all">数据 SHA-256 {result.dataset_sha256} · 条件身份 {result.condition_identity.slice(0, 16)}…</p>
        <p>求解模式 {modeLabels[result.input.mode ?? 'fixed_ne']} · 电子密度 {result.ne_m3.toExponential(3)} m⁻³</p>
        <ul aria-label="数值验收" className="flex flex-wrap gap-x-3">
          {Object.entries(result.solver_acceptance).map(([key, value]) => <li key={key}>{checkLabels[key] ?? key} {value === null ? '不适用' : value ? '通过' : '失败'}</li>)}
        </ul>
        <p>温度求值：{result.temperature_evaluation === 'mcelroy-tabulated-nodes/1' ? 'McElroy 表节点（无离网格插值）' : '按现有速率表规则求值'}</p>
        {result.failed_criteria.length > 0 && <p>未通过判据：{result.failed_criteria.join('、')}</p>}
        {result.observed_truncation_differences && <p>模型计算的截断差异：{Object.entries(result.observed_truncation_differences).map(([key, value]) => `${key}=${value.toExponential(3)}`).join('、')}</p>}
        {result.observed_net_flux_abs_differences_m3_s && <p>净通量绝对差（m⁻³ s⁻¹）：{Object.entries(result.observed_net_flux_abs_differences_m3_s).map(([key, value]) => `${key}=${value.toExponential(3)}`).join('、')}</p>}
        <div className="grid gap-2 sm:grid-cols-3">
          {(result.model_scope === 'internal_ar2_fixed_density_comparison' ? ['ArII'] : ['ArI', 'ArII', 'ArIII']).map((species) => (
            <div key={species} className="rounded border border-slate-200 p-2">
              <span className="font-medium">{species} 分数：</span>
              <span className="font-mono">{result.fractions[species]?.toExponential(4) ?? '未提供'}</span>
            </div>
          ))}
        </div>
        <PopulationTable entries={Object.entries(result.populations_m3)} />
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
            <p className="font-medium">理论源谱（W m⁻² sr⁻¹ nm⁻¹，{result.theory_wavelength_nm.length} 点）</p>
            <svg viewBox="0 0 420 72" className="h-20 w-full" role="img" aria-label="理论源谱">
              <polyline fill="none" stroke="currentColor" strokeWidth="1" points={theoryPoints} />
            </svg>
            <p>真空波长 {result.theory_wavelength_nm[0]?.toFixed(2)}–{result.theory_wavelength_nm.at(-1)?.toFixed(2)} nm</p>
          </div>
          <div className="rounded border border-slate-200 p-2">
            <p className="font-medium">虚拟仪器期望计数（未标定，{result.instrument_expected_counts.length} 像素）</p>
            <svg viewBox="0 0 420 72" className="h-20 w-full" role="img" aria-label="仪器期望计数">
              <polyline fill="none" stroke="currentColor" strokeWidth="1" points={instrumentPoints} />
            </svg>
            <p>像素中心 {result.instrument_pixel_nm[0]?.toFixed(2)}–{result.instrument_pixel_nm.at(-1)?.toFixed(2)} nm</p>
          </div>
        </div>
        <ul className="list-disc pl-4">{result.warnings.map((warning) => <li key={warning}>{warning}</li>)}</ul>
        <div className="flex flex-wrap gap-2">
          <button type="button" className={secondaryButton} onClick={() => download(result)}>下载结果 JSON</button>
          <button type="button" className={secondaryButton} onClick={() => saveCsv(result, 'populations',
            ['level_id', 'population_m3'], Object.entries(result.populations_m3))}>下载布居 CSV</button>
          <button type="button" className={secondaryButton} onClick={() => saveCsv(result, 'lines',
            ['transition_id', 'upper_level_id', 'lower_level_id', 'wavelength_nm', 'wavelength_medium', 'einstein_a_s', 'radiance_W_m2_sr'],
            (result.lines ?? []).map((line) => [line.transition_id, line.upper_level_id, line.lower_level_id, line.wavelength_nm,
              line.wavelength_medium, line.einstein_a_s, line.radiance_W_m2_sr]))}>下载谱线 CSV</button>
          <button type="button" className={secondaryButton} onClick={() => saveCsv(result, 'source',
            ['vacuum_wavelength_nm', 'radiance_W_m2_sr_nm'],
            result.theory_wavelength_nm.map((nm, i) => [nm, result.theory_radiance_W_m2_sr_nm[i]]))}>下载源谱 CSV</button>
          <button type="button" className={secondaryButton} onClick={() => saveCsv(result, 'instrument',
            ['vacuum_pixel_center_nm', 'expected_uncalibrated_count'],
            result.instrument_pixel_nm.map((nm, i) => [nm, result.instrument_expected_counts[i]]))}>下载仪器谱 CSV</button>
        </div>
      </div>}
    </details>
  )
}
