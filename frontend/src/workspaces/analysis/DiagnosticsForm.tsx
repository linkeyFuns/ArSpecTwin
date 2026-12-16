import type { DiagnosticsFormState } from './useDiagnosticsStudy'

export function DiagnosticsForm({
  status, running, runError, result, identifying, identifyError, wlMin, setWlMin, wlMax,
  setWlMax, pixels, setPixels, ilsfFwhm, setIlsfFwhm, trueTexc, setTrueTexc, trueCol,
  setTrueCol, trueSigma, setTrueSigma, initTexc, setInitTexc, initCol, setInitCol, initSigma,
  setInitSigma, includeNoise, setIncludeNoise, seed, setSeed, includeDesign, setIncludeDesign,
  runStudy, runLineIdentification,
}: DiagnosticsFormState) {
  return (
    <section className="rounded-lg border border-slate-200 bg-white p-5">
      <h3 className="text-sm font-semibold text-slate-800">合成真空 Ar I 闭环参数</h3>
      <div className="mt-3 grid grid-cols-2 gap-3 text-xs sm:grid-cols-4">
        <label className="flex flex-col gap-1">
          <span>波段起点 (nm)</span>
          <input
            type="text"
            inputMode="decimal"
            className="rounded border border-slate-300 px-2 py-1 font-mono"
            value={wlMin}
            onChange={(e) => setWlMin(e.target.value)}
          />
        </label>
        <label className="flex flex-col gap-1">
          <span>波段终点 (nm)</span>
          <input
            type="text"
            inputMode="decimal"
            className="rounded border border-slate-300 px-2 py-1 font-mono"
            value={wlMax}
            onChange={(e) => setWlMax(e.target.value)}
          />
        </label>
        <label className="flex flex-col gap-1">
          <span>像素数</span>
          <input
            type="text"
            inputMode="numeric"
            className="rounded border border-slate-300 px-2 py-1 font-mono"
            value={pixels}
            onChange={(e) => setPixels(e.target.value)}
          />
        </label>
        <label className="flex flex-col gap-1">
          <span>ILSF FWHM (nm, ≥0.02)</span>
          <input
            type="text"
            inputMode="decimal"
            className="rounded border border-slate-300 px-2 py-1 font-mono"
            value={ilsfFwhm}
            onChange={(e) => setIlsfFwhm(e.target.value)}
          />
        </label>
        <label className="flex flex-col gap-1">
          <span>真值 T_exc (eV)</span>
          <input
            type="text"
            inputMode="decimal"
            className="rounded border border-slate-300 px-2 py-1 font-mono"
            value={trueTexc}
            onChange={(e) => setTrueTexc(e.target.value)}
          />
        </label>
        <label className="flex flex-col gap-1">
          <span>真值 N_upper (m⁻²)</span>
          <input
            type="text"
            className="rounded border border-slate-300 px-2 py-1 font-mono"
            value={trueCol}
            onChange={(e) => setTrueCol(e.target.value)}
          />
        </label>
        <label className="flex flex-col gap-1">
          <span>真值 σ_int (pm)</span>
          <input
            type="text"
            inputMode="decimal"
            className="rounded border border-slate-300 px-2 py-1 font-mono"
            value={trueSigma}
            onChange={(e) => setTrueSigma(e.target.value)}
          />
        </label>
        <label className="flex flex-col gap-1">
          <span>随机种子</span>
          <input
            type="text"
            inputMode="numeric"
            className="rounded border border-slate-300 px-2 py-1 font-mono"
            value={seed}
            onChange={(e) => setSeed(e.target.value)}
          />
        </label>
        <label className="flex flex-col gap-1">
          <span>初值 T_exc (eV)</span>
          <input
            type="text"
            inputMode="decimal"
            className="rounded border border-slate-300 px-2 py-1 font-mono"
            value={initTexc}
            onChange={(e) => setInitTexc(e.target.value)}
          />
        </label>
        <label className="flex flex-col gap-1">
          <span>初值 N_upper (m⁻²)</span>
          <input
            type="text"
            className="rounded border border-slate-300 px-2 py-1 font-mono"
            value={initCol}
            onChange={(e) => setInitCol(e.target.value)}
          />
        </label>
        <label className="flex flex-col gap-1">
          <span>初值 σ_int (pm)</span>
          <input
            type="text"
            inputMode="decimal"
            className="rounded border border-slate-300 px-2 py-1 font-mono"
            value={initSigma}
            onChange={(e) => setInitSigma(e.target.value)}
          />
        </label>
        <div className="flex flex-col justify-end gap-1.5">
          <label className="flex items-center gap-1.5">
            <input
              type="checkbox"
              checked={includeNoise}
              onChange={(e) => setIncludeNoise(e.target.checked)}
            />
            <span>加入观测噪声</span>
          </label>
          <label className="flex items-center gap-1.5">
            <input
              type="checkbox"
              checked={includeDesign}
              onChange={(e) => setIncludeDesign(e.target.checked)}
            />
            <span>运行虚拟实验设计对比</span>
          </label>
        </div>
      </div>
      <div className="mt-4 flex flex-wrap items-center gap-3">
        <button
          type="button"
          disabled={running || status === null || !status.available}
          onClick={() => void runStudy()}
          className="rounded bg-blue-600 px-4 py-1.5 text-xs font-medium text-white hover:bg-blue-700 disabled:bg-slate-400"
        >
          {running ? '计算中…' : '运行科学诊断闭环'}
        </button>
        {result && (
          <button
            type="button"
            disabled={identifying || status === null || !status.available}
            onClick={() => void runLineIdentification()}
            className="rounded border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
          >
            {identifying ? '识别中…' : '对当前观测谱执行谱线识别'}
          </button>
        )}
        {runError && <span className="text-xs text-red-600">{runError}</span>}
        {identifyError && <span className="text-xs text-red-600">{identifyError}</span>}
      </div>
    </section>
  )
}
