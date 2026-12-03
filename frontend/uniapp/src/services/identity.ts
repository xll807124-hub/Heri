export interface Address {
  id: string
  recipient: string
  phone: string
  region_code: string
  detail: string
  is_default: boolean
  version: number
}

export interface AddressPage { items: Address[]; page: number; has_next: boolean }
export type AddressInput = Pick<Address, 'recipient' | 'phone' | 'region_code' | 'detail' | 'is_default'>
export interface DeletionRequest { id: string; status: 'RECEIVED' | 'PENDING_OBLIGATIONS' | 'COMPLETED' | 'REJECTED'; blocking_reasons: string[]; next_action: string; updated_at: string }

interface Envelope<T> { data: T; request_id: string }
let devBase = 'http://127.0.0.1:8080'
let sameOriginH5 = false
// #ifdef H5
devBase = ''
sameOriginH5 = true
// #endif
const apiBase = import.meta.env.VITE_API_BASE_URL || (import.meta.env.DEV ? devBase : '')

let accessToken = ''
export function setConsumerToken(token: string) { accessToken = token }
export function hasConsumerSession() { return !!accessToken }
export function clearConsumerSession() { accessToken = '' }
export function newRequestKey() { return `phone-${Date.now().toString(36)}-${Math.random().toString(36).slice(2)}` }

interface SessionData { access_token: string; expires_at: string; user: { id: string; status: string } }
interface PhoneCodeData { retry_after_seconds: number; expires_in_seconds: number }
const phoneErrorMessages: Record<string, string> = {
  INVALID_INPUT: '输入内容不符合要求，请检查后重试', INVALID_CODE: '验证码错误或已失效，请重新获取',
  INVALID_CREDENTIALS: '手机号或密码不正确', RATE_LIMITED: '操作过于频繁，请稍后重试',
  SMS_UNAVAILABLE: '当前环境未开通短信服务', AUTH_REQUIRED: '登录已失效，请重新登录',
  IDEMPOTENCY_CONFLICT: '请求内容已变化，请重新提交',
}

async function phoneRequest<T>(path: string, method: 'POST' | 'PUT', data?: object, key?: string, authenticated = false, expected = 201): Promise<T> {
  if (authenticated && !accessToken) throw new IdentityError('AUTH_REQUIRED', '请先登录')
  if (!apiBase && !sameOriginH5) throw new IdentityError('API_NOT_CONFIGURED', '账号服务尚未配置')
  let response: UniApp.RequestSuccessCallbackResult
  try {
    response = await uni.request({ url: `${apiBase}/api/v1${path}`, method, data, timeout: 10000,
      header: { 'Content-Type': 'application/json', ...(key ? { 'Idempotency-Key': key } : {}), ...(authenticated ? { Authorization: `Bearer ${accessToken}` } : {}) } })
  } catch { throw new IdentityError('NETWORK_ERROR', '网络中断，操作结果未知，请保持原内容重试或刷新确认') }
  if (response.statusCode === 401 && authenticated) accessToken = ''
  if (response.statusCode !== expected) {
    const code = (response.data as { code?: string })?.code || 'REQUEST_FAILED'
    throw new IdentityError(code, phoneErrorMessages[code] || '请求失败，请稍后重试')
  }
  if (expected === 204) return undefined as T
  const result = (response.data as Envelope<T>)?.data
  if (!result) throw new IdentityError('INVALID_RESPONSE', '服务端响应异常，请刷新确认')
  return result
}

export async function requestPhoneCode(phone: string, purpose: 'LOGIN' | 'SET_PASSWORD', key: string): Promise<PhoneCodeData> {
  const data = await phoneRequest<PhoneCodeData>('/auth/phone/codes', 'POST', { phone, purpose }, key, purpose === 'SET_PASSWORD', 202)
  if (!Number.isFinite(data.retry_after_seconds) || !Number.isFinite(data.expires_in_seconds)) throw new IdentityError('INVALID_RESPONSE', '验证码请求结果异常')
  return data
}
export async function loginPhone(phone: string, credential: string, method: 'code' | 'password', key: string): Promise<void> {
  const path = method === 'code' ? '/auth/phone/sessions' : '/auth/phone/password-sessions'
  const data = await phoneRequest<SessionData>(path, 'POST', method === 'code' ? { phone, code: credential } : { phone, password: credential }, key)
  if (!data.access_token || !data.user?.id || !data.expires_at) throw new IdentityError('INVALID_RESPONSE', '登录结果异常，请重试')
  accessToken = data.access_token
}
export async function getMe(): Promise<{ id: string; status: string }> {
  const data = await requestIdentity<{ id: string; status: string }>('/me', 'GET')
  if (!data || typeof data.id !== 'string' || typeof data.status !== 'string') throw new IdentityError('INVALID_RESPONSE', '账号信息暂不可用')
  return data
}
export async function setPhonePassword(code: string, password: string, key: string): Promise<void> {
  await phoneRequest<void>('/me/password', 'PUT', { code, password }, key, true, 204)
}
export async function revokePhoneSession(): Promise<void> {
  try { await phoneRequest<void>('/auth/phone/sessions/revoke', 'POST', undefined, undefined, true, 204) }
  finally { accessToken = '' }
}

export async function loginLocalDemo(): Promise<void> {
  if (!import.meta.env.DEV) throw new IdentityError('DEMO_UNAVAILABLE', '演示登录仅限本地开发环境')
  const key = `demo-${Date.now().toString(36)}-${Math.random().toString(36).slice(2)}`
  let response: UniApp.RequestSuccessCallbackResult
  try {
    response = await uni.request({
      url: `${apiBase}/api/v1/auth/wechat/sessions`, method: 'POST',
      data: { code: 'local:demo-consumer' }, timeout: 10000,
      header: { 'Idempotency-Key': key },
    })
  } catch {
    throw new IdentityError('NETWORK_ERROR', '本地后端不可用，请检查服务后重试')
  }
  const body = response.data as Partial<Envelope<{ access_token: string }>>
  if (response.statusCode !== 201 || !body?.data || typeof body.data.access_token !== 'string') {
    throw new IdentityError('DEMO_LOGIN_FAILED', '本地演示登录失败，请检查后端配置')
  }
  setConsumerToken(body.data.access_token)
}

export class IdentityError extends Error {
  constructor(public readonly code: string, message: string) { super(message) }
}

async function requestIdentity<T>(path: string, method: 'GET' | 'POST' | 'PATCH' | 'PUT' | 'DELETE', data?: object, requestKey?: string): Promise<T> {
  if (!accessToken) throw new IdentityError('AUTH_REQUIRED', '请先登录')
  if (!apiBase && !sameOriginH5) throw new IdentityError('API_NOT_CONFIGURED', '地址服务尚未配置')
  try {
    const response = await uni.request({ url: `${apiBase}/api/v1${path}`, method: method as 'GET', data, timeout: 10000,
      header: { Authorization: `Bearer ${accessToken}`, ...(requestKey ? { 'Idempotency-Key': requestKey } : {}) } })
    if (response.statusCode === 401) {
      accessToken = ''
      throw new IdentityError('AUTH_REQUIRED', '登录已失效，请重新登录')
    }
    if (response.statusCode === 403) throw new IdentityError('FORBIDDEN', '无权操作地址')
    if (response.statusCode === 404) throw new IdentityError('NOT_FOUND', '地址不存在或已失效')
    if (response.statusCode === 409) {
      const code = (response.data as { code?: string })?.code || 'CONFLICT'
      throw new IdentityError(code, code === 'OPEN_REQUEST_EXISTS' ? '已有待处理的注销申请，请勿重复提交' : code === 'IDEMPOTENCY_CONFLICT' ? '请求内容已变化，请刷新后重试' : '数据已变更，请刷新后重试')
    }
    if (response.statusCode < 200 || response.statusCode >= 300) throw new IdentityError('REQUEST_FAILED', '地址操作失败，请重试')
    return (response.data as Envelope<T>)?.data
  } catch (error) {
    if (error instanceof IdentityError) throw error
    throw new IdentityError('NETWORK_ERROR', method === 'GET' ? '网络连接失败，请重试' : '网络中断，操作结果未知，请保留原内容重试或刷新确认')
  }
}

function validAddress(value: unknown): value is Address {
  const a = value as Address
  return !!a && typeof a.id === 'string' && typeof a.recipient === 'string' && typeof a.phone === 'string' && typeof a.region_code === 'string' && typeof a.detail === 'string' && typeof a.is_default === 'boolean' && typeof a.version === 'number'
}

export async function getAddresses(page = 1): Promise<AddressPage> {
  const data = await requestIdentity<AddressPage>(`/me/addresses?page=${Math.max(1, page)}&page_size=20`, 'GET')
  if (!data || !Array.isArray(data.items) || !data.items.every(validAddress) || typeof data.has_next !== 'boolean' || typeof data.page !== 'number') throw new IdentityError('INVALID_RESPONSE', '地址数据暂不可用')
  return data
}

export async function saveAddress(input: AddressInput, id?: string, version?: number, key?: string): Promise<Address> {
  const data = id
    ? await requestIdentity<Address>(`/me/addresses/${encodeURIComponent(id)}`, 'PATCH', { ...input, version }, key)
    : await requestIdentity<Address>('/me/addresses', 'POST', input, key)
  if (!validAddress(data)) throw new IdentityError('INVALID_RESPONSE', '地址保存结果暂不可用，请刷新确认')
  return data
}

export async function setDefaultAddress(id: string, version: number, key: string): Promise<Address> {
  const data = await requestIdentity<Address>(`/me/addresses/${encodeURIComponent(id)}/default`, 'PUT', { version }, key)
  if (!validAddress(data)) throw new IdentityError('INVALID_RESPONSE', '设置结果暂不可用，请刷新确认')
  return data
}

export async function deleteAddress(id: string, version: number, key: string): Promise<void> {
  await requestIdentity<void>(`/me/addresses/${encodeURIComponent(id)}?version=${version}`, 'DELETE', undefined, key)
}

function validDeletionRequest(value: unknown): value is DeletionRequest {
  const item = value as DeletionRequest
  return !!item && typeof item.id === 'string' && typeof item.status === 'string' && Array.isArray(item.blocking_reasons) && item.blocking_reasons.every(reason => typeof reason === 'string') && typeof item.next_action === 'string' && typeof item.updated_at === 'string'
}
export async function requestAccountDeletion(reason: string, key: string): Promise<DeletionRequest> {
  const data = await requestIdentity<DeletionRequest>('/me/deletion-requests', 'POST', { reason }, key)
  if (!validDeletionRequest(data)) throw new IdentityError('INVALID_RESPONSE', '申请结果暂不可确认，请勿重复提交')
  return data
}
export async function getAccountDeletion(id: string): Promise<DeletionRequest> {
  const data = await requestIdentity<DeletionRequest>(`/me/deletion-requests/${encodeURIComponent(id)}`, 'GET')
  if (!validDeletionRequest(data)) throw new IdentityError('INVALID_RESPONSE', '申请状态暂不可用')
  return data
}
