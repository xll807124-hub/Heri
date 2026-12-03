<script setup lang="ts">
import { ref } from 'vue'
import { displayImage } from '../../services/demoImage'
import { onShow } from '@dcloudio/uni-app'
import MainNav from '../../components/MainNav.vue'
import { getCategories, getProducts, type Category, type ProductCard, type ProductQuery } from '../../services/catalog'

const categories = ref<Category[]>([])
const phase = ref<'loading' | 'ready' | 'error'>('loading')
const errorMessage = ref('')
const products = ref<ProductCard[]>([])
const productPhase = ref<'loading' | 'ready' | 'error'>('loading')
const productError = ref('')
const keyword = ref('')
const categoryId = ref('')
const sort = ref<ProductQuery['sort']>('default')
const page = ref(1)
const hasNext = ref(false)
const loadingMore = ref(false)
let requestVersion = 0
let productVersion = 0
async function load() {
  const version = ++requestVersion
  phase.value = 'loading'
  try {
    const result = await getCategories()
    if (version !== requestVersion) return
    categories.value = result
    phase.value = 'ready'
  } catch (error) {
    if (version !== requestVersion) return
    errorMessage.value = error instanceof Error ? error.message : '加载失败，请重试'
    phase.value = 'error'
  }
}
onShow(() => { void load() })
async function loadProducts(append = false) {
  if (append && (loadingMore.value || !hasNext.value)) return
  const version = ++productVersion
  const nextPage = append ? page.value + 1 : 1
  if (append) loadingMore.value = true
  else { productPhase.value = 'loading'; products.value = [] }
  try {
    const result = await getProducts({ categoryId: categoryId.value, keyword: keyword.value, sort: sort.value, page: nextPage })
    if (version !== productVersion) return
    products.value = append ? [...products.value, ...result.items] : result.items
    page.value = result.page
    hasNext.value = result.has_next
    productPhase.value = 'ready'
  } catch (error) {
    if (version !== productVersion) return
    productError.value = error instanceof Error ? error.message : '商品加载失败，请重试'
    productPhase.value = 'error'
  } finally { if (version === productVersion) loadingMore.value = false }
}
function chooseCategory(id: string) { categoryId.value = id; void loadProducts() }
function openProduct(id: string) { uni.navigateTo({ url: `/pages/product/index?id=${encodeURIComponent(id)}` }) }
onShow(() => { void loadProducts() })
</script>
<template>
  <view class="page-shell">
    <view class="catalog-head rise"><text class="eyebrow">EXPLORE OBJECTS</text><view class="section-heading">选物</view><view class="head-decor">✦</view></view>
    <view v-if="phase === 'loading'" class="notice" role="status">正在加载分类…</view>
    <view v-else-if="phase === 'error'" class="notice" role="status">{{ errorMessage }}<button class="retry" @click="load">重试</button></view>
    <view v-else-if="!categories.length" class="soft-card notice" role="status">暂无分类</view>
    <view v-else class="categories"><button class="category" :class="{ active: !categoryId }" @click="chooseCategory('')">全部</button><button v-for="category in categories" :key="category.id" class="category" :class="{ active: categoryId === category.id }" @click="chooseCategory(category.id)">{{ category.title }}</button></view>
    <view class="filters soft-card"><image class="search-icon" src="/static/icons/search.png" mode="aspectFit" aria-hidden="true" /><input v-model="keyword" class="search" placeholder="搜索喜欢的物件" confirm-type="search" @confirm="loadProducts()" /><button class="search-button" @click="loadProducts()">搜索</button></view>
    <picker :range="['综合排序','价格从低到高','价格从高到低','最新上架']" @change="sort = (['default','price_asc','price_desc','newest'] as const)[Number($event.detail.value)]; loadProducts()"><view class="sort">{{ sort === 'price_asc' ? '价格从低到高' : sort === 'price_desc' ? '价格从高到低' : sort === 'newest' ? '最新上架' : '综合排序' }}⌄</view></picker>
    <view v-if="productPhase === 'loading'" class="notice" role="status">正在加载商品…</view>
    <view v-else-if="productPhase === 'error'" class="notice" role="status">{{ productError }}<button class="retry" @click="loadProducts()">重试</button></view>
    <view v-else-if="!products.length" class="soft-card notice" role="status">没有找到商品</view>
    <view v-else class="products"><button v-for="(item, index) in products" :key="item.id" class="product rise" :style="{ animationDelay: `${Math.min(index, 6) * 60}ms` }" @click="openProduct(item.id)"><view class="image-wrap"><image v-if="item.cover_image_url" class="cover" :src="displayImage(item.cover_image_url)" mode="aspectFill" /><view v-else class="cover fallback">栖禾</view></view><view class="product-copy"><text class="name">{{ item.title }}</text><text class="price">¥{{ (item.min_price_fen / 100).toFixed(2) }}</text><text v-if="!item.orderable" class="stock">暂不可购买</text></view></button></view>
    <button v-if="productPhase === 'ready' && hasNext" class="more" :disabled="loadingMore" @click="loadProducts(true)">{{ loadingMore ? '加载中…' : '加载更多' }}</button>
    <MainNav current="catalog" />
  </view>
</template>
<style scoped>
.catalog-head{position:relative;overflow:hidden;padding:38px 4px 24px;border-bottom:1px solid #e4e1d9}.catalog-head::after{content:"";position:absolute;right:22px;top:28px;width:110px;height:110px;border:1px solid #dce6db;border-radius:50%;box-shadow:0 0 0 25px rgba(220,230,219,.24)}.catalog-head .section-heading{position:relative;z-index:1;margin-top:12px}.head-decor{position:absolute;right:21px;bottom:12px;color:#a77f60;font-size:22px}.categories{display:flex;flex-wrap:wrap;gap:8px;margin:24px 0}.category{min-height:42px;margin:0;padding:8px 17px;border:1px solid #e4e1d9;border-radius:99px;background:#fffdfa;color:#777e78;font-size:12px}.category.active{border-color:#34574a;background:#34574a;color:#fffdfa}.filters{display:flex;align-items:center;gap:10px;padding:7px 8px 7px 18px;border-radius:99px}.search-icon{width:19px;height:19px;opacity:.65}.search{flex:1;min-width:0;font-size:14px}.search-button{margin:0;padding:8px 19px;border-radius:99px;background:#34574a;color:#fffdfa;font-size:12px}.sort{margin:24px 2px 17px;text-align:right;color:#34574a;font-size:12px}.products{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:24px 16px}.product{display:block;min-width:0;margin:0;padding:0;background:transparent;text-align:left}.product:nth-child(even){margin-top:28px}.image-wrap{overflow:hidden;width:100%;height:265px;border-radius:155px 155px 18px 18px;background:#e8eee8}.cover{width:100%;height:100%;transition:transform .6s cubic-bezier(.2,.8,.2,1)}.fallback{display:flex;align-items:center;justify-content:center;color:#34574a;font-family:Georgia,"Songti SC",serif;font-size:28px;letter-spacing:.12em}.product-copy{display:flex;flex-direction:column;gap:5px;padding:12px 3px}.name{overflow:hidden;color:#252b28;font-size:14px;text-overflow:ellipsis;white-space:nowrap}.price{font-size:16px;font-weight:600;color:#34574a}.stock{font-size:11px;color:#a77f60}.more{margin-top:30px;padding:9px 22px;border:1px solid #e4e1d9;border-radius:99px;background:#fffdfa;color:#34574a;font-size:13px}@media(hover:hover){.product:hover .cover{transform:scale(1.035)}}@media(max-width:650px){.catalog-head{padding-top:22px}.image-wrap{height:206px}.products{gap:16px 12px}}
/* Match the Vue storefront's warm paper, sage surfaces and responsive card language. */
.catalog-head{padding:20px 0 22px}.catalog-head::after,.head-decor{display:none}.catalog-head .section-heading{margin-top:8px}.categories{margin:20px 0 16px}.category{border-radius:11px;background:#fffefa;color:#59645a}.category.active{border-color:#596e5d;background:#e5eae2;color:#304a3e;font-weight:650}.filters{max-width:740px;padding:7px 8px 7px 16px;border:1px solid #dedfd8;border-radius:14px;background:#fffefa;box-shadow:none}.search-button{min-height:42px;border-radius:10px;background:#304a3e}.sort{margin:20px 2px 16px}.products{grid-template-columns:repeat(4,minmax(0,1fr));gap:24px 18px}.product,.product:nth-child(even){margin-top:0;padding:9px;border:1px solid #fff;border-radius:22px;background:rgba(255,255,255,.75);box-shadow:0 12px 30px rgba(66,94,74,.07);transition:transform .25s,box-shadow .25s}.image-wrap{height:270px;border-radius:15px;background:#e9eee8}.product-copy{padding:12px 7px 5px}.name{font-size:14px}.price{color:#304a3e}.more{display:block;margin:30px auto 0;border-radius:12px}@media(hover:hover){.product:hover{transform:translateY(-4px);box-shadow:0 18px 40px rgba(66,94,74,.15)}}@media(max-width:950px){.products{grid-template-columns:repeat(3,minmax(0,1fr))}}@media(max-width:650px){.products{grid-template-columns:repeat(2,minmax(0,1fr));gap:12px}.image-wrap{height:190px}.product{padding:7px}.product-copy{padding:9px 3px 4px}.name,.price{font-size:12px}.filters{max-width:none}}
</style>
