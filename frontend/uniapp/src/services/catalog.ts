export interface ProductSku {
  id: string
  spec: string
  price_fen: number
  price_version: number
  image_url: string
  stock_status: string
  orderable: boolean
}

export interface ProductDetail {
  id: string
  title: string
  images: string[]
  description: string
  category: { id: string; title: string }
  skus: ProductSku[]
  after_sale_summary: string
}

interface ApiEnvelope<T> { data: T; request_id: string }
export interface Category { id: string; parent_id: string | null; title: string; image_url: string; sort_order: number }
export interface ProductCard { id: string; title: string; cover_image_url: string; min_price_fen: number; price_version: number; stock_status: string; orderable: boolean }
export interface ProductPage { items: ProductCard[]; page: number; has_next: boolean }
export interface HomeContent { banners: { id: string; image_url: string; target_type: string; target_id: string }[]; featured_products: ProductCard[]; config_version: number }
export interface ProductQuery { categoryId?: string; keyword?: string; sort?: 'default' | 'price_asc' | 'price_desc' | 'newest'; page?: number }

export class CatalogError extends Error {
  constructor(public readonly code: string, message: string) { super(message) }
}

let devBase = 'http://127.0.0.1:8080'
let sameOriginH5 = false
// #ifdef H5
devBase = ''
sameOriginH5 = true
// #endif
const apiBase = import.meta.env.VITE_API_BASE_URL || (import.meta.env.DEV ? devBase : '')

async function getPublic<T>(path: string, valid: (value: unknown) => value is T): Promise<T> {
  if (!apiBase && !sameOriginH5) throw new CatalogError('API_NOT_CONFIGURED', '商品服务尚未配置')
  try {
    const response = await uni.request({ url: `${apiBase}/api/v1${path}`, method: 'GET', timeout: 10000 })
    if (response.statusCode === 404) throw new CatalogError('NOT_FOUND', '内容已失效，请刷新后重试')
    if (response.statusCode < 200 || response.statusCode >= 300) {
      const body = response.data as { code?: string; message?: string }
      throw new CatalogError(body.code || 'REQUEST_FAILED', body.message || '加载失败，请重试')
    }
    const data = (response.data as ApiEnvelope<unknown>)?.data
    if (!valid(data)) throw new CatalogError('INVALID_RESPONSE', '服务数据暂不可用')
    return data
  } catch (error) {
    if (error instanceof CatalogError) throw error
    throw new CatalogError('NETWORK_ERROR', '网络连接失败，请重试')
  }
}

const isCard = (value: unknown): value is ProductCard => !!value && typeof value === 'object' && typeof (value as ProductCard).id === 'string' && typeof (value as ProductCard).title === 'string' && typeof (value as ProductCard).min_price_fen === 'number'

export function getProducts(query: ProductQuery = {}): Promise<ProductPage> {
  const params: string[] = []
  if (query.categoryId) params.push(`category_id=${encodeURIComponent(query.categoryId)}`)
  if (query.keyword) params.push(`q=${encodeURIComponent(query.keyword.trim())}`)
  params.push(`sort=${query.sort || 'default'}`)
  params.push(`page=${Math.max(1, query.page || 1)}`)
  params.push('page_size=20')
  return getPublic(`/products?${params.join('&')}`, (value): value is ProductPage => {
    const page = value as ProductPage
    return !!page && Array.isArray(page.items) && page.items.every(isCard) && typeof page.page === 'number' && typeof page.has_next === 'boolean'
  })
}

export function getHome(): Promise<HomeContent> {
  return getPublic('/home', (value): value is HomeContent => {
    const home = value as HomeContent
    return !!home && Array.isArray(home.banners) && Array.isArray(home.featured_products) && home.featured_products.every(isCard) && typeof home.config_version === 'number'
  })
}

export async function getCategories(): Promise<Category[]> {
  if (!apiBase && !sameOriginH5) throw new CatalogError('API_NOT_CONFIGURED', '商品服务尚未配置')
  try {
    const response = await uni.request({ url: `${apiBase}/api/v1/categories`, method: 'GET', timeout: 10000 })
    if (response.statusCode < 200 || response.statusCode >= 300) throw new CatalogError('REQUEST_FAILED', '分类加载失败，请重试')
    const body = response.data as ApiEnvelope<Category[]>
    if (!Array.isArray(body?.data)) throw new CatalogError('INVALID_RESPONSE', '分类数据暂不可用')
    return body.data
  } catch (error) {
    if (error instanceof CatalogError) throw error
    throw new CatalogError('NETWORK_ERROR', '网络连接失败，请重试')
  }
}

export async function getProduct(id: string): Promise<ProductDetail> {
  if (!/^[1-9]\d*$/.test(id)) throw new CatalogError('INVALID_ID', '商品编号无效')
  if (!apiBase && !sameOriginH5) throw new CatalogError('API_NOT_CONFIGURED', '商品服务尚未配置')
  try {
    const response = await uni.request({
      url: `${apiBase}/api/v1/products/${id}`, method: 'GET', timeout: 10000
    })
    if (response.statusCode === 404) throw new CatalogError('PRODUCT_NOT_FOUND', '商品已下架或不存在')
    if (response.statusCode < 200 || response.statusCode >= 300) {
      const body = response.data as { code?: string; message?: string }
      throw new CatalogError(body.code || 'REQUEST_FAILED', body.message || '加载失败，请重试')
    }
    const body = response.data as ApiEnvelope<ProductDetail>
    if (!body?.data?.id || !Array.isArray(body.data.skus)) throw new CatalogError('INVALID_RESPONSE', '商品数据暂不可用')
    return body.data
  } catch (error) {
    if (error instanceof CatalogError) throw error
    throw new CatalogError('NETWORK_ERROR', '网络连接失败，请重试')
  }
}
