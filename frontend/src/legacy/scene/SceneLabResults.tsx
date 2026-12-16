import { SpectrumChart } from '../../components/SpectrumChart'
import { StepSpectrum } from '../../components/StepSpectrum'
import type { ApiSchemas } from '../../types/api.generated'

type RunResult = ApiSchemas['SceneLabResult']
const panel = 'rounded-lg border border-slate-200 bg-white p-5'

export function SceneLabResults({ result }: { result: RunResult }) {
  const { spectrum, observation } = result
  return (
    <section aria-label="场景结果" className="space-y-4">
      <div className={panel}>
        <h3 className="font-semibold">本征谱与出射谱</h3>
        <p className="my-2 text-sm text-slate-600">
          <span className="text-blue-700">本征谱</span> · <span className="text-emerald-700">出射谱</span>
          {' · 辐亮度 / W m⁻² sr⁻¹ nm⁻¹'}
        </p>
        <SpectrumChart physicalXAxis x={spectrum.wavelength_nm} xLabel="真空波长 / nm" series={[
          { name: '本征谱', data: spectrum.intrinsic_W_m2_sr_nm, color: '#1d4ed8' },
          { name: '出射谱', data: spectrum.emergent_W_m2_sr_nm, color: '#047857' },
        ]} />
        <p className="mt-2 text-xs text-slate-600">
          Ar I {result.line_counts['Ar I']} 条 · Ar II {result.line_counts['Ar II']} 条 ·
          全分辨率 {spectrum.full_point_count} 点
        </p>
      </div>
      <div className={panel}>
        <h3 className="mb-2 font-semibold">{'pixel_centers_nm' in observation ? '阵列像素期望计数' : 'SR430 扫描原始计数'}</h3>
        {'pixel_centers_nm' in observation ? <>
          <StepSpectrum centersNm={observation.pixel_centers_nm} edgesNm={observation.pixel_edges_nm}
            counts={observation.expected_linear_counts} />
          <p className="mt-2 text-sm text-slate-600">
            曝光 {observation.exposure_s} s · 饱和像素 {observation.saturated_mask.filter(Boolean).length} ·
            坏像素 {observation.bad_pixel_mask.filter(Boolean).length}
          </p>
          <p className="text-sm text-slate-600">期望图显示线性计数，导出结果另含经过非线性和 ADC 量化的计数。</p>
          {observation.stochastic_sample && <>
            <p className="mt-3 text-sm text-slate-600">随机观测（量化后）</p>
            <StepSpectrum centersNm={observation.pixel_centers_nm} edgesNm={observation.pixel_edges_nm}
              counts={observation.recorded_counts} color="#047857" />
          </>}
        </> : <>
          <SpectrumChart physicalXAxis x={observation.setpoints_nm} xLabel="扫描设定 / nm" series={[
            { name: '原始期望', data: observation.expected_raw_counts, color: '#1d4ed8' },
            ...(observation.sampled_raw_counts
              ? [{ name: '原始随机观测', data: observation.sampled_raw_counts, color: '#047857' }] : []),
          ]} />
          <p className="mt-2 text-sm text-slate-600">
            蓝色为各点原始期望，包含暗计数。
            {observation.sampled_raw_counts && '绿色为随机观测。'}
            {' '}{observation.setpoints_nm.length} 个设定点 ·
            每窗 {observation.time_bin_edges_s.length - 1} 个时间箱 ·
            每点 {observation.acquired_windows[0]} 个累积窗 ·
            有效采集 {observation.live_time_s[0].toPrecision(4)} s
          </p>
        </>}
      </div>
      <div className={panel}>
        <h3 className="font-semibold">来源与导出</h3>
        <p className="my-2 text-sm text-slate-600">合成证据 · 运行 {result.run_id}</p>
        <ul className="mb-3 space-y-1 text-sm text-slate-700">
          {result.source_records.map((source) => (
            <li key={source.species}>
              {source.species} · NIST ASD {source.database_version}{' '}
              <code title={source.raw_sha256}>{source.raw_sha256.slice(0, 19)}…</code>
            </li>
          ))}
          <li>出射谱 <code title={result.spectrum_sha256}>{result.spectrum_sha256.slice(0, 19)}…</code></li>
          <li>仪器配置 <code title={result.instrument_sha256}>{result.instrument_sha256.slice(0, 19)}…</code></li>
        </ul>
        <div className="flex flex-wrap gap-3 text-sm text-blue-700">
          <a className="underline" href={result.artifacts['result.json']} download>下载全分辨率结果</a>
          <a className="underline" href={result.artifacts['manifest.json']} download>下载来源清单</a>
          <a className="underline" href={result.artifacts['receipt.json']} download>下载运行凭据</a>
        </div>
      </div>
    </section>
  )
}
