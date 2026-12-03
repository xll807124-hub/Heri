// @vitest-environment jsdom
import { beforeEach, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import CheckoutFlow from './CheckoutFlow.vue'
import { request, RequestError } from './api'

vi.mock('./api', async original => {
  const actual = await original<typeof import('./api')>()
  return { ...actual, request: vi.fn(), newKey: vi.fn(() => 'checkout-key') }
})
const mockedRequest = vi.mocked(request)
beforeEach(() => { sessionStorage.clear(); mockedRequest.mockReset() })

it('密码登录后读取本人地址，付款阶段不会创建订单', async () => {
  mockedRequest.mockResolvedValueOnce({ access_token: 'consumer-token' })
    .mockResolvedValueOnce({ id: '7', status: 'ACTIVE' })
    .mockResolvedValueOnce({ items: [{ id: '1', recipient: '测试用户', phone: '+8613800138000', region_code: '110000', detail: '演示地址', is_default: true, version: 1 }] })
  const page = mount(CheckoutFlow, { props: { lines: [{ skuId: '11', title: '测试商品', spec: '标准', quantity: 1, seenPriceFen: 1200, imageUrl: '' }] } })
  await page.get('input[autocomplete="tel"]').setValue('13800138000')
  await page.get('input[autocomplete="current-password"]').setValue('testpass123')
  await page.get('form').trigger('submit')
  await flushPromises()
  expect(mockedRequest).toHaveBeenCalledWith('/auth/phone/password-sessions', expect.anything())
  expect(mockedRequest).toHaveBeenCalledWith('/me/addresses?page=1&page_size=50', {}, 'consumer-token')
  await page.get('.shop-address-choice input').setValue()
  await page.findAll('.shop-flow-card .shop-primary')[0]!.trigger('click')
  expect(page.text()).toContain('提交订单并付款 · 即将开放')
  expect(mockedRequest).toHaveBeenCalledTimes(3)
})

it('地址创建在网络结果未知后复用幂等键，并允许刷新核对', async () => {
  sessionStorage.setItem('consumer_token', 'consumer-token')
  const address = { id: '1', recipient: '甲', phone: '+8613800138000', region_code: '110000', detail: '测试路 1 号', is_default: true, version: 1 }
  let creates = 0
  mockedRequest.mockImplementation(async path => {
    if (path === '/me') return { id: '7', status: 'ACTIVE' } as never
    if (path.startsWith('/me/addresses?')) return { items: creates > 1 ? [address] : [], page: 1, has_next: false } as never
    if (path === '/me/addresses') { creates++; if (creates === 1) throw new RequestError(0, 'NETWORK_ERROR', '断网'); return address as never }
    throw new Error(`unexpected ${path}`)
  })
  const page = mount(CheckoutFlow, { props: { lines: [], initialTab: 'account' } })
  await flushPromises()
  const inputs = page.findAll('.shop-address-form input')
  await inputs[0]!.setValue('甲'); await inputs[1]!.setValue('13800138000'); await inputs[2]!.setValue('110000'); await inputs[3]!.setValue('测试路 1 号')
  await page.get('.shop-address-form').trigger('submit'); await flushPromises()
  expect(page.text()).toContain('操作结果可能未知')
  await page.get('.shop-address-form').trigger('submit'); await flushPromises()
  const calls = mockedRequest.mock.calls.filter(([path]) => path === '/me/addresses')
  expect(calls).toHaveLength(2)
  expect((calls[0]![1]!.headers as Record<string, string>)['Idempotency-Key']).toBe((calls[1]![1]!.headers as Record<string, string>)['Idempotency-Key'])
  expect(page.text()).toContain('甲')
})

it('失效会话清除本地令牌，订单页不声称没有历史订单', async () => {
  sessionStorage.setItem('consumer_token', 'expired')
  mockedRequest.mockRejectedValue(new RequestError(401, 'SESSION_EXPIRED', '已失效'))
  const page = mount(CheckoutFlow, { props: { lines: [], initialTab: 'orders' } })
  await flushPromises()
  expect(sessionStorage.getItem('consumer_token')).toBeNull()
  expect(page.text()).toContain('订单列表接口尚未交付')
  expect(page.text()).not.toContain('暂无订单')
})
