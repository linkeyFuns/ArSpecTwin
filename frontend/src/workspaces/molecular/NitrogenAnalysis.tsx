import { SpectrumChart } from '../../components/SpectrumChart'
import type { MolecularWorkbenchState } from './useMolecularWorkbench'
import { safeNumber } from './safeNumber'

export function NitrogenAnalysis({
  busy, n2Trot, setN2Trot, n2Fwhm, setN2Fwhm, n2Medium,
  setN2Medium, n2Triplet, setN2Triplet, n2Diag, setN2Diag, n2Result,
  runN2,
}: MolecularWorkbenchState['n2']) {
  return (
    <div className="space-y-4 rounded-lg border border-slate-200 bg-white p-4">
      <div className="flex flex-wrap items-end gap-3 text-sm">
        <label className="flex flex-col">
          <span className="text-xs text-slate-600">转动温度 T_rot (K)</span>
          <input
            type="number"
            value={n2Trot}
            min={150}
            max={3000}
            step={50}
            onChange={(e) => setN2Trot(safeNumber(e.target.value, n2Trot))}
            className="w-28 rounded border border-slate-300 px-2 py-1"
          />
        </label>
        <label className="flex flex-col">
          <span className="text-xs text-slate-600">仪器 FWHM (nm)</span>
          <input
            type="number"
            value={n2Fwhm}
            min={0.08}
            max={1.5}
            step={0.05}
            onChange={(e) => setN2Fwhm(safeNumber(e.target.value, n2Fwhm))}
            className="w-28 rounded border border-slate-300 px-2 py-1"
          />
        </label>
        <label className="flex flex-col">
          <span className="text-xs text-slate-600">波长介质</span>
          <select
            value={n2Medium}
            onChange={(e) => setN2Medium(e.target.value as 'air' | 'vacuum')}
            className="w-60 rounded border border-slate-300 px-2 py-1"
          >
            <option value="air">AIR</option>
            <option value="vacuum">VACUUM</option>
          </select>
        </label>
        <label className="flex items-center gap-1.5 text-xs">
          <input
            type="checkbox"
            checked={n2Triplet}
            onChange={(e) => setN2Triplet(e.target.checked)}
          />
          叠加独立三重态 ³Π 参考谱
        </label>
        <label className="flex items-center gap-1.5 text-xs">
          <input
            type="checkbox"
            checked={n2Diag}
            onChange={(e) => setN2Diag(e.target.checked)}
          />
          运行 T_rot 跨模型诊断
        </label>
        <button
          type="button"
          disabled={busy}
          onClick={runN2}
          className="rounded bg-blue-600 px-4 py-1.5 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-50"
        >
          {busy ? '计算中…' : '运行 N₂ SPS 模拟'}
        </button>
      </div>

      {n2Result && (
        <div className="space-y-3">
          <div className="grid gap-3 sm:grid-cols-4 text-xs">
            <div className="rounded border border-slate-200 p-2">
              <div className="text-slate-500">目录 ID / 介质</div>
              <div className="font-mono font-semibold">{n2Result.catalog_id}</div>
              <div>{n2Result.wavelength_medium.toUpperCase()}</div>
            </div>
            <div className="rounded border border-slate-200 p-2">
              <div className="text-slate-500">转动配分函数 Q_rot</div>
              <div className="font-mono font-semibold">
                {n2Result.rotational_partition_function.toFixed(2)}
              </div>
              <div>截断尾占比 {(n2Result.tail_population_fraction * 100).toExponential(2)}%</div>
            </div>
            <div className="rounded border border-slate-200 p-2">
              <div className="text-slate-500">Hund (b) vs ³Π 相对 L2</div>
              <div className="font-mono font-semibold">
                {n2Result.triplet_relative_l2_diff !== null
                  ? `${(n2Result.triplet_relative_l2_diff * 100).toFixed(2)}%`
                  : '未启用'}
              </div>
            </div>
            <div className="rounded border border-slate-200 p-2">
              <div className="text-slate-500">T_rot 诊断结果</div>
              <div className="font-mono font-semibold">
                {n2Result.trot_diagnostic?.estimated_t_rot_K != null
                  ? `${n2Result.trot_diagnostic.estimated_t_rot_K.toFixed(1)} K`
                  : '未运行'}
              </div>
              {n2Result.trot_diagnostic?.relative_bias != null && (
                <div>
                  偏差 {(n2Result.trot_diagnostic.relative_bias * 100).toFixed(2)}% | χ²_ν ={' '}
                  {n2Result.trot_diagnostic.reduced_statistic?.toFixed(2)}
                </div>
              )}
            </div>
          </div>

          {n2Result.trot_diagnostic && (
            <div className="rounded border border-sky-200 bg-sky-50 p-2 text-xs text-sky-900">
              <strong>适用域提示：</strong>
              {n2Result.trot_diagnostic.applicability_warning}
            </div>
          )}

          <SpectrumChart
            x={n2Result.wavelength_nm}
            physicalXAxis
            xLabel={`波长 (${n2Result.wavelength_medium.toUpperCase()}) / nm`}
            series={[
              {
                name: 'Hund case (b) 最小模型',
                data: n2Result.case_b_radiance_W_m2_sr_m,
                color: '#2563eb',
              },
              ...(n2Result.triplet_radiance_W_m2_sr_m
                ? [
                    {
                      name: '独立 ³Π 三重态参考谱',
                      data: n2Result.triplet_radiance_W_m2_sr_m,
                      color: '#dc2626',
                    },
                  ]
                : []),
            ]}
          />
        </div>
      )}
    </div>
  )
}
