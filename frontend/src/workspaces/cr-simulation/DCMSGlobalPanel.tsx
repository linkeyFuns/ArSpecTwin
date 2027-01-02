import { useState, type FormEvent } from 'react'
import type { ApiSchemas } from '../../api/generated/api.generated.ts'
import { coupledCrApi } from '../../api/services/coupledCr.ts'
import { saveFile } from '../../utils/crExport.ts'

type Result = ApiSchemas['DCMSGlobalResult']

const statusLabels: Record<ApiSchemas['DCMSNodeResult']['status'], string> = {
  fixed_density: '固定电子密度', no_charge_bracket: '密度区间未夹住准中性根',
  charge_closed: '准中性通过', power_mismatch: '功率超差', closed: '节点电荷与功率通过', failed: '求解失败',
}

const jointStatusLabels: Record<NonNullable<Result['joint_solve']>['status'], string> = {
  closed: '自洽闭合（单解）', multiple_solutions: '检测到多解',
  no_solution: '未找到自洽解', branch_discontinuity: '分支突变/消失', failed: '联合求解失败',
}

const branchLabels: Record<'rising' | 'falling', string> = {
  rising: '上升分支', falling: '下降分支',
}

function display(value: number | null | undefined) {
  return value == null ? '—' : value.toExponential(4)
}

export function DCMSGlobalPanel() {
  const [file, setFile] = useState<File | null>(null)
  const [pending, setPending] = useState(false)
  const [error, setError] = useState('')
  const [result, setResult] = useState<Result | null>(null)

  async function calculate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (file === null || pending) return
    setPending(true)
    setError('')
    try {
      const request = JSON.parse(await file.text()) as ApiSchemas['DCMSGlobalRequest']
      setResult(await coupledCrApi.dcmsGlobal(request))
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : String(problem))
    } finally {
      setPending(false)
    }
  }

  return (
    <details className="workbench-card space-y-2 p-3 text-xs">
      <summary className="cursor-pointer font-semibold">DCMS 零维粒子与能量账本</summary>
      <form className="flex flex-wrap items-center gap-2" onSubmit={calculate}>
        <label className="flex flex-wrap items-center gap-2">
          DCMS 请求 JSON（dcms-global/1 或 /2）
          <input type="file" accept=".json,application/json" disabled={pending}
            onChange={(event) => { setFile(event.currentTarget.files?.[0] ?? null); setResult(null); setError('') }} />
        </label>
        <button className="workbench-secondary" type="submit" disabled={!file || pending}>
          {pending ? '正在求解' : '求解 DCMS 账本'}
        </button>
      </form>
      {error && <p role="alert" className="break-all text-red-700">{error}</p>}
      {result && (
        <div className="space-y-2 overflow-x-auto">
          <p>
            研究假设 · {result.schema_version}
            {result.temperature_policy ? ` · ${result.temperature_policy}` : ' · 按冻结温度节点显示'}
            {' · '}{result.condition_identity.slice(0, 12)}
          </p>
          {result.joint_solve && (
            <div className="space-y-1 rounded border border-slate-200 p-2">
              <p className="font-semibold">
                联合自洽求解：{jointStatusLabels[result.joint_solve.status]}
                {result.joint_solve.multiplicity_detected ? ' · 多解警告' : ''}
                {(result.joint_solve.fold_transitions?.length ?? 0) > 0
                  ? ` · 折叠分岔区间 ${result.joint_solve.fold_transitions?.length ?? 0}`
                  : ''}
                {result.joint_solve.reason ? ` · ${result.joint_solve.reason}` : ''}
              </p>
              {(result.joint_solve.solutions?.length ?? 0) > 0 && (
                <table className="w-full border-collapse text-left">
                  <thead><tr>
                    <th>分支</th><th>Te (eV)</th><th>ne (m⁻³)</th>
                    <th>相对电荷残差</th><th>所需吸收功率 (W)</th><th>功率残差 (W)</th>
                  </tr></thead>
                  <tbody>{(result.joint_solve.solutions ?? []).map((sol, idx) => (
                    <tr key={idx} className="border-t border-slate-200">
                      <td>{branchLabels[sol.branch_type]}</td>
                      <td>{sol.te_eV.toFixed(4)}</td>
                      <td>{display(sol.ne_m3)}</td>
                      <td>{display(sol.charge_relative_residual)}</td>
                      <td>{display(sol.required_absorbed_power_W)}</td>
                      <td>{display(sol.power_residual_W)}</td>
                    </tr>
                  ))}</tbody>
                </table>
              )}
            </div>
          )}
          {result.points.length > 0 && (
            <table className="w-full border-collapse text-left">
              <thead><tr>
                <th>电子温度 (eV)</th><th>电子密度 (m⁻³)</th><th>相对电荷残差</th>
                <th>所需吸收功率 (W)</th><th>功率残差 (W)</th><th>状态</th>
              </tr></thead>
              <tbody>{result.points.map((point, index) => (
                <tr key={index} className="border-t border-slate-200">
                  <td>{point.te_eV}</td><td>{display(point.ne_m3)}</td><td>{display(point.charge_relative_residual)}</td>
                  <td>{display(point.required_absorbed_power_W)}</td><td>{display(point.power_residual_W)}</td>
                  <td>{statusLabels[point.status]}{point.reason && ` · ${point.reason}`}</td>
                </tr>
              ))}</tbody>
            </table>
          )}
          <button type="button" className="workbench-secondary" onClick={() => saveFile(
            `dcms-global-${result.condition_identity.slice(0, 12)}.json`, JSON.stringify(result), 'application/json',
          )}>导出账本与所选理论谱</button>
        </div>
      )}
    </details>
  )
}
