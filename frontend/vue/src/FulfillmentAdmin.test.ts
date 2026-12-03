// @vitest-environment jsdom
import { expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import FulfillmentAdmin from './FulfillmentAdmin.vue'
import { request, RequestError, type Staff } from './api'

vi.mock('./api', async importOriginal => {
  const actual = await importOriginal<typeof import('./api')>()
  return { ...actual, request: vi.fn(), newKey: () => 'stable-c-key' }
})
const mocked = vi.mocked(request)
const staff = (codes: string[]): Staff => ({ id: '1', permissions: codes.map((code, index) => ({ id: String(index), code, resource_type: '*', resource_id: '*', version: 1, active: true })) })

it('无 C 权限时不显示配置入口', () => {
  expect(mount(FulfillmentAdmin, { props: { token: 'test', staff: staff([]) } }).find('section').exists()).toBe(false)
})

it('库存与配送操作分开展示', async () => {
  const page = mount(FulfillmentAdmin, { props: { token: 'test', staff: staff(['inventory.read', 'shipping.config.write']) } })
  expect(page.text()).toContain('查询库存')
  expect(page.text()).not.toContain('建立配送规则')
  await page.findAll('button').find(button => button.text() === '配送模板')!.trigger('click')
  expect(page.text()).toContain('建立配送规则')
})

it('库存查询取服务端版本，入库断网后使用原键重试', async () => {
  mocked.mockReset()
  mocked.mockResolvedValueOnce({ sku_id: '42', available: 2, reserved: 1, stock_status: 'IN_STOCK', version: 3, recent_ledger: [] })
    .mockRejectedValueOnce(new RequestError(0, 'NETWORK_ERROR', '断网'))
    .mockResolvedValueOnce({ ledger_id: '9', balance: 4, reserved: 1, version: 4 })
    .mockResolvedValueOnce({ sku_id: '42', available: 3, reserved: 1, stock_status: 'IN_STOCK', version: 4, recent_ledger: [] })
  const page = mount(FulfillmentAdmin, { props: { token: 'test', staff: staff(['inventory.read', 'inventory.write']) } })
  await page.get('input').setValue('42')
  await page.get('form').trigger('submit')
  await flushPromises()
  expect(page.text()).toMatch(/版本\s*3/)
  await page.findAll('input')[1]!.setValue('2')
  await page.findAll('input')[2]!.setValue('warehouse-9')
  await page.findAll('form')[1]!.trigger('submit')
  await flushPromises()
  expect(page.text()).toContain('结果未知')
  await page.findAll('form')[1]!.trigger('submit')
  await flushPromises()
  expect(page.text()).toContain('版本 4')
  expect(mocked.mock.calls[1]?.[1]).toMatchObject({ headers: { 'Idempotency-Key': 'stable-c-key' }, body: JSON.stringify({ sku_id: '42', quantity: 2, source_ref: 'warehouse-9', version: 3 }) })
  expect(mocked.mock.calls[2]?.[1]).toMatchObject({ headers: { 'Idempotency-Key': 'stable-c-key' } })
})

it('管理列表包含停用点位并从详情读取当前版本', async () => {
  mocked.mockReset()
  const point = { id: '5', version: 3, address: '测试点位', hours: { '0': [['09:00', '18:00']] }, contact: '测试联系', eligible_sku_ids: ['1'], active: false }
  mocked.mockResolvedValueOnce({ items: [point], has_next: false }).mockResolvedValueOnce(point)
  const page = mount(FulfillmentAdmin, { props: { token: 'test', staff: staff(['pickup.config.read', 'pickup.config.write']) } })
  await page.findAll('button').find(button => button.text() === '刷新点位')!.trigger('click')
  await flushPromises()
  expect(page.text()).toContain('停用')
  await page.findAll('.admin-record').find(button => button.text().includes('测试点位'))!.trigger('click')
  await flushPromises()
  expect(page.text()).toContain('当前点位 ID 5，版本 3')
  expect(mocked.mock.calls[0]?.[0]).toContain('/staff/pickup-points?page=1')
  expect(mocked.mock.calls[1]?.[0]).toBe('/staff/pickup-points/5')
})

it('配置读取遇到撤权与旧版本时显示可操作的错误提示', async () => {
  mocked.mockReset()
  mocked.mockRejectedValueOnce(new RequestError(403, 'PERMISSION_DENIED', '已撤权'))
    .mockResolvedValueOnce({ items: [{ id: '7', version: 3, regions: ['110000'], base_fen: 500, free_threshold_fen: 5000, eligible_sku_ids: ['1'] }], has_next: false })
    .mockResolvedValueOnce({ id: '7', version: 3, regions: ['110000'], base_fen: 500, free_threshold_fen: 5000, eligible_sku_ids: ['1'] })
    .mockRejectedValueOnce(new RequestError(409, 'VERSION_OR_REGION_CONFLICT', '旧版本'))
  const page = mount(FulfillmentAdmin, { props: { token: 'test', staff: staff(['shipping.config.read', 'shipping.config.write']) } })
  await page.findAll('button').find(button => button.text() === '刷新')!.trigger('click')
  await flushPromises()
  expect(page.text()).toContain('当前授权不足或已撤销')
  await page.findAll('button').find(button => button.text() === '刷新')!.trigger('click')
  await flushPromises()
  await page.find('.admin-record').trigger('click')
  await flushPromises()
  await page.get('.admin-config-editor form').trigger('submit')
  await flushPromises()
  expect(page.text()).toContain('版本或配置冲突，请重新查询')
  expect(mocked.mock.calls[3]?.[1]).toMatchObject({ method: 'PUT' })
})
