import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { SpectrumChart } from './SpectrumChart'
import { StepSpectrum } from './StepSpectrum'
import { VirtualInstrumentLab } from './VirtualInstrumentLab'

interface InstrumentPreset {
  preset_id: string
  label: string
  kind: 'array' | 'sr430'
  summary: string
  sampling_fwhm_nm: number
  parameters: Record<string, number | string | boolean>
}

interface LabStatus {
  available: boolean
  ar_ii_available: boolean
  reason: string | null
  ar_ii_reason: string | null
  supported_band_nm?: [number, number]
  instrument_presets?: InstrumentPreset[]
}

interface ArrayObservation {
  kind: 'array'
  pixel_centers_nm: number[]
  pixel_edges_nm: number[]
  expected_linear_counts: number[]
  recorded_counts: number[]
  stochastic_sample: boolean
  saturated_mask: boolean[]
  bad_pixel_mask: boolean[]
  exposure_s: number
}

interface ScanObservation {
  kind: 'sr430'
  setpoints_nm: number[]
  expected_raw_counts: number[]
  sampled_raw_counts: number[] | null
  time_bin_edges_s: number[]
  live_time_s: number[]
  acquired_windows: number[]
}

interface RunResult {
  run_id: string
  spectrum_sha256: string
  instrument_sha256: string
  line_counts: Record<string, number>
  source_records: Array<{ species: string; database_version: string; raw_sha256: string }>
  spectrum: {
    wavelength_nm: number[]
    intrinsic_W_m2_sr_nm: number[]
    emergent_W_m2_sr_nm: number[]
    full_point_count: number
  }
  observation: ArrayObservation | ScanObservation
  artifacts: Record<string, string>
}

const api = '/api/scene-lab'
const field = 'w-full rounded border border-slate-300 bg-white px-2.5 py-2 text-sm text-slate-900'
const panel = 'rounded-lg border border-slate-200 bg-white p-5'

function NumberInput({ name, label, value, min, max, step = 'any' }: {
  name: string
  label: string
  value: number
  min?: number
  max?: number
  step?: string
}) {
  return (
    <label className="grid gap-1 text-sm text-slate-700">
      {label}
      <input key={name} className={field} required type="number" name={name}
        defaultValue={value} min={min} max={max} step={step} />
    </label>
  )
}

function TextInput({ name, label, value }: { name: string; label: string; value: string }) {
  return (
    <label className="grid gap-1 text-sm text-slate-700">
      {label}
      <input key={name} className={field} required type="text" name={name} defaultValue={value} maxLength={64} />
    </label>
  )
}

async function readResult<T>(response: Response): Promise<T> {
  const value = await response.json()
  if (response.ok) return value as T
  if (typeof value.detail === 'string') throw new Error(value.detail)
  if (Array.isArray(value.detail)) {
    throw new Error(value.detail.map((entry: { msg: string }) => entry.msg).join('；'))
  }
  throw new Error('场景请求失败（HTTP ' + response.status + '）')
}

export function SceneLab() {
  const [labMode, setLabMode] = useState<'v08_virtual' | 'v05_archive'>('v08_virtual')
  const [status, setStatus] = useState<LabStatus | null>(null)
  const [population, setPopulation] = useState('boltzmann_neutral_gas')
  const [instrument, setInstrument] = useState<'array' | 'sr430'>('array')
  const [presetId, setPresetId] = useState('array-standard')
  const [broadening, setBroadening] = useState('doppler_gas_temperature')
  const [species, setSpecies] = useState('neutral')
  const [sample, setSample] = useState(false)
  const [pending, setPending] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [result, setResult] = useState<RunResult | null>(null)

  const presets = (status?.instrument_presets ?? []).filter((item) => item.kind === instrument)
  const activePreset = presets.find((item) => item.preset_id === presetId) ?? presets[0] ?? null
  const pNum = (key: string, fallback: number) => {
    const raw = activePreset?.parameters[key]
    return typeof raw === 'number' ? raw : fallback
  }
  const pStr = (key: string, fallback: string) => {
    const raw = activePreset?.parameters[key]
    return typeof raw === 'string' ? raw : fallback
  }

  function switchInstrument(next: 'array' | 'sr430') {
    setInstrument(next)
    const first = (status?.instrument_presets ?? []).find((item) => item.kind === next)
    setPresetId(first ? first.preset_id : next === 'array' ? 'array-standard' : 'sr430-standard')
  }

  useEffect(() => {
    const controller = new AbortController()
    fetch(api + '/status', { signal: controller.signal })
      .then(readResult<LabStatus>).then(setStatus)
      .catch((cause: unknown) => {
        if (!controller.signal.aborted) setError(cause instanceof Error ? cause.message : '无法读取场景数据')
      })
    return () => controller.abort()
  }, [])

  async function execute(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const num = (name: string) => Number(form.get(name))
    const band = (prefix: string) => ({ min_nm: num(prefix + 'Min'), max_nm: num(prefix + 'Max') })
    const seed = form.has('sample') ? num('seed') : null
    const str = (name: string, fallback: string) => {
      const value = form.get(name)
      return typeof value === 'string' && value.trim().length > 0 ? value.trim() : fallback
    }
    const observation = instrument === 'array'
      ? {
          kind: instrument,
          ...band('det'),
          random_seed: seed,
          instrument_label: str('instrumentLabel', 'scene-lab-vacuum-synthetic-array/1'),
          exposure_s: num('exposure'),
          fwhm_nm: num('resolution'),
          fwhm_end_nm: num('fwhmEnd'),
          ilsf_lorentz_fraction: num('lorentzFraction'),
          pixels: num('pixels'),
          response_start: num('responseStart'),
          response_end: num('responseEnd'),
          conversion_counts_m2_sr_per_joule: num('conversion'),
          dark_rate_counts_s: num('darkRate'),
          read_noise_std_counts: num('readNoise'),
          full_well_counts: num('fullWell'),
          adc_bits: num('adcBits'),
          nonlinearity_curvature: num('nonlinearity'),
        }
      : {
          kind: instrument,
          ...band('det'),
          random_seed: seed,
          instrument_label: str('instrumentLabel', 'scene-lab-synthetic-sr430/1'),
          grating: num('grating'),
          entrance_slit_um: num('entranceSlit'),
          exit_slit_um: num('exitSlit'),
          passband_nm: num('resolution'),
          setpoints: num('points'),
          bin_width_s: num('binWidth'),
          bin_count: num('bins'),
          time_zero_s: num('timeZero'),
          windows: num('windows'),
          quantum_efficiency_start: num('qeStart'),
          quantum_efficiency_end: num('qeEnd'),
          collection_etendue_m2_sr: num('etendue'),
          monochromator_transmission: num('transmission'),
          wavelength_offset_pm: num('wavelengthOffset'),
          dark_rate_counts_s: num('darkRate'),
          maximum_linear_rate_counts_s: num('maxLinearRate'),
          synthetic_test_only: true,
        }
    const plasma = {
      population_mode: population,
      excitation_temperature_eV: num('temperature'),
      ...(population === 'boltzmann_neutral_gas'
        ? { neutral_argon_density_m3: num('density'), line_of_sight_m: num('path') }
        : { total_upper_column_density_m2: num('column') }),
      gas_temperature_K: num('gasTemperature'),
      broadening_mode: broadening,
      ...(broadening === 'manual' ? { intrinsic_gaussian_sigma_pm: num('sigma'),
        intrinsic_lorentz_hwhm_pm: num('gamma') } : {}),
      self_absorption_mode: form.has('slab') ? 'boltzmann_lower_levels' : 'none',
      include_ar_ii: species === 'mixed',
      ...(species === 'mixed' ? { ar_ii_ion_fraction: num('ionFraction'),
        ar_ii_excitation_temperature_eV: num('ionTemperature') } : {}),
      wavelength_min_nm: num('lineMin'),
      wavelength_max_nm: num('lineMax'),
    }
    setPending(true)
    setError(null)
    setResult(null)
    try {
      const response = await fetch(api + '/run', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          wavelength_medium: form.get('medium'), plasma,
          source_domain: band('source'), source_sampling_fwhm_nm: num('sampling'),
          instrument: observation,
        }),
      })
      setResult(await readResult<RunResult>(response))
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : '场景计算失败')
    } finally {
      setPending(false)
    }
  }

  return (
    <section className="space-y-5">
      <div className="flex flex-wrap items-center gap-2 rounded-lg border border-slate-200 bg-white px-4 py-2.5 text-xs">
        <span className="font-semibold text-slate-700">实验室视图：</span>
        <button
          type="button"
          onClick={() => setLabMode('v08_virtual')}
          className={`rounded px-3 py-1 ${
            labMode === 'v08_virtual'
              ? 'bg-blue-600 font-medium text-white'
              : 'bg-slate-100 text-slate-700 hover:bg-slate-200'
          }`}
        >
          V0.8 参数化虚拟仪器孪生（可关闭仪器/复用源谱）
        </button>
        <button
          type="button"
          onClick={() => setLabMode('v05_archive')}
          className={`rounded px-3 py-1 ${
            labMode === 'v05_archive'
              ? 'bg-slate-900 font-medium text-white'
              : 'bg-slate-100 text-slate-700 hover:bg-slate-200'
          }`}
        >
          V0.5 完整归档工作台（兼容旧导出）
        </button>
      </div>
      {labMode === 'v08_virtual' ? (
        <VirtualInstrumentLab />
      ) : (
        <div className="space-y-5">
      <header>
        <h2 className="text-xl font-semibold">虚拟光谱实验室</h2>
        <p className="mt-2 text-sm text-slate-600">
          配置真空氩等离子体（190–1150 nm · 截断 Boltzmann），计算本征谱与出射谱，并选择多样化的阵列像素或 SR430 扫描仪器条件。
          可切换典型仪器预设或展开调整合成响应和采集参数。全部结果标注为合成假设。
        </p>
      </header>
      {status && !status.available && <p role="status" className="text-amber-800">{status.reason}</p>}
      <form onSubmit={execute} className="space-y-4">
        <fieldset className={panel} disabled={pending} aria-label="物种与等离子体">
          <h3 className="mb-3 font-semibold">物种与等离子体</h3>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <label className="grid gap-1 text-sm text-slate-700">
              物种
              <select name="species" className={field} value={species}
                onChange={(event) => setSpecies(event.target.value)}>
                <option value="neutral">Ar I</option>
                <option value="mixed" disabled={!status?.ar_ii_available}>Ar I + Ar II</option>
              </select>
            </label>
            <label className="grid gap-1 text-sm text-slate-700">
              布居模型
              <select className={field} value={population}
                onChange={(event) => setPopulation(event.target.value)}>
                <option value="boltzmann_neutral_gas">截断 Boltzmann · 气体密度</option>
                <option value="boltzmann_upper_column">截断 Boltzmann · 给定上态柱密度</option>
              </select>
            </label>
            <NumberInput name="temperature" label="Ar I 激发温度 / eV" value={0.7} min={0.11} max={10} />
            <NumberInput name="gasTemperature" label="气体温度 / K" value={400} min={100} max={20000} />
            {population === 'boltzmann_neutral_gas' ? <>
              <NumberInput name="density" label="中性氩密度 / m⁻³" value={1e18} min={1} max={1e26} />
              <NumberInput name="path" label="光程 / m" value={0.05} min={0.0001} max={100} />
            </> : (
              <NumberInput name="column" label="上态柱密度 / m⁻²" value={1e12} min={1} max={1e26} />
            )}
            {species === 'mixed' && <>
              <NumberInput name="ionFraction" label="Ar II 相对密度" value={0.01} min={0.00001} max={10} />
              <NumberInput name="ionTemperature" label="Ar II 激发温度 / eV" value={1.8} min={0.21} max={15} />
            </>}
            <label className="grid gap-1 text-sm text-slate-700">
              线型展宽
              <select className={field} value={broadening} onChange={(event) => setBroadening(event.target.value)}>
                <option value="doppler_gas_temperature">热多普勒</option>
                <option value="physical_plasma">物理展宽</option>
                <option value="manual">给定 Gaussian / Lorentz 宽度</option>
              </select>
            </label>
            {broadening === 'manual' && <>
              <NumberInput name="sigma" label="Gaussian σ / pm" value={20} min={0} max={500} />
              <NumberInput name="gamma" label="Lorentz 半高半宽 / pm" value={0} min={0} max={500} />
            </>}
          </div>
          {status && !status.ar_ii_available && <p className="mt-3 text-sm text-amber-800">{status.ar_ii_reason}</p>}
          <label className="mt-3 inline-flex items-center gap-2 text-sm">
            <input key={population} type="checkbox" name="slab" disabled={population !== 'boltzmann_neutral_gas'} />
            均匀平板自吸收（气体密度模式）
          </label>
        </fieldset>
        <fieldset className={panel} disabled={pending} aria-label="光谱范围与仪器">
          <h3 className="mb-3 font-semibold">光谱范围与仪器</h3>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <label className="grid gap-1 text-sm text-slate-700">
              波长介质
              <select className={field} name="medium" defaultValue="vacuum">
                <option value="vacuum">真空</option>
                <option value="air" disabled>空气（现有历史工作台）</option>
              </select>
            </label>
            <label className="grid gap-1 text-sm text-slate-700">
              仪器类型
              <select className={field} value={instrument}
                onChange={(event) => switchInstrument(event.target.value === 'sr430' ? 'sr430' : 'array')}>
                <option value="array">通用阵列</option>
                <option value="sr430">SR430 合成扫描（单色仪 + PMT）</option>
              </select>
            </label>
            {presets.length > 0 && (
              <label className="grid gap-1 text-sm text-slate-700 sm:col-span-2">
                典型仪器条件预设
                <select className={field} value={activePreset?.preset_id ?? ''}
                  onChange={(event) => setPresetId(event.target.value)}>
                  {presets.map((item) => (
                    <option key={item.preset_id} value={item.preset_id}>{item.label}</option>
                  ))}
                </select>
              </label>
            )}
            <NumberInput name="lineMin" label="选线下限 / nm" value={808} min={190} max={1150} />
            <NumberInput name="lineMax" label="选线上限 / nm" value={816} min={190} max={1150} />
            <NumberInput name="sourceMin" label="源积分下限 / nm" value={808} min={190} max={1150} />
            <NumberInput name="sourceMax" label="源积分上限 / nm" value={816} min={190} max={1150} />
            <NumberInput name="sampling" label="源谱采样尺度 / nm"
              value={0.06} min={0.005} max={5} />
            <NumberInput name="detMin" label="观测下限 / nm" value={810} min={190} max={1150} />
            <NumberInput name="detMax" label="观测上限 / nm" value={814} min={190} max={1150} />
          </div>
          {activePreset && (
            <p className="mt-2 text-xs text-slate-600">
              {activePreset.summary} · 建议源谱采样尺度 {activePreset.sampling_fwhm_nm} nm，可手动调整。
            </p>
          )}
          <div key={instrument + '-' + (activePreset?.preset_id ?? 'default')} className="mt-3 space-y-3">
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
              {instrument === 'array' ? <>
                <NumberInput name="resolution" label="起点仪器 FWHM / nm" value={pNum('fwhm_nm', 0.1)} min={0.01} max={5} />
                <NumberInput name="exposure" label="曝光时间 / s" value={pNum('exposure_s', 0.03)} min={0.0001} max={30} />
                <NumberInput name="pixels" label="像素数" value={pNum('pixels', 256)} min={8} max={2048} step="1" />
                <NumberInput name="lorentzFraction" label="ILSF Lorentz 占比" value={pNum('ilsf_lorentz_fraction', 0)} min={0} max={1} />
              </> : <>
                <NumberInput name="resolution" label="矩形通带 / nm" value={pNum('passband_nm', 0.15)} min={0.02} max={5} />
                <NumberInput name="points" label="扫描点数" value={pNum('setpoints', 81)} min={2} max={512} step="1" />
                <NumberInput name="binWidth" label="时间箱宽 / s" value={pNum('bin_width_s', 0.005)} min={0.000001} max={1} />
                <NumberInput name="bins" label="每窗时间箱数" value={pNum('bin_count', 20)} min={1} max={1024} step="1" />
                <NumberInput name="windows" label="每点累计窗数" value={pNum('windows', 3)} min={1} max={1000} step="1" />
              </>}
              <label className="flex items-center gap-2 text-sm">
                <input type="checkbox" name="sample" checked={sample}
                  onChange={(event) => setSample(event.target.checked)} />
                生成随机观测
              </label>
              {sample && <NumberInput name="seed" label="随机种子" value={42} min={0} max={2147483647} step="1" />}
            </div>
            <details className="rounded border border-slate-200 bg-slate-50 p-3">
              <summary className="cursor-pointer text-sm font-medium text-slate-700">
                高级合成仪器参数
              </summary>
              <div className="mt-3 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                {instrument === 'array' ? <>
                  <TextInput name="instrumentLabel" label="设备标识"
                    value={pStr('instrument_label', 'scene-lab-vacuum-synthetic-array/1')} />
                  <NumberInput name="fwhmEnd" label="终点仪器 FWHM / nm" value={pNum('fwhm_end_nm', 0.1)} min={0.01} max={5} />
                  <NumberInput name="responseStart" label="起点相对响应" value={pNum('response_start', 1)} min={0.001} max={100} />
                  <NumberInput name="responseEnd" label="终点相对响应" value={pNum('response_end', 1)} min={0.001} max={100} />
                  <NumberInput name="conversion" label="灵敏度转换系数 / counts·m²·sr·J⁻¹"
                    value={pNum('conversion_counts_m2_sr_per_joule', 1e4)} min={0.001} max={1e12} />
                  <NumberInput name="darkRate" label="暗计数率 / counts·s⁻¹" value={pNum('dark_rate_counts_s', 8)} min={0} max={1e7} />
                  <NumberInput name="readNoise" label="读出噪声 σ / counts" value={pNum('read_noise_std_counts', 2)} min={0} max={1e5} />
                  <NumberInput name="fullWell" label="满阱饱和 / counts" value={pNum('full_well_counts', 1e5)} min={1} max={1e9} />
                  <NumberInput name="adcBits" label="ADC 位深 / bit" value={pNum('adc_bits', 16)} min={8} max={24} step="1" />
                  <NumberInput name="nonlinearity" label="非线性曲率" value={pNum('nonlinearity_curvature', 0)} min={-0.5} max={0.5} />
                </> : <>
                  <TextInput name="instrumentLabel" label="设备标识"
                    value={pStr('instrument_label', 'scene-lab-synthetic-sr430/1')} />
                  <label className="grid gap-1 text-sm text-slate-700">
                    光栅编号（配置标识）
                    <select className={field} name="grating" defaultValue={String(pNum('grating', 2))}>
                      <option value="1">光栅 1</option>
                      <option value="2">光栅 2</option>
                    </select>
                  </label>
                  <NumberInput name="entranceSlit" label="入射狭缝 / μm（配置标识）" value={pNum('entrance_slit_um', 50)} min={1} max={5000} />
                  <NumberInput name="exitSlit" label="出射狭缝 / μm（配置标识）" value={pNum('exit_slit_um', 100)} min={1} max={5000} />
                  <NumberInput name="timeZero" label="时间零点 / s" value={pNum('time_zero_s', 0)} min={-10} max={10} />
                  <NumberInput name="qeStart" label="起点 PMT 量子效率" value={pNum('quantum_efficiency_start', 0.5)} min={0.001} max={1} />
                  <NumberInput name="qeEnd" label="终点 PMT 量子效率" value={pNum('quantum_efficiency_end', 0.5)} min={0.001} max={1} />
                  <NumberInput name="etendue" label="集光展度 / m²·sr" value={pNum('collection_etendue_m2_sr', 1e-15)} min={1e-24} max={1e-4} />
                  <NumberInput name="transmission" label="单色仪透过率" value={pNum('monochromator_transmission', 0.25)} min={0.001} max={1} />
                  <NumberInput name="wavelengthOffset" label="波长偏置 / pm" value={pNum('wavelength_offset_pm', 0)} min={-5000} max={5000} />
                  <NumberInput name="darkRate" label="PMT 暗计数率 / counts·s⁻¹" value={pNum('dark_rate_counts_s', 8)} min={0} max={1e7} />
                  <NumberInput name="maxLinearRate" label="线性计数率上限 / counts·s⁻¹"
                    value={pNum('maximum_linear_rate_counts_s', 1e6)} min={1} max={1e10} />
                </>}
              </div>
              {instrument === 'sr430' && (
                <p className="mt-3 text-sm text-slate-600">
                  光栅和狭缝用于标识配置。请按该配置独立填写通带、透过率和响应。
                </p>
              )}
            </details>
          </div>
        </fieldset>
        <button type="submit" disabled={pending || !status?.available}
          className="rounded bg-blue-700 px-4 py-2 text-sm font-medium text-white disabled:bg-slate-400">
          {pending ? '计算中…' : '运行场景'}
        </button>
      </form>
      {error && <p role="alert" className="rounded border border-red-200 bg-red-50 p-3 text-sm text-red-800">{error}</p>}
      {result && <SceneLabResults result={result} />}
        </div>
      )}
    </section>
  )
}

function SceneLabResults({ result }: { result: RunResult }) {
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
        <h3 className="mb-2 font-semibold">{observation.kind === 'array' ? '阵列像素期望计数' : 'SR430 扫描原始计数'}</h3>
        {observation.kind === 'array' ? <>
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
