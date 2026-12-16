import type { VirtualLabState } from './useVirtualLab'
import { cardCls, fieldCls } from './styles'

export function SourceForm({
  speciesMode, sourceMinNm, setSourceMinNm, sourceMaxNm, setSourceMaxNm, samplingFwhmNm,
  setSamplingFwhmNm, texcEv, setTexcEv, tgasK, setTgasK, populationMode, setPopulationMode,
  neutralArDensity, setNeutralArDensity, losM, setLosM, colDensity, setColDensity, arIiTexcEv,
  setArIiTexcEv, setArIiAbundance, setConvertedAbundance, displayedAbundance,
  arIiUpperColumnRatio, setArIiUpperColumnRatio, savePhysicsArtifacts, setSavePhysicsArtifacts,
  n2TrotK, setN2TrotK, n2ColDensity, setN2ColDensity, arPopulations, setArPopulations,
  mixedTriplet, setMixedTriplet, driveText, setDriveText, transientMethod, setTransientMethod,
  isTransient, isMixed, crConditions, setCrConditions, electronTemperatureEv,
  setElectronTemperatureEv, eedfText, setEedfText, energyGapConvention, setEnergyGapConvention,
  isCrSource, physicsResult, pending, physicsIsCurrent, changeAbundanceKind, runSynthesizeOnly,
  openInstrument, openResults,
}: VirtualLabState['source'] & { openInstrument: () => void; openResults: () => void }) {
  return (
    <section className={cardCls}>
      <h3 className="mb-3 text-sm font-semibold text-slate-900">
        等离子体与源谱参数
      </h3>
      <div className="grid gap-3 sm:grid-cols-2">
        <label className="grid gap-1 text-xs text-slate-700">
          源谱起始波长 / nm
          <input
            type="number"
            step="any"
            className={fieldCls}
            value={sourceMinNm}
            onChange={(e) => setSourceMinNm(Number(e.target.value))}
          />
        </label>
        <label className="grid gap-1 text-xs text-slate-700">
          源谱终止波长 / nm
          <input
            type="number"
            step="any"
            className={fieldCls}
            value={sourceMaxNm}
            onChange={(e) => setSourceMaxNm(Number(e.target.value))}
          />
        </label>
        {speciesMode === 'n2_sps' || speciesMode === 'n2_triplet' || isMixed ? (
          <>
            <label className="grid gap-1 text-xs text-slate-700">
              转动温度 T_rot / K
              <input
                type="number"
                step="any"
                className={fieldCls}
                value={n2TrotK}
                onChange={(e) => setN2TrotK(Number(e.target.value))}
              />
            </label>
            <label className="grid gap-1 text-xs text-slate-700">
              上态柱密度 N_v0 / m⁻²
              <input
                type="number"
                step="any"
                className={fieldCls}
                value={n2ColDensity}
                onChange={(e) => setN2ColDensity(Number(e.target.value))}
              />
            </label>
            {isMixed && (
              <>
                {([
                  ['ar_blend_population_m3', 'Ar I 混叠线的上态密度 / m⁻³'],
                  ['ar_isolated_population_m3', 'Ar I 孤立线的上态密度 / m⁻³'],
                ] as const).map(([key, label]) => (
                  <label key={key} className="grid gap-1 text-xs text-slate-700">
                    {label}
                    <input type="number" step="any" className={fieldCls} value={arPopulations[key]}
                      onChange={(e) => setArPopulations({ ...arPopulations, [key]: Number(e.target.value) })} />
                  </label>
                ))}
                <label className="grid gap-1 text-xs text-slate-700">
                  光程 L / m
                  <input type="number" step="any" className={fieldCls} value={losM}
                    onChange={(e) => setLosM(Number(e.target.value))} />
                </label>
                <label className="flex items-center gap-2 text-xs text-slate-700">
                  <input type="checkbox" checked={mixedTriplet}
                    onChange={(e) => setMixedTriplet(e.target.checked)} />
                  对 N₂ 使用三重态精细结构参考谱
                </label>
              </>
            )}
          </>
        ) : isTransient ? (
          <>
            <label className="grid gap-1 text-xs text-slate-700">
              刚性 ODE 求解方法
              <select className={fieldCls} value={transientMethod}
                onChange={(e) => setTransientMethod(e.target.value as typeof transientMethod)}>
                <option value="Radau">Radau</option>
                <option value="BDF">BDF</option>
              </select>
            </label>
            <label className="grid gap-1 text-xs text-slate-700 sm:col-span-2">
              瞬态驱动 JSON（节点时间以 s 为单位，节点间线性插值）
              <textarea className={`${fieldCls} font-mono`} rows={8} value={driveText}
                onChange={(e) => setDriveText(e.target.value)} />
            </label>
          </>
        ) : isCrSource ? (
          <>
            {([
              ['electron_density_m3', '电子密度 / m⁻³'],
              ['neutral_argon_density_m3', '中性氩密度 / m⁻³'],
              ['beta_1s4', '1s4 逃逸因子'],
              ['beta_1s2', '1s2 逃逸因子'],
            ] as const).map(([key, label]) => (
              <label key={key} className="grid gap-1 text-xs text-slate-700">
                {label}
                <input type="number" step="any" className={fieldCls} value={crConditions[key]}
                  onChange={(e) => setCrConditions({ ...crConditions, [key]: Number(e.target.value) })} />
              </label>
            ))}
            <label className="grid gap-1 text-xs text-slate-700">
              光程 L / m
              <input type="number" step="any" className={fieldCls} value={losM}
                onChange={(e) => setLosM(Number(e.target.value))} />
            </label>
            {speciesMode === 'm2_cr' ? (
              <label className="grid gap-1 text-xs text-slate-700">
                电子温度 / eV
                <input type="number" step="any" className={fieldCls} value={electronTemperatureEv}
                  onChange={(e) => setElectronTemperatureEv(Number(e.target.value))} />
              </label>
            ) : (
              <>
                <label className="grid gap-1 text-xs text-slate-700">
                  逆向速率能隙约定
                  <select className={fieldCls} value={energyGapConvention}
                    onChange={(e) => setEnergyGapConvention(e.target.value as typeof energyGapConvention)}>
                    <option value="atomic_gap">原子能级差</option>
                    <option value="nominal_threshold">截面表名义阈值</option>
                  </select>
                </label>
                <label className="grid gap-1 text-xs text-slate-700 sm:col-span-2">
                  电子能量概率密度 JSON（energy_eV、probability_per_eV、omitted_probability、description）
                  <textarea className={fieldCls} rows={4} value={eedfText}
                    onChange={(e) => setEedfText(e.target.value)} />
                </label>
              </>
            )}
          </>
        ) : (
          <>
            <label className="grid gap-1 text-xs text-slate-700 sm:col-span-2">
              Ar 玻尔兹曼布居归一化模式（D-R1-01 显式区分）
              <select
                className={fieldCls}
                value={populationMode}
                onChange={(e) =>
                  setPopulationMode(
                    e.target.value as 'boltzmann_upper_column' | 'boltzmann_neutral_gas',
                  )
                }
              >
                <option value="boltzmann_upper_column">
                  给定上态总柱密度（消费 N_upper，不含隐式 n_Ar）
                </option>
                <option value="boltzmann_neutral_gas">
                  中性气体截断玻尔兹曼（消费 n_Ar 与光程 L）
                </option>
              </select>
            </label>
            <label className="grid gap-1 text-xs text-slate-700">
              激发温度 T_exc / eV
              <input
                type="number"
                step="any"
                className={fieldCls}
                value={texcEv}
                onChange={(e) => setTexcEv(Number(e.target.value))}
              />
            </label>
            <label className="grid gap-1 text-xs text-slate-700">
              气体温度 T_g / K
              <input
                type="number"
                step="any"
                className={fieldCls}
                value={tgasK}
                onChange={(e) => setTgasK(Number(e.target.value))}
              />
            </label>
            {populationMode === 'boltzmann_upper_column' ? (
              <label className="grid gap-1 text-xs text-slate-700">
                Ar I 上态总柱密度 N_upper / m⁻²
                <input
                  type="number"
                  step="any"
                  className={fieldCls}
                  value={colDensity}
                  onChange={(e) => setColDensity(Number(e.target.value))}
                />
              </label>
            ) : (
              <>
                <label className="grid gap-1 text-xs text-slate-700">
                  中性氩体密度 n_Ar / m⁻³
                  <input
                    type="number"
                    step="any"
                    className={fieldCls}
                    value={neutralArDensity}
                    onChange={(e) => setNeutralArDensity(Number(e.target.value))}
                  />
                </label>
                <label className="grid gap-1 text-xs text-slate-700">
                  光程 L / m
                  <input
                    type="number"
                    step="any"
                    className={fieldCls}
                    value={losM}
                    onChange={(e) => setLosM(Number(e.target.value))}
                  />
                </label>
              </>
            )}
            {speciesMode === 'ar_i_ar_ii' && (
              <>
                <label className="grid gap-1 text-xs text-slate-700">
                  Ar II 激发温度 T_exc,II / eV
                  <input
                    type="number"
                    step="any"
                    className={fieldCls}
                    value={arIiTexcEv}
                    onChange={(e) => setArIiTexcEv(Number(e.target.value))}
                  />
                </label>
                {populationMode === 'boltzmann_neutral_gas' && (
                  <label className="grid gap-1 text-xs text-slate-700">
                    Ar II 含量物理量口径（D-R1-02）
                    <select
                      className={fieldCls}
                      disabled={pending}
                      value={displayedAbundance.kind}
                      onChange={(e) => void changeAbundanceKind(e.target.value as typeof displayedAbundance.kind)}
                    >
                      <option value="density_ratio">离子/中性密度比 r = n_Ar+ / n_Ar</option>
                      <option value="ionization_fraction">
                        单电离比例 x = n_Ar+ / (n_Ar + n_Ar+)
                      </option>
                    </select>
                  </label>
                )}
                <label className="grid gap-1 text-xs text-slate-700">
                  {populationMode === 'boltzmann_upper_column'
                    ? 'Ar II / Ar I 上态柱密度比（0 关闭 Ar II）'
                    : displayedAbundance.kind === 'density_ratio'
                      ? '离子/中性密度比 r（0 关闭 Ar II）'
                      : '单电离比例 x ∈ [0, 1)（0 关闭 Ar II）'}
                  <input
                    type="number"
                    step="any"
                    min={0}
                    className={fieldCls}
                    disabled={pending}
                    value={populationMode === 'boltzmann_upper_column' ? arIiUpperColumnRatio : displayedAbundance.value}
                    onChange={(e) => {
                      const value = Number(e.target.value)
                      if (populationMode === 'boltzmann_upper_column') {
                        setArIiUpperColumnRatio(value)
                      } else if (value !== displayedAbundance.value) {
                        setArIiAbundance({ kind: displayedAbundance.kind, value })
                        setConvertedAbundance(null)
                      }
                    }}
                  />
                </label>
              </>
            )}
          </>
        )}
        <label className="grid gap-1 text-xs text-slate-700 sm:col-span-2">
          源谱数值分辨率基准 FWHM / nm
          <input
            type="number"
            step="any"
            className={fieldCls}
            value={samplingFwhmNm}
            onChange={(e) => setSamplingFwhmNm(Number(e.target.value))}
          />
        </label>
      </div>
      <div className="mt-3 flex flex-wrap items-center gap-3">
        <button
          type="button"
          disabled={pending}
          onClick={runSynthesizeOnly}
          className="rounded bg-slate-900 px-3 py-1.5 text-xs font-medium text-white hover:bg-slate-800 disabled:opacity-50"
        >
          仅计算物理源谱（关闭仪器）
        </button>
        <label className="flex items-center gap-1.5 text-xs text-slate-700">
          <input
            type="checkbox"
            checked={savePhysicsArtifacts}
            onChange={(e) => setSavePhysicsArtifacts(e.target.checked)}
          />
          纯物理独立归档（含清单/凭据与冷重放）
        </label>
        {physicsIsCurrent && physicsResult && (
          <span className="self-center text-xs text-emerald-700">
            缓存已就绪：{physicsResult.physics_cache_id}
            {physicsResult.photon_energy_convention
              ? ` · 光子能量：${physicsResult.photon_energy_convention}`
              : ''}
          </span>
        )}
        {physicsIsCurrent && (
          <>
            <button type="button" onClick={openInstrument} className="workbench-secondary">
              配置虚拟仪器
            </button>
            <button type="button" onClick={openResults} className="workbench-secondary">
              查看运行结果
            </button>
          </>
        )}
        {physicsResult?.artifacts && Object.keys(physicsResult.artifacts).length > 0 && (
          <span className="flex flex-wrap gap-2 text-xs">
            {Object.entries(physicsResult.artifacts).map(([name, uri]) => (
              <a
                key={name}
                href={uri}
                download={name}
                className="text-blue-700 underline hover:text-blue-900"
              >
                下载 {name}
              </a>
            ))}
          </span>
        )}
        {physicsResult && !physicsIsCurrent && (
          <span className="self-center text-xs text-amber-800">
            物理参数已修改，旧结果对应上次输入。请重新合成源谱。
          </span>
        )}
      </div>
    </section>
  )
}
