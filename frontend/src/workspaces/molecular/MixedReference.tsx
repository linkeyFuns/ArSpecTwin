import { SpectrumChart } from '../../components/SpectrumChart'
import type { MolecularWorkbenchState } from './useMolecularWorkbench'
import { safeNumber } from './safeNumber'

export function MixedReference({
  busy, mixTrot, setMixTrot, mixFwhm, setMixFwhm, mixUseTriplet,
  setMixUseTriplet, mixResult, runMixed,
}: MolecularWorkbenchState['mixed']) {
  return (
    <div className="space-y-4 rounded-lg border border-slate-200 bg-white p-4">
      <div className="rounded border border-slate-200 bg-slate-50 p-2 text-xs text-slate-700">
        物理边界：仅执行<strong>光学薄独立给定布居光谱叠加</strong>（
        <code>independent_prescribed_populations_superposition</code>
        ），不含 Ar*→N₂(C³Π_u) 能量转移或自洽 Ar–N₂ 化学动力学。
      </div>
      <div className="flex flex-wrap items-end gap-3 text-sm">
        <label className="flex flex-col">
          <span className="text-xs text-slate-600">N₂ T_rot (K)</span>
          <input
            type="number"
            value={mixTrot}
            min={150}
            max={3000}
            step={50}
            onChange={(e) => setMixTrot(safeNumber(e.target.value, mixTrot))}
            className="w-28 rounded border border-slate-300 px-2 py-1"
          />
        </label>
        <label className="flex flex-col">
          <span className="text-xs text-slate-600">线宽 FWHM (nm)</span>
          <input
            type="number"
            value={mixFwhm}
            min={0.04}
            max={1.0}
            step={0.05}
            onChange={(e) => setMixFwhm(safeNumber(e.target.value, mixFwhm))}
            className="w-28 rounded border border-slate-300 px-2 py-1"
          />
        </label>
        <label className="flex items-center gap-1.5 text-xs">
          <input
            type="checkbox"
            checked={mixUseTriplet}
            onChange={(e) => setMixUseTriplet(e.target.checked)}
          />
          N₂ 使用精确 ³Π 三重态
        </label>
        <button
          type="button"
          disabled={busy}
          onClick={runMixed}
          className="rounded bg-blue-600 px-4 py-1.5 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-50"
        >
          {busy ? '计算中…' : '运行 Ar I + N₂ 混合谱'}
        </button>
      </div>

      {mixResult && (
        <div className="space-y-3">
          <SpectrumChart
            x={mixResult.wavelength_nm}
            physicalXAxis
            xLabel="波长 (AIR) / nm"
            series={[
              { name: '合并出射谱 (Ar I + N₂)', data: mixResult.combined_radiance_W_m2_sr_m, color: '#0f172a' },
              { name: 'Ar I 分量', data: mixResult.ar_i_radiance_W_m2_sr_m, color: '#2563eb' },
              { name: 'N₂ SPS (0,1) 分量', data: mixResult.n2_sps_radiance_W_m2_sr_m, color: '#ea580c' },
            ]}
          />
          <div className="text-xs">
            <div className="font-semibold text-slate-700">混线审计（检出 {mixResult.blended_features.length} 项）</div>
            <table className="mt-1 w-full border-collapse text-left">
              <thead>
                <tr className="border-b border-slate-200 text-slate-500">
                  <th className="py-1 pr-3">Ar I 跃迁</th>
                  <th className="py-1 pr-3">Ar 波长 (nm)</th>
                  <th className="py-1 pr-3">邻近 N₂ 谱带</th>
                  <th className="py-1 pr-3">间距 (nm)</th>
                  <th className="py-1">中心串入比 N₂/Ar</th>
                </tr>
              </thead>
              <tbody>
                {mixResult.blended_features.map((f) => (
                  <tr key={f.ar_transition_id} className="border-b border-slate-100 font-mono">
                    <td className="py-1 pr-3">{f.ar_transition_id}</td>
                    <td className="py-1 pr-3">{f.ar_wavelength_nm.toFixed(3)}</td>
                    <td className="py-1 pr-3">{f.n2_band_id}</td>
                    <td className="py-1 pr-3">{f.separation_nm.toFixed(4)}</td>
                    <td className="py-1">
                      {f.n2_to_ar_center_ratio !== null
                        ? f.n2_to_ar_center_ratio.toFixed(3)
                        : 'N/A'}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  )
}
