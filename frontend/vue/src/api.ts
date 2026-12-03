export type Permission = { id: string; code: string; resource_type: string; resource_id: string; version: number; active: boolean }
export type Staff = { id: string; permissions: Permission[] }
export type Audit = { id: string; actor_type: string; actor_id: string; action: string; decision: string; created_at: string }
type Envelope<T> = { data: T; request_id: string }
type ApiError = { code?: string; message?: string; request_id?: string }
export class RequestError extends Error {
  constructor(public status: number, public code: string, message: string) { super(message) }
}
const base = import.meta.env.VITE_API_BASE_URL || ''
export async function request<T>(path: string, options: RequestInit = {}, token = ''): Promise<T> {
  let response: Response
  const controller = new AbortController()
  const timer = setTimeout(() => controller.abort(), 12000)
  try {
    response = await fetch(`${base}/api/v1${path}`, {
      ...options,
      signal: controller.signal,
      headers: { 'Content-Type': 'application/json', ...(token ? { Authorization: `Bearer ${token}` } : {}), ...options.headers },
    })
  } catch { throw new RequestError(0, 'NETWORK_ERROR', '网络连接中断或请求超时，请检查后重试') }
  finally { clearTimeout(timer) }
  const body = await response.json().catch(() => ({})) as Partial<Envelope<T>> & ApiError
  if (!response.ok) throw new RequestError(response.status, body.code || 'UNKNOWN', body.message || '请求失败')
  if (response.status === 204) return undefined as T
  if (!('data' in body)) throw new RequestError(response.status, 'INVALID_RESPONSE', '服务端响应格式异常')
  return body.data as T
}
export const newKey = () => crypto.randomUUID()
