// @vitest-environment jsdom
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import App from './App.vue'
import { request, RequestError } from './api'

vi.mock('./api', async importOriginal => {
  const actual = await importOriginal<typeof import('./api')>()
  return { ...actual, request: vi.fn(), newKey: vi.fn(() => 'test-key') }
})
const mockedRequest = vi.mocked(request)
const permissions = [{ id: '1', code: 'staff.grant.manage', resource_type: 'employee_grant', resource_id: '*', version: 1, active: true }]

beforeEach(() => { sessionStorage.clear(); mockedRequest.mockReset() })

describe('员工权限页', () => {
  it('登录后加载服务端当前权限，空审计仍有可见状态', async () => {
    mockedRequest.mockResolvedValueOnce({ access_token: 'token' }).mockResolvedValueOnce({ id: '9', permissions }).mockResolvedValueOnce({ items: [], has_next: false })
    const page = mount(App)
    await page.get('input[autocomplete="username"]').setValue('manager')
    await page.get('input[autocomplete="current-password"]').setValue('password')
    await page.get('form').trigger('submit')
    await flushPromises()
    expect(page.text()).toContain('staff.grant.manage')
    expect(sessionStorage.getItem('staff_token')).toBe('token')
    expect(mockedRequest).toHaveBeenCalledWith('/staff/me', {}, 'token')
  })

  it('旧会话返回 401 后退出并提示重新登录', async () => {
    sessionStorage.setItem('staff_token', 'expired')
    mockedRequest.mockRejectedValueOnce(new RequestError(401, 'SESSION_EXPIRED', 'expired'))
    const page = mount(App)
    await flushPromises()
    expect(page.text()).toContain('登录已失效')
    expect(sessionStorage.getItem('staff_token')).toBeNull()
    expect(page.find('input[autocomplete="username"]').exists()).toBe(true)
  })

  it('授权响应丢失后重试复用幂等键与版本', async () => {
    sessionStorage.setItem('staff_token', 'token')
    mockedRequest.mockResolvedValueOnce({ id: '9', permissions })
      .mockRejectedValueOnce(new RequestError(0, 'NETWORK_ERROR', '网络中断'))
      .mockResolvedValueOnce({ version: 2, active: false })
      .mockResolvedValueOnce({ id: '9', permissions })
    const page = mount(App)
    await flushPromises()
    const form = page.findAll('form')[0]
    await form.get('input:not([type="number"]):not([type="checkbox"])').setValue('42')
    await form.get('input[type="number"]').setValue('1')
    await form.trigger('submit'); await flushPromises()
    expect(page.text()).toContain('结果尚未确认')
    await form.trigger('submit'); await flushPromises()
    const calls = mockedRequest.mock.calls.filter(([path]) => path === '/staff/grants/42')
    expect(calls).toHaveLength(2)
    expect(calls[0]?.[1]).toEqual(calls[1]?.[1])
    expect(page.text()).toContain('当前版本 2')
  })

  it('无审计授权时不展示审计入口', async () => {
    sessionStorage.setItem('staff_token', 'token')
    mockedRequest.mockResolvedValueOnce({ id: '9', permissions: [] })
    const page = mount(App)
    await flushPromises()
    expect(page.text()).toContain('当前没有已启用的授权')
    expect(page.text()).not.toContain('授权审计')
  })

  it('授权被拒绝时提示并重新读取现行权限', async () => {
    sessionStorage.setItem('staff_token', 'token')
    mockedRequest.mockResolvedValueOnce({ id: '9', permissions })
      .mockRejectedValueOnce(new RequestError(403, 'PERMISSION_DENIED', 'denied'))
      .mockResolvedValueOnce({ id: '9', permissions: [] })
    const page = mount(App)
    await flushPromises()
    const form = page.find('form')
    await form.get('input:not([type="number"]):not([type="checkbox"])').setValue('42')
    await form.get('input[type="number"]').setValue('1')
    await form.trigger('submit'); await flushPromises()
    expect(page.text()).toContain('无权执行')
    expect(page.text()).not.toContain('变更授权')
    expect(mockedRequest).toHaveBeenCalledWith('/staff/me', {}, 'token')
  })

  it('版本冲突时保留输入并显示重新核对提示', async () => {
    sessionStorage.setItem('staff_token', 'token')
    mockedRequest.mockResolvedValueOnce({ id: '9', permissions })
      .mockRejectedValueOnce(new RequestError(409, 'VERSION_CONFLICT', 'conflict'))
    const page = mount(App)
    await flushPromises()
    const form = page.find('form')
    await form.get('input:not([type="number"]):not([type="checkbox"])').setValue('42')
    await form.get('input[type="number"]').setValue('1')
    await form.trigger('submit'); await flushPromises()
    expect(page.text()).toContain('数据版本已变化')
    expect((form.get('input[type="number"]').element as HTMLInputElement).value).toBe('1')
  })
})
