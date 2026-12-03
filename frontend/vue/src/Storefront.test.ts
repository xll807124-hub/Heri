// @vitest-environment jsdom
import { beforeEach, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import Storefront from './Storefront.vue'
import { request } from './api'

vi.mock('./api', async importOriginal => {
  const actual = await importOriginal<typeof import('./api')>()
  return { ...actual, request: vi.fn() }
})
const mockedRequest = vi.mocked(request)
beforeEach(() => { mockedRequest.mockReset(); window.scrollTo = vi.fn() })

it('读取上架商品并在规格选择后加入购物袋，结算不可用时不发起订单请求', async () => {
  mockedRequest.mockResolvedValueOnce({ banners: [], featured_products: [], config_version: 0 })
    .mockResolvedValueOnce([])
    .mockResolvedValueOnce({ items: [{ id: '7', title: '测试商品', cover_image_url: '', min_price_fen: 1200, stock_status: 'IN_STOCK', orderable: true }], has_next: false })
    .mockResolvedValueOnce({ id: '7', title: '测试商品', images: [], description: '', after_sale_summary: '', skus: [{ id: '11', spec: '标准', price_fen: 1200, image_url: null, orderable: true, stock_status: 'IN_STOCK' }] })
  const page = mount(Storefront)
  await flushPromises()
  expect(page.text()).toContain('测试商品')
  await page.get('.shop-product').trigger('click')
  await flushPromises()
  await page.get('.shop-detail .shop-primary').trigger('click')
  await page.get('.shop-header nav button:nth-child(2)').trigger('click')
  expect(page.text()).toContain('展示价 ¥12.00')
  await page.get('.shop-cart .shop-primary').trigger('click')
  expect(page.text()).toContain('结算服务尚未开放')
  expect(mockedRequest).toHaveBeenCalledTimes(4)
})

it('切换 SKU 时显示该 SKU 的服务端价格和可售状态', async () => {
  mockedRequest.mockResolvedValueOnce({ banners: [], featured_products: [], config_version: 0 })
    .mockResolvedValueOnce([])
    .mockResolvedValueOnce({ items: [{ id: '8', title: '双规格商品', cover_image_url: '', min_price_fen: 1000, stock_status: 'IN_STOCK', orderable: true }], has_next: false })
    .mockResolvedValueOnce({ id: '8', title: '双规格商品', images: [], description: '', after_sale_summary: '', skus: [
      { id: 'a', spec: '小号', price_fen: 1000, image_url: null, orderable: true, stock_status: 'IN_STOCK' },
      { id: 'b', spec: '大号', price_fen: 2000, image_url: null, orderable: false, stock_status: 'OUT_OF_STOCK' },
    ] })
  const page = mount(Storefront)
  await flushPromises()
  await page.get('.shop-product').trigger('click')
  await flushPromises()
  expect(page.get('.shop-price').text()).toBe('¥10.00')
  await page.findAll('.shop-sku input')[1]!.setValue()
  expect(page.get('.shop-price').text()).toBe('¥20.00')
  expect(page.get('.shop-detail .shop-primary').attributes('disabled')).toBeDefined()
})

it('商品分页显示可选页码，切换页码并在搜索后回到第一页', async () => {
  const item = { id: '7', title: '测试商品', cover_image_url: '', min_price_fen: 1200, stock_status: 'IN_STOCK', orderable: true }
  mockedRequest.mockResolvedValueOnce({ banners: [], featured_products: [], config_version: 0 })
    .mockResolvedValueOnce([])
    .mockResolvedValueOnce({ items: [item], has_next: true })
    .mockResolvedValueOnce({ items: [item], has_next: false })
    .mockResolvedValueOnce({ items: [item], has_next: false })
  const page = mount(Storefront)
  await flushPromises()
  expect(page.findAll('.shop-page-number').map(button => button.text())).toEqual(['1', '2'])
  await page.findAll('.shop-page-number')[1]!.trigger('click')
  await flushPromises()
  expect(page.get('.shop-page-number[aria-current="page"]').text()).toBe('2')
  expect(mockedRequest.mock.calls[3]![0]).toContain('page=2')
  await page.get('.shop-filters input[type="search"]').setValue('花器')
  await page.get('.shop-filters').trigger('submit')
  await flushPromises()
  expect(page.get('.shop-page-number[aria-current="page"]').text()).toBe('1')
  expect(mockedRequest.mock.calls[4]![0]).toContain('page=1')
})

it('晚到的旧搜索响应不覆盖新搜索结果', async () => {
  let resolveOld!: (value: unknown) => void
  mockedRequest.mockResolvedValueOnce({ banners: [], featured_products: [], config_version: 0 })
    .mockResolvedValueOnce([])
    .mockResolvedValueOnce({ items: [], has_next: false })
    .mockImplementationOnce(() => new Promise(resolve => { resolveOld = resolve }))
    .mockResolvedValueOnce({ items: [{ id: '9', title: '新结果', cover_image_url: '', min_price_fen: 900, stock_status: 'IN_STOCK', orderable: true }], has_next: false })
  const page = mount(Storefront)
  await flushPromises()
  await page.get('.shop-filters input[type="search"]').setValue('旧')
  await page.get('.shop-filters').trigger('submit')
  await page.get('.shop-filters input[type="search"]').setValue('新')
  await page.get('.shop-filters').trigger('submit')
  await flushPromises()
  expect(page.text()).toContain('新结果')
  resolveOld({ items: [{ id: '8', title: '旧结果', cover_image_url: '', min_price_fen: 800, stock_status: 'IN_STOCK', orderable: true }], has_next: false })
  await flushPromises()
  expect(page.text()).toContain('新结果')
  expect(page.text()).not.toContain('旧结果')
})
