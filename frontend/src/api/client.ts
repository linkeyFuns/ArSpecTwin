import type { ApiOperation, ApiRequest, ApiResponse } from './generated/api.generated.ts'

export interface RequestOptions {
  params?: Record<string, string>
  signal?: AbortSignal
  fetchImpl?: typeof fetch
}

type OperationOptions<K extends ApiOperation> = RequestOptions & {
  body?: ApiRequest<K>
}

function describeError(payload: unknown, status: number): string {
  if (payload && typeof payload === 'object' && 'detail' in payload) {
    if (typeof payload.detail === 'string') return payload.detail
    if (Array.isArray(payload.detail)) {
      return payload.detail.map((item: unknown) => {
        if (!item || typeof item !== 'object') return '无效参数'
        const parts = 'loc' in item && Array.isArray(item.loc) ? item.loc.join('.') : ''
        const message = 'msg' in item && typeof item.msg === 'string' ? item.msg : '无效参数'
        return parts ? `${parts} · ${message}` : message
      }).join('；')
    }
  }
  return `请求失败（HTTP ${status}）`
}

export class ApiError extends Error {
  readonly status: number

  constructor(status: number, message: string) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}

export async function requestJson<K extends ApiOperation>(
  operation: K,
  options: OperationOptions<K> = {},
): Promise<ApiResponse<K>> {
  const separator = operation.indexOf(' ')
  const method = operation.slice(0, separator)
  const path = operation.slice(separator + 1).replace(/\{([^{}]+)\}/g, (_, key: string) => {
    const value = options.params?.[key]
    if (value === undefined) throw new Error(`缺少路径参数 ${key}`)
    return encodeURIComponent(value)
  })
  const fetcher = options.fetchImpl ?? fetch
  const response = await fetcher(path, {
    method,
    signal: options.signal,
    ...(options.body === undefined ? {} : {
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(options.body),
    }),
  })
  if (!response.ok) {
    const payload: unknown = await response.json().catch(() => undefined)
    throw new ApiError(response.status, describeError(payload, response.status))
  }
  return await response.json() as ApiResponse<K>
}
