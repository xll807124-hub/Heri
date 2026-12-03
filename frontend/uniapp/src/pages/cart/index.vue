<script setup lang="ts">
import { computed, ref } from 'vue'
import { onShow } from '@dcloudio/uni-app'
import MainNav from '../../components/MainNav.vue'
import { displayImage } from '../../services/demoImage'
import { createDemoOrder, getDemoCart, money, saveDemoCart, type DemoLine } from '../../services/demoShop'
const lines = ref<DemoLine[]>([])
const checkout = ref(false)
const submitted = ref(false)
const total = computed(() => lines.value.reduce((sum, line) => sum + line.priceFen * line.quantity, 0))
onShow(() => { lines.value = getDemoCart() })
function openCatalog() { uni.reLaunch({ url: '/pages/catalog/index' }) }
function change(skuId: string, delta: number) {
  lines.value = lines.value.map(line => line.skuId === skuId ? { ...line, quantity: Math.max(0, Math.min(99, line.quantity + delta)) } : line).filter(line => line.quantity > 0)
  saveDemoCart(lines.value)
  if (!lines.value.length) checkout.value = false
}
function submit() {
  if (!lines.value.length || submitted.value) return
  submitted.value = true
  createDemoOrder(lines.value)
  lines.value = []; checkout.value = false
  uni.showModal({ title: '演示订单已生成', content: '这是本机演示记录，没有发起真实下单或付款。', showCancel: false })
  submitted.value = false
}
</script>
<template>
  <view class="page-shell">
    <view class="head"><text class="eyebrow">THE SELECTED OBJECTS</text><view class="section-heading">购物车</view><text class="sub">把喜欢的日常，慢慢收集。</text></view>
    <view class="demo-note">本页仅供演示。价格、库存和订单未由服务端确认。</view>
    <view v-if="!lines.length" class="soft-card empty"><view class="empty-mark">○</view><view class="empty-title">尚未收藏心仪之物</view><text class="sub">从一件刚刚好的物件开始</text><button class="primary" @click="openCatalog">去选物 ↗</button></view>
    <template v-else>
      <view v-for="line in lines" :key="line.skuId" class="line soft-card">
        <image v-if="line.image" class="cover" :src="displayImage(line.image)" mode="aspectFill" />
        <view v-else class="cover fallback">栖禾</view>
        <view class="line-copy"><text class="line-name">{{ line.title }}</text><text class="sub">{{ line.spec }}</text><text class="price">{{ money(line.priceFen) }}</text><view class="stepper"><button :aria-label="`减少${line.title}数量`" @click="change(line.skuId,-1)">−</button><text>{{ line.quantity }}</text><button :aria-label="`增加${line.title}数量`" @click="change(line.skuId,1)">＋</button></view></view>
      </view>
      <view class="summary soft-card"><view class="summary-row"><text>商品金额</text><text>{{ money(total) }}</text></view><view class="summary-row"><text>配送费用</text><text>演示未计算</text></view><view class="summary-row grand"><text>演示合计</text><text>{{ money(total) }}</text></view></view>
      <view v-if="checkout" class="checkout soft-card"><text class="eyebrow">CHECKOUT PREVIEW</text><view class="checkout-title">确认演示订单</view><text class="sub">仅保存本机演示记录；不填写地址，不调用支付。</text><view class="checkout-actions"><button class="secondary" @click="checkout=false">返回购物车</button><button class="primary" :disabled="submitted" @click="submit">{{ submitted ? '提交中…' : '生成演示订单' }}</button></view></view>
      <button v-else class="primary checkout-button" @click="checkout=true">预览结算 · {{ money(total) }} ↗</button>
    </template>
    <MainNav current="cart" />
  </view>
</template>
<style scoped>
.head{padding:22px 4px 27px;border-bottom:1px solid #e4e1d9}.section-heading{margin:9px 0}.sub{display:block;color:#777e78;font-size:13px;line-height:1.75}.demo-note{margin:22px 0;padding:12px 16px;border-left:2px solid #a77f60;background:#f0ede6;color:#806c5b;font-size:12px;line-height:1.7}.empty{display:flex;align-items:center;flex-direction:column;padding:60px 20px;margin-top:20px;text-align:center}.empty-mark{font-family:Georgia,serif;font-size:68px;color:#a77f60;line-height:1}.empty-title{margin:16px 0 6px;font-family:Georgia,"Songti SC",serif;font-size:22px}.primary{margin:22px 0 0;padding:12px 24px;border-radius:99px;background:#34574a;color:#fffdfa;font-size:13px;box-shadow:0 10px 22px rgba(52,87,74,.14)}.line{display:flex;gap:18px;margin:15px 0;padding:15px}.cover{flex:none;width:115px;height:135px;border-radius:80px 80px 12px 12px;background:#e8eee8}.fallback{display:flex;align-items:center;justify-content:center;color:#34574a;font-family:Georgia,"Songti SC",serif}.line-copy{flex:1;min-width:0;display:flex;flex-direction:column;align-items:start}.line-name{font-size:16px;color:#252b28}.price{margin-top:8px;font-size:16px;color:#34574a}.stepper{display:flex;align-items:center;gap:15px;margin-top:auto;border:1px solid #e4e1d9;border-radius:99px}.stepper button{min-width:36px;margin:0;padding:0;background:transparent;color:#34574a;font-size:19px}.stepper text{font-size:13px}.summary{margin-top:23px;padding:25px}.summary-row{display:flex;justify-content:space-between;padding:9px 0;color:#777e78;font-size:13px}.summary-row.grand{margin-top:12px;padding-top:19px;border-top:1px solid #e4e1d9;color:#252b28;font-size:17px}.checkout-button{width:100%;margin-top:19px}.checkout{margin-top:21px;padding:26px}.checkout-title{margin:11px 0;font-family:Georgia,"Songti SC",serif;font-size:27px}.checkout-actions{display:flex;justify-content:flex-end;flex-wrap:wrap;gap:10px;margin-top:18px}.checkout-actions .primary,.checkout-actions .secondary{margin:0}.secondary{padding:10px 18px;border:1px solid #e4e1d9;border-radius:99px;background:#fffdfa;color:#34574a;font-size:13px}@media(max-width:430px){.cover{width:94px;height:115px}.line{gap:13px}}
/* Match the Vue storefront's warm paper, sage surfaces and responsive card language. */
.page-shell{max-width:1000px}.head{padding:12px 0 23px}.head .section-heading{margin:8px 0}.demo-note{border-left:3px solid #ae795c;border-radius:0 10px 10px 0;background:#f5eee7}.empty{margin-top:22px;padding:62px 22px;border-radius:26px}.empty-mark{color:#ae795c}.empty-title,.checkout-title{font-family:inherit;font-weight:550}.primary{min-height:46px;border-radius:999px;background:#304a3e;box-shadow:0 10px 22px rgba(48,74,62,.14)}.line{align-items:center;gap:20px;padding:18px;border-radius:20px}.cover{width:90px;height:106px;border-radius:13px;background:#e5eae2}.line-name{font-weight:550}.price{color:#304a3e}.summary{max-width:430px;margin-left:auto;padding:24px}.checkout-button{max-width:430px;margin-left:auto}.checkout{padding:26px}.secondary{min-height:44px;border-radius:12px}@media(max-width:560px){.line{gap:13px;padding:12px}.cover{width:78px;height:94px}.summary,.checkout-button{max-width:none}.checkout-actions{display:grid;grid-template-columns:1fr 1fr}.checkout-actions button{padding:10px 12px}}
</style>
