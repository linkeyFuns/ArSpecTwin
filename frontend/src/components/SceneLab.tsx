import { SceneLabResults } from '../legacy/scene/SceneLabResults'
import { SceneReferenceForm } from '../legacy/scene/SceneReferenceForm'
import { useSceneReference } from '../legacy/scene/useSceneReference'

export function SceneLab() {
  const { status, error, result, form } = useSceneReference()

  return (
    <section className="space-y-5">
      <header>
        <h2 className="text-xl font-semibold">场景参考与旧版导出</h2>
        <p className="mt-2 text-sm text-slate-600">
          配置真空氩等离子体（190–1150 nm · 截断 Boltzmann），计算本征谱与出射谱，并选择多样化的阵列像素或 SR430 扫描仪器条件。
          可切换典型仪器预设或展开调整合成响应和采集参数。全部结果标注为合成假设。
        </p>
      </header>
      {status && !status.available && <p role="status" className="text-amber-800">{status.reason}</p>}
      <SceneReferenceForm {...form} />
      {error && <p role="alert" className="rounded border border-red-200 bg-red-50 p-3 text-sm text-red-800">{error}</p>}
      {result && <SceneLabResults result={result} />}
    </section>
  )
}
