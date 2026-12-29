import { useState } from 'react'
import { useWorkbench } from '../../hooks/useWorkbench.ts'
import { ErrorAlert, InfoBadge } from '../../components/shared/StatusBanner.tsx'
import { SpectrumChart } from '../../components/spectrum/SpectrumChart.tsx'
import { CRLineTable } from '../../components/cr/CRLineTable.tsx'
import { CRResultContext } from '../cr-simulation/CRResultPanels.tsx'
import { downloadCRInstrumentCsv, downloadCRJson, downloadCRLinesCsv, downloadCRSourceCsv } from '../../utils/crExport.ts'
import { modelById, peaksFromResult } from '../../utils/crResearch.ts'

type ChartMode = 'source' | 'instrument'

export function CRAnalysisPanel() {
  const { state, controller } = useWorkbench()
  const { crResearch, analysis } = state
  const [selectedChartMode, setChartMode] = useState<ChartMode>('source')
  const result = crResearch.result
  const model = result ? modelById(crResearch.catalog, result.model_id) : null

  if (!result) {
    return (
      <div className="workbench-card space-y-2 p-4 text-xs text-slate-600">
        <h2 className="text-sm font-semibold text-slate-900">尚未载入 CR 理论光谱</h2>
        <p className="leading-5">
          请先在默认工作区“氩 CR 模拟”运行模型，或在“参数扫描与模型对照”中加载某个模型结果；共享结果会自动进入本分析页。
        </p>
      </div>
    )
  }

  const peaks = peaksFromResult(result)
  const chartMode = result.instrument_pixel_nm.length ? selectedChartMode : 'source'
  const sourceKey = `${result.observation_identity}:${chartMode}`
  const lineId = analysis.crLineId
  const lineIdMatches = lineId.source_key === sourceKey && lineId.result !== null
  const lineIdStale = lineId.result !== null && lineId.source_key !== sourceKey

  return (
    <div className="space-y-3">
      <section className="workbench-card space-y-2.5 p-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-sm font-semibold text-slate-900">共享 CR 理论光谱（只读复用）</h2>
            <p className="mt-0.5 text-xs leading-5 text-slate-600">
              直接复用当前会话中由“氩 CR 模拟”产生的真实研究结果（不重算科学量）；支持定量坐标、悬停读数、缩放/对数轴、多曲线显示隐藏与峰值标记。
            </p>
          </div>
          <div className="flex flex-wrap gap-1" role="tablist" aria-label="CR 分析光谱视图">
            {([['source', '理论源谱'], ['instrument', '虚拟仪器谱']] as Array<[ChartMode, string]>)
              .filter(([mode]) => mode === 'source' || result.instrument_pixel_nm.length > 0).map(([mode, label]) => (
              <button key={mode} type="button" role="tab" aria-selected={chartMode === mode} className="workbench-task text-xs" onClick={() => setChartMode(mode)}>
                {label}
              </button>
            ))}
          </div>
        </div>
        <CRResultContext result={result} model={model} resultModelMissing={model === null} />
        <div className="flex flex-wrap gap-1.5">
          <button type="button" className="workbench-secondary px-2 py-1 text-[11px]" onClick={() => downloadCRJson(result)}>下载结果 JSON</button>
          <button type="button" className="workbench-secondary px-2 py-1 text-[11px]" onClick={() => downloadCRSourceCsv(result)}>下载源谱 CSV</button>
          <button type="button" className="workbench-secondary px-2 py-1 text-[11px]" onClick={() => downloadCRInstrumentCsv(result)}>下载仪器谱 CSV</button>
          <button type="button" className="workbench-secondary px-2 py-1 text-[11px]" onClick={() => downloadCRLinesCsv(result)}>下载谱线 CSV</button>
        </div>
        {chartMode === 'source' ? (
          <SpectrumChart
            x={result.theory_wavelength_nm}
            series={[{ name: '理论源谱（真空）', data: result.theory_radiance_W_m2_sr_nm, color: '#184b54' }]}
            xLabel="真空波长 / nm"
            yLabel="光谱辐射亮度 / W·m⁻²·sr⁻¹·nm⁻¹"
            physicalXAxis
            height={360}
            peaks={peaks}
            ariaLabel="CR 理论源谱分析"
          />
        ) : (
          <SpectrumChart
            x={result.instrument_pixel_nm}
            series={[{ name: '虚拟仪器期望计数（未标定）', data: result.instrument_expected_counts, color: '#c2410c' }]}
            xLabel="真空像素中心 / nm"
            yLabel="期望计数（未标定）"
            physicalXAxis
            height={360}
            peaks={peaks}
            ariaLabel="CR 仪器谱分析"
          />
        )}
      </section>

      <section className="workbench-card space-y-2 p-3">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div>
            <h2 className="text-sm font-semibold text-slate-900">NIST 峰位识别（仅识别，不反演等离子体参数）</h2>
            <p className="mt-0.5 text-xs leading-5 text-slate-600">
              通过既有 /api/diagnostics/identify-lines 契约识别当前视图中的峰位并匹配 NIST 真空线表；仅给出峰位候选，不进行参数反演、不宣称实验验证。当前视图：{chartMode === 'source' ? 'CR 理论源谱（真空）' : 'CR 虚拟仪器期望计数光谱'}。
            </p>
          </div>
          <button
            type="button"
            className="workbench-primary px-3 py-1.5 text-xs"
            disabled={lineId.pending || (chartMode === 'source'
              ? result.theory_wavelength_nm.length : result.instrument_pixel_nm.length) < 3}
            onClick={() => void controller.identifyCRSpectrum(chartMode)}
          >
            {lineId.pending ? 'NIST 峰位识别中…' : '识别当前 CR 视图峰位（NIST 候选）'}
          </button>
        </div>
        {chartMode === 'instrument' && result.instrument_pixel_nm.length < 3 && (
          <p className="text-xs text-slate-600">峰位识别至少需要 3 个像素，才能检查峰位两侧的采样值。</p>
        )}
        <ErrorAlert message={lineId.error} />
        {lineIdStale && (
          <p className="rounded border border-amber-200 bg-amber-50 p-2 text-[11px] text-amber-900" role="status">
            已有 NIST 峰位识别结果对应其他 CR 结果或另一光谱视图，未沿用；请重新识别当前视图。
          </p>
        )}
        {lineIdMatches && lineId.result && (
          <div className="space-y-2 rounded border border-slate-200 bg-slate-50 p-2.5 text-xs" data-testid="cr-nist-identification">
            <div className="flex flex-wrap items-center gap-2">
              <InfoBadge tone="neutral">NIST 峰位候选（仅识别）</InfoBadge>
              <span>检测到 {lineId.result.peak_count} 个特征峰（介质：{lineId.result.wavelength_medium}）</span>
              <span className="text-[11px] text-slate-500">源：{result.observation_identity.slice(0, 12)}… / {chartMode === 'source' ? '理论源谱' : '虚拟仪器谱'}</span>
            </div>
            {lineId.result.peaks.length > 0 ? (
              <div className="max-h-64 overflow-auto rounded border border-slate-200 bg-white">
                <table className="w-full text-left text-[11px]">
                  <thead className="sticky top-0 bg-slate-50 text-slate-500">
                    <tr>
                      <th className="px-2 py-1.5">峰位 (nm)</th>
                      <th className="px-2 py-1.5">高度 / 突出度</th>
                      <th className="px-2 py-1.5">归属状态</th>
                      <th className="px-2 py-1.5">候选</th>
                      <th className="px-2 py-1.5">分辨率/混线</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 font-mono">
                    {lineId.result.peaks.slice(0, 50).map((peak) => (
                      <tr key={peak.peak_index}>
                        <td className="px-2 py-1">{peak.wavelength_nm.toFixed(4)}</td>
                        <td className="px-2 py-1">{peak.peak_height.toPrecision(4)} / {peak.prominence.toPrecision(4)}</td>
                        <td className="px-2 py-1">{peak.assignment_status}{peak.blended ? '（混线）' : ''}</td>
                        <td className="px-2 py-1 text-[10px]">
                          {peak.candidates.length > 0
                            ? peak.candidates.slice(0, 3).map((candidate) => `${candidate.species} ${candidate.catalog_wavelength_nm.toFixed(3)} nm`).join('；')
                            : '无匹配候选'}
                        </td>
                        <td className="px-2 py-1 text-[10px]">{peak.resolution_adequacy}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <p className="text-slate-500">当前视图未检测到满足突出度条件的峰位候选。</p>
            )}
            <p className="text-[11px] leading-5 text-slate-500">
              峰值识别仅反映当前窗口内峰位与本地 NIST 线表的候选匹配；混线、分辨率不足和未匹配峰均保持原始状态，不晋升为参数反演结果。
            </p>
          </div>
        )}
      </section>

      <section className="workbench-card space-y-2 p-3">
        <h2 className="text-sm font-semibold text-slate-900">模型已有跃迁表查询（非独立谱线识别）</h2>
        <p className="text-[11px] leading-5 text-slate-500">
          下表是当前 CR 模型结果直接返回的跃迁与辐射亮度 ID 表，仅用于查询/筛选模型谱线；独立峰位识别见上方 NIST 候选结果。
        </p>
        <CRLineTable result={result} title="CR 模型跃迁表（后端返回）" />
      </section>
    </div>
  )
}
