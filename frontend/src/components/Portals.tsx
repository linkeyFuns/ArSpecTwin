import { useCallback, useEffect, useState } from 'react'
import { requestJson } from '../api/client'
import type { ApiSchemas } from '../types/api.generated'

type PortalInfo = ApiSchemas['PortalInfo']
type PortalListResponse = ApiSchemas['PortalListResponse']

const labels: Record<string, string> = {
  M1: 'M1 · 曝光 / 恢复 / 分析门户',
  M2: 'M2 · CR 光谱 / 检索 / 机制门户',
}

function ArgumentField({
  argument,
  value,
  onChange,
}: {
  argument: PortalInfo['arguments'][number]
  value: string
  onChange: (value: string) => void
}) {
  if (argument.kind === 'bool') {
    return (
      <label className="flex items-center gap-2 text-sm text-slate-700">
        <input type="checkbox" checked={value === 'true'} onChange={(e) => onChange(String(e.target.checked))} />
        <span>{argument.name}</span>
      </label>
    )
  }
  return (
    <label className="flex flex-col gap-1 text-sm text-slate-700">
      <span>
        {argument.name}
        {argument.required && <span className="ml-1 text-red-500">*</span>}
        {argument.help && <span className="ml-2 text-xs text-slate-400">{argument.help}</span>}
      </span>
      {argument.kind === 'choice' ? (
        <select
          value={value}
          onChange={(e) => onChange(e.target.value)}
          className="rounded border border-slate-300 px-2 py-1 font-mono text-sm"
        >
          <option value="">请选择</option>
          {argument.choices?.map((choice) => (
            <option key={choice} value={choice}>
              {choice}
            </option>
          ))}
        </select>
      ) : argument.kind === 'json' ? (
        <textarea
          value={value}
          onChange={(e) => onChange(e.target.value)}
          placeholder='["path1", "path2"]'
          className="rounded border border-slate-300 px-2 py-1 font-mono text-sm"
        />
      ) : (
        <input
          type={argument.kind === 'int' ? 'number' : 'text'}
          value={value}
          onChange={(e) => onChange(e.target.value)}
          className="rounded border border-slate-300 px-2 py-1 font-mono text-sm"
        />
      )}
    </label>
  )
}

export function Portals() {
  const [data, setData] = useState<PortalListResponse | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [selected, setSelected] = useState<PortalInfo | null>(null)
  const [formFor, setFormFor] = useState<string | null>(null)
  const [values, setValues] = useState<Record<string, string>>({})
  const [busy, setBusy] = useState(false)

  const updatePortals = useCallback((portals: PortalListResponse) => {
    setData(portals)
    setError(null)
  }, [])
  const showError = useCallback((err: unknown) => {
    setError(err instanceof Error ? err.message : String(err))
  }, [])
  const refresh = () => requestJson('GET /api/portals').then(updatePortals, showError)

  useEffect(() => {
    const controller = new AbortController()
    void requestJson('GET /api/portals', { signal: controller.signal }).then(
      (portals) => {
        if (!controller.signal.aborted) updatePortals(portals)
      },
      (err) => {
        if (!controller.signal.aborted) showError(err)
      },
    )
    return () => controller.abort()
  }, [showError, updatePortals])

  const openForm = (portal: PortalInfo) => {
    setFormFor(formFor === portal.name ? null : portal.name)
    const initial: Record<string, string> = {}
    for (const argument of portal.arguments) {
      initial[argument.name] =
        argument.default === null || argument.default === undefined
          ? argument.kind === 'bool'
            ? 'false'
            : argument.kind === 'choice'
              ? (argument.choices?.includes('serve')
                  ? 'serve'
                  : (argument.choices?.[0] ?? ''))
              : ''
          : String(argument.default)
    }
    setValues(initial)
  }

  const launch = async (portal: PortalInfo) => {
    setBusy(true)
    setError(null)
    try {
      const payload: Record<string, unknown> = {}
      for (const argument of portal.arguments) {
        const raw = values[argument.name]
        if (raw === undefined || raw === '') continue
        if (argument.kind === 'bool') payload[argument.name] = raw === 'true'
        else if (argument.kind === 'int') payload[argument.name] = Number(raw)
        else if (argument.kind === 'json') payload[argument.name] = JSON.parse(raw)
        else payload[argument.name] = raw
      }
      const body = await requestJson('POST /api/portals/{name}/launch', {
        params: { name: portal.name }, body: { values: payload },
      })
      await refresh()
      setFormFor(null)
      if (body.url) setSelected({ ...portal, running: true, url: body.url })
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setBusy(false)
    }
  }

  const stop = async (portal: PortalInfo) => {
    setBusy(true)
    setError(null)
    try {
      await requestJson('POST /api/portals/{name}/stop', { params: { name: portal.name } })
      if (selected?.name === portal.name) setSelected(null)
      await refresh()
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setBusy(false)
    }
  }

  const groups = (data?.portals ?? []).reduce<Record<string, PortalInfo[]>>((acc, portal) => {
    ;(acc[portal.category] ??= []).push(portal)
    return acc
  }, {})

  return (
    <div className="space-y-6">
      <section className="rounded border border-slate-200 bg-white p-5">
        <div className="mb-1 flex items-center justify-between">
          <h2 className="text-base font-medium">兼容门户</h2>
          <button type="button" onClick={() => void refresh()} className="rounded border border-slate-300 px-3 py-1 text-xs hover:bg-slate-50">
            刷新状态
          </button>
        </div>
        {error && <p className="mt-3 text-sm text-red-600">错误：{error}</p>}
      </section>

      {selected?.url && (
        <section className="rounded border border-slate-200 bg-white p-3">
          <div className="mb-2 flex items-center justify-between">
            <div>
              <h3 className="text-sm font-medium">{selected.name}</h3>
              <p className="font-mono text-[11px] text-slate-400">{selected.url}</p>
            </div>
            <div className="flex gap-2">
              <a href={selected.url} target="_blank" rel="noreferrer" className="rounded border border-slate-300 px-3 py-1 text-xs hover:bg-slate-50">
                新标签打开
              </a>
              <button type="button" onClick={() => setSelected(null)} className="rounded border border-slate-300 px-3 py-1 text-xs hover:bg-slate-50">
                关闭
              </button>
            </div>
          </div>
          <iframe src={selected.url} title={selected.name} className="h-[720px] w-full rounded border border-slate-200 bg-white" />
        </section>
      )}

      {Object.entries(groups).map(([category, portals]) => (
        <section key={category} className="rounded border border-slate-200 bg-white p-5">
          <h3 className="mb-3 text-sm font-medium text-slate-700">
            {labels[category] ?? category}
            <span className="ml-2 text-xs font-normal text-slate-400">（{portals.length} 个）</span>
          </h3>
          <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
            {portals.map((portal) => (
              <div key={portal.name} className="rounded border border-slate-100 bg-slate-50 p-3">
                <div className="mb-1 flex items-center justify-between">
                  <div className="font-mono text-sm text-slate-800">{portal.name}</div>
                  <span className={`text-xs ${portal.running ? 'text-emerald-600' : 'text-slate-400'}`}>
                    {portal.running ? `运行中 · ${portal.pid}` : '未启动'}
                  </span>
                </div>
                <div className="mb-1 text-xs text-slate-500">{portal.description}</div>
                <div className="mb-2 font-mono text-[11px] text-slate-400">{portal.script}</div>
                <div className="flex flex-wrap gap-2">
                  {portal.running ? (
                    <>
                      {portal.url && (
                        <button type="button" onClick={() => setSelected(portal)} className="rounded bg-blue-600 px-3 py-1 text-xs text-white hover:bg-blue-700">
                          在工作台打开
                        </button>
                      )}
                      <button type="button" onClick={() => void stop(portal)} disabled={busy} className="rounded border border-slate-300 px-3 py-1 text-xs hover:bg-slate-50">
                        停止
                      </button>
                    </>
                  ) : (
                    <button type="button" onClick={() => openForm(portal)} className="rounded border border-slate-300 px-3 py-1 text-xs hover:bg-slate-50">
                      配置并启动
                    </button>
                  )}
                </div>
                {formFor === portal.name && (
                  <div className="mt-3 space-y-2 border-t border-slate-200 pt-3">
                    {portal.arguments.map((argument) => (
                      <ArgumentField
                        key={argument.name}
                        argument={argument}
                        value={values[argument.name] ?? ''}
                        onChange={(value) => setValues({ ...values, [argument.name]: value })}
                      />
                    ))}
                    <button type="button" onClick={() => void launch(portal)} disabled={busy} className="rounded bg-blue-600 px-3 py-1.5 text-xs text-white hover:bg-blue-700 disabled:opacity-50">
                      {busy ? '启动中…' : '启动门户'}
                    </button>
                  </div>
                )}
              </div>
            ))}
          </div>
        </section>
      ))}
    </div>
  )
}
