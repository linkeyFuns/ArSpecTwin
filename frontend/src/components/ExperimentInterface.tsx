import { useEffect, useState } from 'react'
import type { ExperimentIntakeInspectResponse, ExperimentInterfaceStatus } from '../types'

async function readError(res: Response): Promise<string> {
  try {
    const body = (await res.json()) as { detail?: unknown }
    if (typeof body.detail === 'string') return body.detail
    if (body.detail !== undefined) return JSON.stringify(body.detail)
  } catch {
    // Fall back to HTTP status.
  }
  return `后端返回 ${res.status}`
}

export function ExperimentInterface() {
  const [status, setStatus] = useState<ExperimentInterfaceStatus | null>(null)
  const [manifestPath, setManifestPath] = useState('data/calibration/intake.yaml')
  const [dataRoot, setDataRoot] = useState('data/calibration')
  const [report, setReport] = useState<ExperimentIntakeInspectResponse | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let active = true
    const init = async () => {
      try {
        const res = await fetch('/api/experiment/status')
        if (!res.ok) throw new Error(await readError(res))
        const data = (await res.json()) as ExperimentInterfaceStatus
        if (!active) return
        setStatus(data)
      } catch (err) {
        if (!active) return
        setError(err instanceof Error ? err.message : String(err))
      }
    }
    void init()
    return () => {
      active = false
    }
  }, [])

  const inspectIntake = async () => {
    setBusy(true)
    setError(null)
    setReport(null)
    try {
      const res = await fetch('/api/experiment/inspect-intake', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ manifest_path: manifestPath, data_root: dataRoot }),
      })
      if (!res.ok) throw new Error(await readError(res))
      setReport((await res.json()) as ExperimentIntakeInspectResponse)
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setBusy(false)
    }
  }

  if (error && !status) {
    return (
      <section className="rounded border border-red-200 bg-red-50 p-5 text-sm text-red-700">
        无法读取实验接口状态：{error}
      </section>
    )
  }

  if (!status) {
    return <p className="text-sm text-slate-500">正在检查真实实验数据接口契约…</p>
  }

  return (
    <div className="space-y-6">
      <section className="rounded border border-slate-200 bg-white p-5">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h2 className="text-base font-semibold">
              真实实验数据接口与标定就绪（{status.protocol_id}）
            </h2>
            <p className="mt-1 text-xs text-slate-600">
              本页只读展示仓库保留的真实 OES 与标定数据接入契约；当前阶段仅运行公开库模拟系统，
              实验数据与实测标定到位后可通过下方只读接收校验无缝接入，绝不与模拟数据混淆。
            </p>
          </div>
          <span
            className={`rounded px-2.5 py-1 font-mono text-xs font-medium ${
              status.experimental_data_present
                ? 'bg-emerald-100 text-emerald-900'
                : 'bg-amber-100 text-amber-900'
            }`}
          >
            {status.readiness_status}
          </span>
        </div>

        <div className="mt-4 grid grid-cols-1 gap-3 text-xs md:grid-cols-3">
          <div className="rounded bg-slate-50 p-3">
            <div className="text-slate-500">本地标定目录</div>
            <div className="mt-1 font-mono font-medium">{status.calibration_dir}</div>
            <div className="mt-1 text-slate-600">
              已检测到非占位文件：{status.calibration_file_count} 个
            </div>
          </div>
          <div className="rounded bg-slate-50 p-3">
            <div className="text-slate-500">标定采集请求契约</div>
            <div className="mt-1 font-mono font-medium">{status.calibration_request_id}</div>
            <div className="mt-1 text-slate-500">状态：{status.calibration_review_status}</div>
            <div className="mt-1 truncate font-mono text-[11px] text-slate-400">
              {status.calibration_request_sha256}
            </div>
          </div>
          <div className="rounded bg-slate-50 p-3">
            <div className="text-slate-500">预处理接口契约</div>
            <div className="mt-1 font-mono font-medium">{status.preprocessing_id}</div>
            <div className="mt-1 text-slate-500">
              暗扣：{status.dark_subtraction_enabled ? '开启' : '关闭'} · 负计数：
              {status.negative_corrected_counts_policy} · 方差：{status.uncertainty_mode}
            </div>
          </div>
        </div>
      </section>

      <section className="rounded border border-slate-200 bg-white p-5">
        <h3 className="text-sm font-semibold text-slate-900">
          必需的 6 类 SI 数据表与列单位契约（{status.protocol_id}）
        </h3>
        <div className="mt-3 overflow-x-auto">
          <table className="min-w-full border-collapse text-left text-xs">
            <thead>
              <tr className="border-b border-slate-200 bg-slate-50 text-slate-600">
                <th className="px-2 py-1.5">文件角色（role）</th>
                <th className="px-2 py-1.5">必需列</th>
                <th className="px-2 py-1.5">SI 单位约束</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 font-mono">
              {status.role_schemas.map((item) => (
                <tr key={item.role}>
                  <td className="px-2 py-1.5 font-semibold">{item.role}</td>
                  <td className="px-2 py-1.5">{item.required_columns.join(', ')}</td>
                  <td className="px-2 py-1.5">
                    {Object.entries(item.units)
                      .map(([col, unit]) => `${col}=${unit}`)
                      .join(' · ')}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <h3 className="mt-5 text-sm font-semibold text-slate-900">人机分离与实验授权门禁</h3>
        <ul className="mt-2 list-disc space-y-1 pl-5 text-xs text-slate-700">
          {status.human_review_gates.map((gate) => (
            <li key={gate}>{gate}</li>
          ))}
        </ul>
      </section>

      <section className="rounded border border-slate-200 bg-white p-5">
        <h3 className="text-sm font-semibold text-slate-900">
          只读实验接收清单检查（未来实验数据到位后直接验证）
        </h3>
        <p className="mt-1 text-xs text-slate-500">
          调用核心库 <code className="font-mono">inspect_experiment_intake</code> 核对 SHA-256、SI
          表头与测量依赖；仅接受仓库内相对路径，不修改文件、不执行反演。
        </p>
        <div className="mt-3 grid grid-cols-1 gap-3 md:grid-cols-2">
          <label className="flex flex-col gap-1 text-xs text-slate-700">
            <span>接收清单路径（仓库相对路径）</span>
            <input
              type="text"
              value={manifestPath}
              onChange={(e) => setManifestPath(e.target.value)}
              className="rounded border border-slate-300 px-2 py-1 font-mono text-sm"
            />
          </label>
          <label className="flex flex-col gap-1 text-xs text-slate-700">
            <span>实验原始数据根目录（仓库相对路径）</span>
            <input
              type="text"
              value={dataRoot}
              onChange={(e) => setDataRoot(e.target.value)}
              className="rounded border border-slate-300 px-2 py-1 font-mono text-sm"
            />
          </label>
        </div>
        <div className="mt-4 flex flex-wrap items-center gap-3">
          <button
            type="button"
            onClick={inspectIntake}
            disabled={busy}
            className="rounded bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-800 disabled:opacity-50"
          >
            {busy ? '正在校验接收清单…' : '执行只读接收检查'}
          </button>
          {error && <span className="text-sm text-amber-800">结果：{error}</span>}
        </div>

        {report && (
          <div className="mt-4 space-y-3 rounded border border-slate-200 bg-slate-50 p-4 text-xs">
            <div className="font-mono font-semibold">
              intake_id: {report.intake_id} · 状态: {report.status} · 人工审查:{' '}
              {report.human_review_status}
            </div>
            <div>
              文件：{report.verified_file_count}/{report.file_count} 通过（失败{' '}
              {report.failed_file_count}） · 测量：{report.machine_valid_measurement_count}/
              {report.measurement_count} 机器有效（阻塞 {report.blocked_measurement_count}）
            </div>
            {report.files.length > 0 && (
              <ul className="space-y-1 font-mono text-[11px]">
                {report.files.map((f) => (
                  <li key={f.file_id}>
                    [{f.status}] {f.file_id} ({f.role}) → {f.relative_path}
                    {f.reasons.length > 0 ? ` — ${f.reasons.join('; ')}` : ''}
                  </li>
                ))}
              </ul>
            )}
          </div>
        )}
      </section>
    </div>
  )
}
