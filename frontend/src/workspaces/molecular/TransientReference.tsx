import { SpectrumChart } from '../../components/SpectrumChart'
import type { MolecularWorkbenchState } from './useMolecularWorkbench'
import { safeNumber } from './safeNumber'

function heatColor(ratio: number): string {
  const r = Math.max(0, Math.min(1, ratio))
  const red = Math.round(15 + 235 * Math.pow(r, 0.7))
  const green = Math.round(35 + 170 * Math.sin(r * Math.PI * 0.85))
  const blue = Math.round(90 + 140 * (1 - r))
  return `rgb(${red}, ${green}, ${blue})`
}

export function TransientReference({
  busy, kineticsModel, setKineticsModel, odeMethod, setOdeMethod, pulseWidthUs,
  setPulseWidthUs, peakTe, setPeakTe, gateWidthUs, setGateWidthUs, binCount,
  setBinCount, jitterUs, setJitterUs, selectedLineIdx, setSelectedLineIdx, trResult,
  runTransient,
}: MolecularWorkbenchState['transient']) {
  const maxHeat =
    trResult !== null
      ? Math.max(...trResult.expected_counts_2d.flatMap((row) => row), 1e-30)
      : 1
  return (
    <div className="space-y-4 rounded-lg border border-slate-200 bg-white p-4">
      <div className="flex flex-wrap items-end gap-3 text-sm">
        <label className="flex flex-col">
          <span className="text-xs text-slate-600">动力学模型</span>
          <select
            value={kineticsModel}
            onChange={(e) =>
              setKineticsModel(
                e.target.value as 'maxwellian_m2_cr' | 'eedf_steady_state_notice',
              )
            }
            className="w-60 rounded border border-slate-300 px-2 py-1"
          >
            <option value="maxwellian_m2_cr">Maxwellian M2 15 态瞬态 CR</option>
            <option value="eedf_steady_state_notice">非 Maxwellian EEDF（未审核拒绝）</option>
          </select>
        </label>
        <label className="flex flex-col">
          <span className="text-xs text-slate-600">刚性求解器</span>
          <select
            value={odeMethod}
            onChange={(e) => setOdeMethod(e.target.value as 'Radau' | 'BDF')}
            className="w-60 rounded border border-slate-300 px-2 py-1"
          >
            <option value="Radau">Radau</option>
            <option value="BDF">BDF</option>
          </select>
        </label>
        <label className="flex flex-col">
          <span className="text-xs text-slate-600">脉宽 (μs)</span>
          <input
            type="number"
            value={pulseWidthUs}
            min={2}
            max={100}
            onChange={(e) => setPulseWidthUs(safeNumber(e.target.value, pulseWidthUs))}
            className="w-20 rounded border border-slate-300 px-2 py-1"
          />
        </label>
        <label className="flex flex-col">
          <span className="text-xs text-slate-600">峰值 T_e (eV)</span>
          <input
            type="number"
            value={peakTe}
            min={1.2}
            max={5.0}
            step={0.2}
            onChange={(e) => setPeakTe(safeNumber(e.target.value, peakTe))}
            className="w-20 rounded border border-slate-300 px-2 py-1"
          />
        </label>
        <label className="flex flex-col">
          <span className="text-xs text-slate-600">门控宽 (μs)</span>
          <input
            type="number"
            value={gateWidthUs}
            min={0.5}
            max={20}
            step={0.5}
            onChange={(e) => setGateWidthUs(safeNumber(e.target.value, gateWidthUs))}
            className="w-20 rounded border border-slate-300 px-2 py-1"
          />
        </label>
        <label className="flex flex-col">
          <span className="text-xs text-slate-600">时间箱数</span>
          <input
            type="number"
            value={binCount}
            min={4}
            max={40}
            onChange={(e) => setBinCount(Math.round(safeNumber(e.target.value, binCount)))}
            className="w-16 rounded border border-slate-300 px-2 py-1"
          />
        </label>
        <label className="flex flex-col">
          <span className="text-xs text-slate-600">触发抖动 σ (μs)</span>
          <input
            type="number"
            value={jitterUs}
            min={0}
            max={5}
            step={0.2}
            onChange={(e) => setJitterUs(safeNumber(e.target.value, jitterUs))}
            className="w-20 rounded border border-slate-300 px-2 py-1"
          />
        </label>
        <button
          type="button"
          disabled={busy}
          onClick={runTransient}
          className="rounded bg-blue-600 px-4 py-1.5 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-50"
        >
          {busy ? '积分中…' : '运行 HiPIMS 瞬态模拟'}
        </button>
      </div>

      {trResult && (
        <div className="space-y-4">
          <div className="rounded border border-slate-200 bg-slate-50 p-2 text-xs text-slate-700">
            <div>{trResult.scope_notice}</div>
            <div className="mt-1 font-mono text-[11px]">
              守恒误差 {trResult.max_conservation_error.toExponential(2)} | QSS 最大滞后{' '}
              {(trResult.max_excited_relative_lag * 100).toFixed(1)}%（t ={' '}
              {trResult.peak_lag_time_us.toFixed(1)} μs）| 连续峰值计数率{' '}
              {trResult.peak_instantaneous_rate_counts_s.toExponential(2)} s⁻¹ | 抖动尾部截断{' '}
              {trResult.jitter_tail_probability.toExponential(2)} | 缺失物理：
              {trResult.missing_physics.join(', ')}
            </div>
          </div>

          <div className="grid gap-4 lg:grid-cols-2">
            <div>
              <div className="mb-1 text-xs font-semibold text-slate-700">
                驱动波形 T_e(t) (eV)
              </div>
              <SpectrumChart
                x={trResult.time_us}
                physicalXAxis
                xLabel="时间 / μs"
                series={[{ name: 'T_e (eV)', data: trResult.drive_te_eV, color: '#dc2626' }]}
              />
            </div>
            <div>
              <div className="mb-1 text-xs font-semibold text-slate-700">
                瞬态 4p 总布居 vs 瞬时 QSS (m⁻³)
              </div>
              <SpectrumChart
                x={trResult.time_us}
                physicalXAxis
                xLabel="时间 / μs"
                series={[
                  { name: '瞬态 4p 总布居', data: trResult.excited_4p_total_m3, color: '#2563eb' },
                  { name: '瞬时 QSS 4p', data: trResult.qss_excited_4p_total_m3, color: '#94a3b8' },
                ]}
              />
            </div>
          </div>

          <div>
            <div className="mb-2 text-xs font-semibold text-slate-700">
              波长—时间二维 SR430 门控期望计数热图（点击谱线行查看时间箱曲线）
            </div>
            <div className="overflow-x-auto">
              <table className="border-collapse text-[11px] font-mono">
                <thead>
                  <tr>
                    <th className="pr-2 text-left text-slate-500">波长 (nm)</th>
                    {trResult.time_bin_centers_us.map((tBin, idx) => (
                      <th key={idx} className="px-1 text-center text-slate-500">
                        {tBin.toFixed(0)}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {trResult.setpoints_nm.map((wl, sIdx) => (
                    <tr
                      key={wl}
                      onClick={() => setSelectedLineIdx(sIdx)}
                      className={`cursor-pointer ${selectedLineIdx === sIdx ? 'ring-2 ring-blue-500' : ''}`}
                    >
                      <td className="pr-2 font-semibold text-slate-700">{wl.toFixed(2)}</td>
                      {trResult.expected_counts_2d[sIdx].map((cnt, bIdx) => (
                        <td
                          key={bIdx}
                          title={`λ=${wl.toFixed(2)} nm, t=${trResult.time_bin_centers_us[bIdx].toFixed(1)} μs, E[C]=${cnt.toFixed(1)}, jitterVar=${trResult.per_trigger_jitter_extra_var_2d[sIdx][bIdx].toFixed(1)}`}
                          style={{ backgroundColor: heatColor(cnt / maxHeat) }}
                          className="h-6 w-9 text-center text-[10px] text-white"
                        >
                          {cnt >= 1000 ? `${(cnt / 1000).toFixed(1)}k` : cnt.toFixed(0)}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          <div>
            <div className="mb-1 text-xs font-semibold text-slate-700">
              选定谱线（{trResult.setpoints_nm[selectedLineIdx]?.toFixed(2)} nm）时间箱期望计数与逐触发抖动额外方差
            </div>
            <SpectrumChart
              x={trResult.time_bin_centers_us}
              physicalXAxis
              xLabel="门控箱中心时间 / μs"
              series={[
                {
                  name: '期望计数 E[C]',
                  data: trResult.expected_counts_2d[selectedLineIdx] ?? [],
                  color: '#2563eb',
                },
                {
                  name: '抖动额外方差 Var_jitter',
                  data: trResult.per_trigger_jitter_extra_var_2d[selectedLineIdx] ?? [],
                  color: '#ea580c',
                },
              ]}
            />
          </div>
        </div>
      )}
    </div>
  )
}
