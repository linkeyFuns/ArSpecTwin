import type { VirtualLabState } from './useVirtualLab'
import { cardCls, fieldCls } from './styles'

export function InstrumentForm({
  presets, instrumentEnabled, setInstrumentEnabled, inputTab, setInputTab, activeConfig,
  scanning, matchingPresets, jsonText, setJsonText, saveId, setSaveId, sampleSeedEnabled,
  setSampleSeedEnabled, saveArtifacts, setSaveArtifacts, randomSeed, setRandomSeed, groovesMm,
  setGroovesMm, orderM, setOrderM, focalM, setFocalM, fNumber, setFNumber, entSlitUm,
  setEntSlitUm, exitSlitUm, setExitSlitUm, derivedOptics, observeResult, pending, updateConfig,
  selectPreset, physicsIsCurrent, runObserve, runDeriveOptics, saveCustomConfig,
  loadSavedConfig, openResults,
}: VirtualLabState['instrument'] & { openResults: () => void }) {
  return (
    <section className={cardCls}>
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-sm font-semibold text-slate-900">
          虚拟仪器配置
        </h3>
        <label className="flex items-center gap-1.5 text-xs font-medium text-slate-700">
          <input
            type="checkbox"
            checked={instrumentEnabled}
            onChange={(e) => setInstrumentEnabled(e.target.checked)}
          />
          启用虚拟仪器观测（关闭则直出物理谱）
        </label>
      </div>

      <div className="mb-3 flex gap-1 border-b border-slate-200 pb-2 text-xs">
        {(
          [
            ['quick', '快速参数'],
            ['advanced', '高级光栅推导（路径 B）'],
            ['json', 'JSON 配置导入/保存'],
          ] as const
        ).map(([k, lbl]) => (
          <button
            key={k}
            type="button"
            onClick={() => setInputTab(k)}
            className={`rounded px-2.5 py-1 ${
              inputTab === k
                ? 'bg-blue-600 font-medium text-white'
                : 'bg-slate-100 text-slate-700 hover:bg-slate-200'
            }`}
          >
            {lbl}
          </button>
        ))}
      </div>

      {inputTab === 'quick' && activeConfig && (
        <div className="grid gap-2.5 sm:grid-cols-2">
          <label className="grid gap-1 text-xs text-slate-700 sm:col-span-2">
            内置/硬件档案预设模板
            <select
              aria-label="虚拟仪器预设模板"
              className={fieldCls}
              value={activeConfig.config_id}
              onChange={(e) => selectPreset(e.target.value)}
            >
              {matchingPresets.map((p) => (
                <option key={p.config_id} value={p.config_id}>
                  {p.label} [{p.kind}]
                </option>
              ))}
              {!matchingPresets.some(
                (p) => p.config_id === activeConfig.config_id,
              ) && (
                <option value={activeConfig.config_id}>
                  {activeConfig.label}（已加载自定义） [{activeConfig.kind}]
                </option>
              )}
            </select>
          </label>
          <label className="grid gap-1 text-xs text-slate-700">
            观测起波 / nm
            <input
              type="number"
              step="any"
              className={fieldCls}
              value={activeConfig.band_min_nm}
              onChange={(e) =>
                updateConfig({ ...activeConfig, band_min_nm: Number(e.target.value) })
              }
            />
          </label>
          <label className="grid gap-1 text-xs text-slate-700">
            观测止波 / nm
            <input
              type="number"
              step="any"
              className={fieldCls}
              value={activeConfig.band_max_nm}
              onChange={(e) =>
                updateConfig({ ...activeConfig, band_max_nm: Number(e.target.value) })
              }
            />
          </label>
          <label className="grid gap-1 text-xs text-slate-700">
            {scanning ? '矩形通带全宽' : '仪器线型 FWHM'} / nm（来源：{activeConfig.ilsf_fwhm_nm?.source ?? 'unknown'}）
            <input
              type="number"
              step="any"
              disabled={activeConfig.kind === 'ideal_spectrum'}
              placeholder={activeConfig.ilsf_fwhm_nm?.value == null ? 'unknown / 无仪器' : ''}
              className={fieldCls}
              value={activeConfig.ilsf_fwhm_nm?.value ?? ''}
              onChange={(e) => {
                if (!e.target.value.trim()) return
                updateConfig({
                  ...activeConfig,
                  ilsf_fwhm_nm: {
                    unit: 'nm',
                    ...activeConfig.ilsf_fwhm_nm,
                    value: Number(e.target.value),
                    source: 'user_defined',
                    is_assumption: true,
                    reviewed: false,
                  },
                })
              }}
            />
          </label>
          <label className="grid gap-1 text-xs text-slate-700">
            采样通道/像素数
            <input
              type="number"
              className={fieldCls}
              value={activeConfig.n_channels}
              onChange={(e) =>
                updateConfig({ ...activeConfig, n_channels: Number(e.target.value) })
              }
            />
          </label>
          {activeConfig.requires_transient_source && (
            <>
              {(activeConfig.kind === 'gated_intensified_array'
                ? [['gate_delay_s', '门起点'], ['gate_width_s', '门宽']] as const
                : [['gate_delay_s', '触发延迟'], ['bin_width_s', '时间箱宽'],
                  ['trigger_jitter_sigma_s', '触发抖动标准差']] as const
              ).map(([key, label]) => (
                <label key={key} className="grid gap-1 text-xs text-slate-700">
                  {label} / s
                  <input type="number" min="0" step="any" className={fieldCls}
                    value={activeConfig[key]?.value ?? ''}
                    onChange={(e) => updateConfig({
                      ...activeConfig,
                      [key]: { value: Number(e.target.value), unit: 's',
                        source: 'user_defined', is_assumption: true, reviewed: false },
                    })} />
                </label>
              ))}
              {activeConfig.kind === 'pmt_mcs_time_resolved' && (
                ([['bin_count', '每窗时间箱数'], ['acquired_windows', '采集窗数']] as const).map(([key, label]) => (
                  <label key={key} className="grid gap-1 text-xs text-slate-700">
                    {label}
                    <input type="number" min="1" step="1" className={fieldCls}
                      value={activeConfig[key] ?? ''}
                      onChange={(e) => updateConfig({ ...activeConfig, [key]: Number(e.target.value) })} />
                  </label>
                ))
              )}
            </>
          )}
          <label className="flex items-center gap-2 text-xs text-slate-700 sm:col-span-2">
            <input
              type="checkbox"
              checked={sampleSeedEnabled}
              onChange={(e) => setSampleSeedEnabled(e.target.checked)}
            />
            生成随机噪声采样（种子）
            {sampleSeedEnabled && (
              <input
                type="number"
                className="w-28 rounded border border-slate-300 px-2 py-0.5 text-xs"
                value={randomSeed}
                onChange={(e) => setRandomSeed(Number(e.target.value))}
              />
            )}
          </label>
        </div>
      )}

      {inputTab === 'advanced' && (
        <div className="grid gap-2.5 sm:grid-cols-2">
          <label className="grid gap-1 text-xs text-slate-700">
            光栅刻线密度 / (lines/mm)
            <input
              type="number"
              className={fieldCls}
              value={groovesMm}
              onChange={(e) => setGroovesMm(Number(e.target.value))}
            />
          </label>
          <label className="grid gap-1 text-xs text-slate-700">
            衍射级次 m
            <input
              type="number"
              className={fieldCls}
              value={orderM}
              onChange={(e) => setOrderM(Number(e.target.value))}
            />
          </label>
          <label className="grid gap-1 text-xs text-slate-700">
            焦距 f / m
            <input
              type="number"
              step="any"
              className={fieldCls}
              value={focalM}
              onChange={(e) => setFocalM(Number(e.target.value))}
            />
          </label>
          <label className="grid gap-1 text-xs text-slate-700">
            光学 F 数
            <input
              type="number"
              step="any"
              className={fieldCls}
              value={fNumber}
              onChange={(e) => setFNumber(Number(e.target.value))}
            />
          </label>
          <label className="grid gap-1 text-xs text-slate-700">
            入射狭缝 / µm
            <input
              type="number"
              step="any"
              className={fieldCls}
              value={entSlitUm}
              onChange={(e) => setEntSlitUm(Number(e.target.value))}
            />
          </label>
          <label className="grid gap-1 text-xs text-slate-700">
            出射狭缝 / µm（可留空不编造）
            <input
              type="text"
              placeholder="留空=unknown"
              className={fieldCls}
              value={exitSlitUm}
              onChange={(e) => setExitSlitUm(e.target.value)}
            />
          </label>
          <div className="sm:col-span-2">
            <button
              type="button"
              disabled={pending}
              onClick={runDeriveOptics}
              className="rounded bg-indigo-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-indigo-700 disabled:opacity-50"
            >
              估算仪器通带与分辨率
            </button>
          </div>
          {derivedOptics && (
            <div className="rounded bg-indigo-50 p-2.5 text-xs text-indigo-900 sm:col-span-2">
              <div>
                倒线色散：
                {derivedOptics.reciprocal_linear_dispersion_nm_per_mm.value?.toFixed(3)} nm/mm ·
                狭缝通带：{derivedOptics.slit_bandpass_nm.value?.toFixed(4)} nm · 衍射极限：
                {derivedOptics.diffraction_limit_nm.value?.toFixed(4)} nm ·{' '}
                <strong>
                  估算 FWHM：{derivedOptics.estimated_fwhm_nm.value?.toFixed(4)} nm
                </strong>
              </div>
              <div className="mt-1 text-[11px] text-indigo-700">
                {derivedOptics.approximation_notes.join('；')}
              </div>
            </div>
          )}
        </div>
      )}

      {inputTab === 'json' && (
        <div className="grid gap-2">
          <div className="flex flex-wrap items-center gap-2">
            <input
              type="text"
              aria-label="保存配置ID"
              className="w-44 rounded border border-slate-300 px-2 py-1 text-xs"
              value={saveId}
              onChange={(e) => setSaveId(e.target.value)}
            />
            <button
              type="button"
              disabled={pending}
              onClick={saveCustomConfig}
              className="rounded bg-slate-800 px-2.5 py-1 text-xs text-white hover:bg-slate-700"
            >
              保存配置到工作区
            </button>
            {(presets?.saved_configs.length ?? 0) > 0 && (
              <select
                aria-label="加载已存配置"
                className="rounded border border-slate-300 px-2 py-1 text-xs"
                defaultValue=""
                onChange={(e) => loadSavedConfig(e.target.value)}
              >
                <option value="">加载已存配置…</option>
                {presets?.saved_configs.map((c) => (
                  <option key={c.config_id} value={c.config_id}>
                    {c.config_id} ({c.kind})
                  </option>
                ))}
              </select>
            )}
          </div>
          <textarea
            aria-label="虚拟仪器配置JSON"
            rows={8}
            className="w-full rounded border border-slate-300 font-mono text-xs p-2"
            value={jsonText}
            onChange={(e) => setJsonText(e.target.value)}
          />
        </div>
      )}

      <label className="mt-3 flex items-center gap-2 text-xs text-slate-700">
        <input type="checkbox" checked={saveArtifacts}
          onChange={(e) => setSaveArtifacts(e.target.checked)} />
        保存完整科研产物
      </label>
      <div className="mt-3 flex flex-wrap gap-2">
        <button
          type="button"
          disabled={pending}
          onClick={() => runObserve(false)}
          className="rounded bg-blue-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-blue-700 disabled:opacity-50"
        >
          重新求解物理并运行观测
        </button>
        <button
          type="button"
          disabled={pending || !physicsIsCurrent}
          onClick={() => runObserve(true)}
          className="rounded bg-emerald-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-emerald-700 disabled:opacity-50"
        >
          仅切换/重算仪器观测（复用物理源谱）
        </button>
        {observeResult && (
          <button type="button" onClick={openResults} className="workbench-secondary">
            查看运行结果
          </button>
        )}
      </div>
    </section>
  )
}
