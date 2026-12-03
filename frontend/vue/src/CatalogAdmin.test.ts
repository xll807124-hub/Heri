// @vitest-environment jsdom
import { expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import CatalogAdmin from './CatalogAdmin.vue'
import { request, RequestError, type Staff } from './api'

vi.mock('./api', async importOriginal => {
  const actual = await importOriginal<typeof import('./api')>()
  return { ...actual, request: vi.fn(), newKey: () => 'stable-key' }
})
const mocked = vi.mocked(request)
const staff = (codes: string[]): Staff => ({ id: '1', permissions: codes.map((code, index) => ({ id: String(index), code, resource_type: '*', resource_id: '*', version: 1, active: true })) })

it('未授权员工看不到商品写入口', () => {
  const page = mount(CatalogAdmin, { props: { token: 'test', staff: staff([]) } })
  expect(page.findAll('form')).toHaveLength(0)
})

it('商品编辑按任务视图展开，目录默认不铺开创建表单', async () => {
  const page = mount(CatalogAdmin, { props: { token: 'test', staff: staff(['catalog.read', 'catalog.write', 'catalog.cost.write']) } })
  expect(page.findAll('form')).toHaveLength(0)
  await page.findAll('button').find(button => button.text() === '新建商品')!.trigger('click')
  expect(page.text()).toContain('建立分类')
  expect(page.text()).toContain('新建商品草稿')
})

it('分类创建断网后沿用原幂等键重试', async () => {
  mocked.mockReset()
  mocked.mockRejectedValueOnce(new RequestError(0, 'NETWORK_ERROR', '断网')).mockResolvedValueOnce({ id: '5', version: 1 })
  const page = mount(CatalogAdmin, { props: { token: 'test', staff: staff(['catalog.write']) } })
  await page.get('input').setValue('茶具')
  await page.get('form').trigger('submit')
  await flushPromises()
  expect(page.text()).toContain('结果未知')
  await page.get('form').trigger('submit')
  await flushPromises()
  expect(page.text()).toContain('分类已创建')
  expect(mocked).toHaveBeenCalledTimes(2)
  expect(mocked.mock.calls[0]?.[1]).toMatchObject({ headers: { 'Idempotency-Key': 'stable-key' } })
  expect(mocked.mock.calls[1]?.[1]).toMatchObject({ headers: { 'Idempotency-Key': 'stable-key' } })
})

it('授权被撤销时后台写入显示 403 且不宣称创建成功', async () => {
  mocked.mockReset()
  mocked.mockRejectedValueOnce(new RequestError(403, 'FORBIDDEN', 'forbidden'))
  const page = mount(CatalogAdmin, { props: { token: 'test', staff: staff(['catalog.write']) } })
  await page.get('input').setValue('撤权测试')
  await page.get('form').trigger('submit')
  await flushPromises()
  expect(page.text()).toContain('当前权限不足或已撤销')
  expect(page.text()).not.toContain('分类已创建')
  expect(mocked).toHaveBeenCalledTimes(1)
})

it('读取完整首页配置后保存时保留未来轮播', async () => {
  mocked.mockReset()
  const banner = { image_url: 'https://images.example.test/future.jpg', target_type: 'product', target_id: 1, starts_at: '2027-01-01T00:00:00+08:00', ends_at: '2027-02-01T00:00:00+08:00' }
  mocked.mockResolvedValueOnce({ banners: [banner], featured_product_ids: [1], config_version: 4 })
    .mockResolvedValueOnce({ config_version: 5 })
  const page = mount(CatalogAdmin, { props: { token: 'test', staff: staff(['content.read', 'content.write']) } })
  await page.findAll('button').find(button => button.text() === '读取配置')!.trigger('click')
  await flushPromises()
  expect(page.text()).toContain('当前版本 4')
  await page.get('form').trigger('submit')
  await flushPromises()
  expect(mocked.mock.calls[1]?.[0]).toBe('/staff/home')
  const body = JSON.parse(String(mocked.mock.calls[1]?.[1]?.body))
  expect(body).toEqual({ version: 4, banners: [banner], featured_product_ids: [1] })
})
