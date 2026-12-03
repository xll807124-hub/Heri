<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { request, type RequestError } from './api'
import { displayImage } from './demoImage'
import CheckoutFlow from './CheckoutFlow.vue'

type Category = { id: string; title: string; parent_id: string | null }
type ProductCard = { id: string; title: string; cover_image_url: string; min_price_fen: number; stock_status: string; orderable: boolean }
type Sku = { id: string; spec: string; price_fen: number; image_url: string | null; orderable: boolean; stock_status: string }
type Product = { id: string; title: string; images: string[]; description: string; skus: Sku[]; after_sale_summary: string }
type Home = { banners: { id: string; image_url: string; target_type: string; target_id: string }[]; featured_products: ProductCard[]; config_version: number }
type CartLine = { productId: string; skuId: string; title: string; spec: string; quantity: number; seenPriceFen: number; imageUrl: string }

const categories = ref<Category[]>([])
const products = ref<ProductCard[]>([])
const selectedCategory = ref('')
const query = ref('')
const sort = ref('default')
const page = ref(1)
const hasNext = ref(false)
const knownLastPage = ref(1)
const loading = ref(false)
const error = ref('')
const current = ref<Product | null>(null)
const selectedSku = ref('')
const view = ref<'catalog' | 'product' | 'cart' | 'checkout' | 'account' | 'orders'>('catalog')
const cart = ref<CartLine[]>([])
const notice = ref('')
const home = ref<Home | null>(null)
const homeError = ref('')
const categoryError = ref('')
const detailLoading = ref(false)
let catalogSequence = 0
let detailSequence = 0
const cartCount = computed(() => cart.value.reduce((sum, line) => sum + line.quantity, 0))
const sku = computed(() => current.value?.skus.find(item => item.id === selectedSku.value))
const visiblePages = computed(() => {
  let start = Math.max(1, page.value - 2)
  const end = Math.min(knownLastPage.value, start + 4)
  start = Math.max(1, end - 4)
  return Array.from({ length: end - start + 1 }, (_, index) => start + index)
})
const money = (fen: number) => `¥${(fen / 100).toFixed(2)}`

function resetCatalog() { page.value = 1; knownLastPage.value = 1; hasNext.value = false; void loadCatalog() }
function goPage(target: number) {
  if (loading.value || target === page.value || target < 1 || target > knownLastPage.value) return
  page.value = target
  void loadCatalog()
}

async function loadCatalog() {
  const sequence = ++catalogSequence
  loading.value = true; error.value = ''
  try {
    const params = new URLSearchParams({ page: String(page.value), page_size: '12', sort: sort.value })
    if (query.value.trim()) params.set('q', query.value.trim())
    if (selectedCategory.value) params.set('category_id', selectedCategory.value)
    const data = await request<{ items: ProductCard[]; has_next: boolean }>(`/products?${params}`)
    if (sequence === catalogSequence) {
      products.value = data.items; hasNext.value = data.has_next
      knownLastPage.value = data.has_next ? Math.max(knownLastPage.value, page.value + 1) : page.value
    }
  } catch (cause) {
    if (sequence !== catalogSequence) return
    error.value = (cause as RequestError).status === 404 ? '商品列表服务尚未开放，请稍后再来。' : '商品加载失败，请检查网络后重试。'
    products.value = []
  } finally { if (sequence === catalogSequence) loading.value = false }
}
async function loadHome() {
  try { home.value = await request<Home>('/home'); homeError.value = '' }
  catch { homeError.value = '精选内容暂时无法加载。' }
}
async function openProduct(id: string) {
  const sequence = ++detailSequence
  notice.value = ''; error.value = ''
  detailLoading.value = true
  try {
    const product = await request<Product>(`/products/${encodeURIComponent(id)}`)
    if (sequence !== detailSequence) return
    current.value = product
    selectedSku.value = current.value.skus[0]?.id || ''
    view.value = 'product'; window.scrollTo(0, 0)
  } catch { if (sequence === detailSequence) notice.value = '商品已下架或暂时无法查看，请刷新列表。' }
  finally { if (sequence === detailSequence) detailLoading.value = false }
}
function addToCart() {
  if (!current.value || !sku.value || !sku.value.orderable) return
  const item = cart.value.find(line => line.skuId === sku.value!.id)
  if (item) item.quantity += 1
  else cart.value.push({ productId: current.value.id, skuId: sku.value.id, title: current.value.title, spec: sku.value.spec, quantity: 1, seenPriceFen: sku.value.price_fen, imageUrl: displayImage(sku.value.image_url || current.value.images[0]) })
  notice.value = '已加入购物袋'
}
function changeQuantity(line: CartLine, delta: number) {
  line.quantity += delta
  if (line.quantity <= 0) cart.value = cart.value.filter(item => item !== line)
}
function openCart() { view.value = 'cart'; notice.value = ''; window.scrollTo(0, 0) }
function goCatalog() { ++detailSequence; view.value = 'catalog'; notice.value = ''; window.scrollTo(0, 0) }
function checkout() { view.value = 'checkout'; notice.value = '结算服务尚未开放。购物袋商品不会生成订单或扣款。'; window.scrollTo(0, 0) }
function openAccount() { view.value = 'account'; notice.value = ''; window.scrollTo(0, 0) }
function openOrders() { view.value = 'orders'; notice.value = ''; window.scrollTo(0, 0) }
async function loadCategories() {
  try { categories.value = await request<Category[]>('/categories'); categoryError.value = '' }
  catch { categoryError.value = '分类加载失败，仍可浏览全部商品。' }
}
onMounted(async () => { void loadHome(); void loadCategories(); await loadCatalog() })
</script>

<template>
  <div class="shop">
    <header class="shop-header"><button class="shop-wordmark" @click="goCatalog">栖禾 <small>HERI</small></button><nav aria-label="商城导航"><button @click="goCatalog">探索商品</button><button @click="openCart">购物袋 <span v-if="cartCount">{{ cartCount }}</span></button><button @click="openAccount">我的账户</button><button @click="openOrders">订单</button></nav></header>
    <main>
      <template v-if="view === 'catalog'"><section class="shop-hero"><div><span class="shop-kicker">HERI · 栖禾</span><h1>把喜欢的日常<br>带回生活里。</h1><p>如禾栖于静处，自然柔和。</p><a href="#products">浏览商品 <span aria-hidden="true">↗</span></a></div><div class="shop-hero-art" aria-hidden="true"><span>日常<br>好物</span><i></i></div></section>
        <section v-if="home?.featured_products.length" class="shop-products shop-featured"><div class="shop-section-head"><div><span class="shop-kicker">THE EDIT</span><h2>精选商品</h2></div></div><div class="shop-grid"><button v-for="product in home.featured_products" :key="product.id" class="shop-product" @click="openProduct(product.id)"><span class="shop-product-image"><img v-if="product.cover_image_url" :src="displayImage(product.cover_image_url)" :alt="product.title"><span v-else>暂无图片</span></span><span class="shop-product-meta"><strong>{{ product.title }}</strong><span>{{ money(product.min_price_fen) }} 起</span></span></button></div></section><p v-if="homeError" class="shop-state" role="status">{{ homeError }} <button @click="loadHome">重试</button></p>
        <section id="products" class="shop-products"><div class="shop-section-head"><div><span class="shop-kicker">DISCOVER</span><h2>探索商品</h2></div></div><form class="shop-filters" @submit.prevent="resetCatalog()"><label>搜索商品<input v-model="query" type="search" placeholder="输入商品名称"></label><label>商品分类<select v-model="selectedCategory" @change="resetCatalog()"><option value="">全部分类</option><option v-for="category in categories" :key="category.id" :value="category.id">{{ category.title }}</option></select></label><label>排序<select v-model="sort" @change="resetCatalog()"><option value="default">综合排序</option><option value="newest">最新上架</option><option value="price_asc">价格从低到高</option><option value="price_desc">价格从高到低</option></select></label><button type="submit">搜索</button></form><p v-if="categoryError" class="shop-state" role="status">{{ categoryError }} <button @click="loadCategories">重试分类</button></p><p v-if="detailLoading" class="shop-state" role="status">正在加载商品详情…</p><p v-if="loading" class="shop-state" role="status">正在加载商品…</p><div v-else-if="error" class="shop-state" role="alert"><p>{{ error }}</p><button @click="loadCatalog">重新加载</button></div><p v-else-if="!products.length" class="shop-state">暂时没有符合条件的商品，请调整搜索条件。</p><div v-else class="shop-grid"><button v-for="product in products" :key="product.id" class="shop-product" @click="openProduct(product.id)"><span class="shop-product-image"><img v-if="product.cover_image_url" :src="displayImage(product.cover_image_url)" :alt="product.title"><span v-else>暂无图片</span></span><span class="shop-product-meta"><strong>{{ product.title }}</strong><span>{{ money(product.min_price_fen) }} 起</span></span><small>{{ product.orderable ? '查看商品' : '暂不可购买' }}</small></button></div><nav v-if="products.length" class="shop-pagination" aria-label="商品分页"><button class="shop-page-arrow" type="button" aria-label="上一页" :disabled="page === 1 || loading" @click="goPage(page - 1)">‹</button><button v-if="visiblePages[0] !== 1" class="shop-page-number" type="button" :disabled="loading" @click="goPage(1)">1</button><span v-if="visiblePages[0] > 2" class="shop-page-ellipsis" aria-hidden="true">…</span><button v-for="number in visiblePages" :key="number" class="shop-page-number" type="button" :aria-label="`第 ${number} 页`" :aria-current="page === number ? 'page' : undefined" :class="{ active: page === number }" :disabled="loading" @click="goPage(number)">{{ number }}</button><span v-if="visiblePages[visiblePages.length - 1] < knownLastPage - 1" class="shop-page-ellipsis" aria-hidden="true">…</span><button v-if="visiblePages[visiblePages.length - 1] < knownLastPage" class="shop-page-number" type="button" :disabled="loading" @click="goPage(knownLastPage)">{{ knownLastPage }}</button><button class="shop-page-arrow" type="button" aria-label="下一页" :disabled="(page >= knownLastPage && !hasNext) || loading" @click="goPage(page + 1)">›</button></nav></section></template>
      <template v-else-if="view === 'product' && current"><button class="shop-back" @click="goCatalog">← 返回商品列表</button><div class="shop-detail"><div class="shop-detail-image"><img v-if="sku?.image_url || current.images[0]" :src="displayImage(sku?.image_url || current.images[0])" :alt="current.title"><span v-else>暂无图片</span></div><div class="shop-detail-content"><span class="shop-kicker">PRODUCT DETAILS</span><h1>{{ current.title }}</h1><p class="shop-price">{{ sku ? money(sku.price_fen) : '暂无可售规格' }}</p><p>{{ current.description }}</p><fieldset><legend>选择规格</legend><label v-for="item in current.skus" :key="item.id" class="shop-sku"><input v-model="selectedSku" type="radio" name="sku" :value="item.id"><span>{{ item.spec }} · {{ money(item.price_fen) }}</span></label></fieldset><p class="shop-availability">{{ sku?.orderable ? '有货' : '当前规格暂不可购买' }}</p><button class="shop-primary" :disabled="!sku?.orderable" @click="addToCart">加入购物袋</button><p class="shop-policy">售后说明：{{ current.after_sale_summary || '以订单页面为准。' }}</p></div></div></template>
      <CheckoutFlow v-else-if="view === 'checkout' || view === 'account' || view === 'orders'" :key="view" :lines="cart" :initial-tab="view" @back="openCart" />
      <template v-else><button class="shop-back" @click="goCatalog">← 继续选购</button><section class="shop-cart"><h1>购物袋</h1><p v-if="!cart.length" class="shop-state">购物袋还是空的，去探索商品吧。</p><ul v-else><li v-for="line in cart" :key="line.skuId"><img v-if="line.imageUrl" :src="line.imageUrl" :alt="line.title"><div><strong>{{ line.title }}</strong><p>{{ line.spec }}</p><small>展示价 {{ money(line.seenPriceFen) }}</small></div><div class="shop-quantity"><button :aria-label="`减少 ${line.title} 数量`" @click="changeQuantity(line, -1)">−</button><span>{{ line.quantity }}</span><button :aria-label="`增加 ${line.title} 数量`" @click="changeQuantity(line, 1)">＋</button></div></li></ul><div v-if="cart.length" class="shop-cart-action"><p>运费与优惠将在结算时确认</p><button class="shop-primary" @click="checkout">前往结算</button></div></section></template>
      <p v-if="notice" class="shop-notice" :class="{ 'shop-notice-inline': view === 'checkout' }" role="status">{{ notice }}</p>
    </main><footer class="shop-footer"><strong>栖禾 Heri</strong><span></span><a href="/admin">员工后台入口</a></footer>
  </div>
</template>
