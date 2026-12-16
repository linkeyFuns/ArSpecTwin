import type { SceneFormState } from './useSceneReference'
import type { ApiSchemas } from '../../types/api.generated'
type LabPlasma = ApiSchemas['LabPlasma']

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

export function SceneReferenceForm({
  status, population, setPopulation, instrument, setPresetId, broadening,
  setBroadening, species, setSpecies, sample, setSample, pending,
  presets, activePreset, pNum, pStr, switchInstrument, execute,
}: SceneFormState) {
  return (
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
                onChange={(event) => setPopulation(event.target.value as LabPlasma['population_mode'])}>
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
              <select className={field} value={broadening} onChange={(event) => setBroadening(event.target.value as LabPlasma['broadening_mode'])}>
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
  )
}
