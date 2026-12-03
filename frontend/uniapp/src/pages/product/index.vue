<script setup lang="ts">
import { computed, ref } from 'vue'
import { displayImage } from '../../services/demoImage'
import { onLoad } from '@dcloudio/uni-app'
import { CatalogError, getProduct, type ProductDetail } from '../../services/catalog'
import { addDemoLine } from '../../services/demoShop'

const product = ref<ProductDetail | null>(null)
const selectedSkuId = ref('')
const phase = ref<'loading' | 'ready' | 'missing' | 'error'>('loading')
const errorMessage = ref('')
const productId = ref('')
let requestVersion = 0

const selectedSku = computed(() => product.value?.skus.find(sku => sku.id === selectedSkuId.value) ?? null)
const price = computed(() => selectedSku.value ? `¥${(selectedSku.value.price_fen / 100).toFixed(2)}` : '暂无报价')
const images = computed(() => {
  const list = product.value?.images || []
  const selected = selectedSku.value?.image_url
  return selected ? [selected, ...list.filter(url => url !== selected)] : list
})
const activeImage = ref(0)

async function load() {
  const version = ++requestVersion
  phase.value = 'loading'
  try {
    const data = await getProduct(productId.value)
    if (version !== requestVersion) return
    product.value = data
    selectedSkuId.value = data.skus[0]?.id || ''
    activeImage.value = 0
    phase.value = 'ready'
  } catch (error) {
    if (version !== requestVersion) return
    product.value = null
    const failure = error as CatalogError
    errorMessage.value = failure.message || '加载失败，请重试'
    phase.value = failure.code === 'PRODUCT_NOT_FOUND' ? 'missing' : 'error'
  }
}

onLoad(options => { productId.value = String(options?.id || ''); void load() })
function back() { uni.navigateBack({ delta: 1, fail: () => uni.reLaunch({ url: '/pages/catalog/index' }) }) }
function addToCart() {
  const item = product.value; const sku = selectedSku.value
  if (!item || !sku?.orderable) return
  addDemoLine({ skuId: sku.id, productId: item.id, title: item.title, spec: sku.spec, image: sku.image_url || item.images[0] || '', priceFen: sku.price_fen, quantity: 1 })
  uni.showToast({ title: '已加入演示购物车', icon: 'none' })
}
function openCart() { uni.reLaunch({ url: '/pages/cart/index' }) }
</script>

<template>
  <view class="page">
    <button class="back" @click="back">← 选物</button>
    <view v-if="phase === 'loading'" class="status" role="status">正在加载商品…</view>
    <view v-else-if="phase === 'missing'" class="status" role="status">商品已下架或不存在。<button class="retry" @click="back">返回选物</button></view>
    <view v-else-if="phase === 'error'" class="status" role="status">{{ errorMessage }}<button class="retry" @click="load">重试</button></view>
    <view v-else-if="product" class="content">
      <view v-if="images.length" class="gallery rise">
        <swiper class="gallery-swiper" circular :indicator-dots="false" :current="activeImage" @change="activeImage = $event.detail.current">
          <swiper-item v-for="(url, index) in images" :key="url"><image class="hero" :src="displayImage(url)" mode="aspectFill" :alt="`${product.title} 图片${index + 1}`" /></swiper-item>
        </swiper>
        <text v-if="images.length > 1" class="gallery-count">{{ activeImage + 1 }} / {{ images.length }}</text>
      </view>
      <view v-else class="hero placeholder">栖禾</view>
      <view class="product-info rise">
        <text class="category">{{ product.category.title }}</text>
        <view class="title">{{ product.title }}</view>
        <view class="price">{{ price }}</view>
      </view>
      <view class="detail-card">
        <view class="spec-title">选择规格</view>
        <view v-if="!product.skus.length" class="muted">暂无可选规格</view>
        <view v-else class="specs">
          <button v-for="sku in product.skus" :key="sku.id" class="spec" :class="{ selected: sku.id === selectedSkuId }" :aria-label="`选择${sku.spec}`" @click="selectedSkuId = sku.id; activeImage = 0">{{ sku.spec }}</button>
        </view>
        <view v-if="!selectedSku?.orderable" class="muted">当前规格暂不可购买</view>
      </view>
      <view v-if="product.description || product.after_sale_summary" class="detail-card">
        <view class="spec-title">商品详情</view>
        <view v-if="product.description" class="description">{{ product.description }}</view>
        <view v-if="product.after_sale_summary" class="after-sale">{{ product.after_sale_summary }}</view>
      </view>
      <view class="purchase-bar"><view><text class="bar-label">演示价格</text><view class="bar-price">{{ price }}</view></view><view class="purchase-actions"><button class="cart-link" @click="openCart">购物车</button><button class="buy" :disabled="!selectedSku?.orderable" @click="addToCart">加入购物车</button></view></view>
    </view>
  </view>
</template>

<style scoped>
.page{box-sizing:border-box;max-width:1120px;margin:auto;padding:18px clamp(18px,4vw,44px) calc(120px + env(safe-area-inset-bottom));color:#252b28}.back{margin:0 0 24px;padding:8px 0;background:transparent;color:#34574a;text-align:left;font-size:13px}.status{padding:75px 20px;color:#777e78;text-align:center}.gallery{position:relative;overflow:hidden;border-radius:240px 240px 26px 26px;background:#e8eee8}.gallery-swiper{height:420px}.hero{width:100%;height:420px;background:#e8eee8}.placeholder{display:flex;align-items:center;justify-content:center;height:420px;border-radius:240px 240px 26px 26px;background:linear-gradient(145deg,#dce6db,#f1eadf);color:#34574a;font-family:Georgia,"Songti SC",serif;font-size:40px}.gallery-count{position:absolute;right:16px;bottom:16px;padding:7px 13px;border-radius:99px;background:rgba(255,253,250,.9);color:#34574a;font-size:11px}.product-info{padding:28px 3px 14px}.category{display:block;color:#a77f60;font-size:10px;font-weight:650;letter-spacing:.25em}.title{margin:10px 0 15px;font-family:Georgia,"Songti SC",serif;font-size:clamp(34px,5vw,56px);font-weight:400;line-height:1.3;letter-spacing:-.035em}.price{margin:12px 0;color:#34574a;font-size:28px;font-weight:550}.detail-card{margin:18px 0;padding:23px;background:#fffdfa;border:1px solid #e4e1d9;border-radius:18px;box-shadow:0 14px 36px rgba(43,55,45,.035)}.spec-title{font-size:14px;font-weight:600}.specs{display:flex;flex-wrap:wrap;gap:9px;margin:17px 0 8px}.spec{min-height:42px;margin:0;padding:8px 18px;border:1px solid #e4e1d9;border-radius:99px;background:#fffdfa;color:#34574a;font-size:12px}.spec.selected{border-color:#34574a;background:#34574a;color:#fffdfa}.muted{color:#a77f60;font-size:12px}.description{margin-top:13px;color:#777e78;font-size:14px;line-height:1.9}.after-sale{margin-top:17px;padding-top:15px;border-top:1px solid #e4e1d9;color:#777e78;font-size:12px;line-height:1.8}.purchase-bar{position:fixed;z-index:15;left:0;right:0;bottom:0;display:flex;align-items:center;justify-content:space-between;gap:12px;box-sizing:border-box;padding:11px clamp(18px,4vw,44px) calc(11px + env(safe-area-inset-bottom));border-top:1px solid #e4e1d9;background:rgba(255,253,250,.97);box-shadow:0 -12px 30px rgba(43,55,45,.045)}.purchase-bar>view:first-child{flex:none;min-width:76px}.purchase-actions{display:flex;align-items:center;justify-content:flex-end;gap:8px;min-width:0}.bar-label{color:#777e78;font-size:11px}.bar-price{margin-top:3px;color:#34574a;font-size:21px;font-weight:600}.cart-link,.buy{margin:0;padding:10px 16px;border-radius:99px;font-size:13px;white-space:nowrap}.cart-link{border:1px solid #e4e1d9;background:#fffdfa;color:#34574a}.buy{background:#34574a;color:#fffdfa}.buy[disabled]{opacity:.5}@media(max-width:430px){.purchase-bar{gap:7px;padding-left:12px;padding-right:12px}.cart-link,.buy{padding:9px 10px;font-size:11px}.bar-price{font-size:18px}}@media(min-width:800px){.content{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,.9fr);column-gap:6%;align-items:start}.gallery,.placeholder{grid-row:1 / span 3}.gallery-swiper,.hero,.placeholder{height:590px}.product-info{padding-top:36px}.purchase-bar{max-width:1120px;left:50%;transform:translateX(-50%)}}
/* Match the Vue storefront's warm paper, sage surfaces and responsive card language. */
.page{max-width:1320px;padding:100px clamp(18px,5vw,76px) 130px}.back{margin-bottom:16px}.gallery,.placeholder{border-radius:28px;background:#e9eee8;box-shadow:0 22px 46px rgba(52,81,65,.13)}.gallery-swiper,.hero,.placeholder{height:520px}.product-info{padding:14px 0}.category{color:#596e5d;letter-spacing:.16em}.title{font-family:inherit;font-size:clamp(32px,3.3vw,46px);font-weight:570;line-height:1.18}.price{color:#304a3e;font-size:25px}.detail-card{border:1px solid #e6e8e2;border-radius:18px;background:rgba(255,254,250,.9);box-shadow:0 12px 32px rgba(48,74,62,.04)}.spec{border-radius:11px}.spec.selected{border-color:#596e5d;background:#e5eae2;color:#304a3e;font-weight:650}.description{color:#59645d}.purchase-bar{justify-content:center;gap:clamp(20px,8vw,120px);border-color:#dedfd8;background:rgba(255,254,250,.96);backdrop-filter:blur(18px)}.bar-price{color:#304a3e}.cart-link{border-radius:12px}.buy{min-height:44px;border-radius:999px;background:#304a3e}@media(max-width:800px){.page{padding:24px 18px 125px}.gallery-swiper,.hero,.placeholder{height:390px}.product-info{padding:20px 0 8px}.purchase-bar{justify-content:space-between}}@media(max-width:430px){.gallery-swiper,.hero,.placeholder{height:320px}.purchase-bar{padding:10px 12px calc(10px + env(safe-area-inset-bottom))}}
</style>
