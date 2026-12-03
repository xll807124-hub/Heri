<script setup lang="ts">
import { openMainPage, type MainPage } from '../platform/navigation'
defineProps<{ current: MainPage }>()
const links: { key: MainPage; label: string }[] = [
  { key: 'index', label: '首页' }, { key: 'catalog', label: '选物' },
  { key: 'cart', label: '购物车' }, { key: 'profile', label: '我的' }
]
</script>
<template>
  <view class="nav" role="navigation" aria-label="主导航">
    <view class="brand"><text class="brand-cn">栖禾</text><text class="brand-en">HERI</text></view>
    <button v-for="link in links" :key="link.key" class="item" :class="{ active: link.key === current }" :aria-label="link.label" @click="link.key !== current && openMainPage(link.key)">
      <view class="icon-wrap"><image class="icon" :src="`/static/icons/${link.key}${link.key === current ? '-active' : ''}.png`" mode="aspectFit" aria-hidden="true" /></view>
      <text>{{ link.label }}</text>
    </button>
  </view>
</template>
<style scoped>
.nav{position:fixed;z-index:20;left:50%;bottom:calc(12px + env(safe-area-inset-bottom));transform:translateX(-50%);display:flex;box-sizing:border-box;width:min(440px,calc(100% - 28px));padding:7px;border:1px solid rgba(228,225,217,.95);border-radius:25px;background:rgba(255,253,250,.96);box-shadow:0 12px 38px rgba(35,53,43,.12)}.item{position:relative;flex:0 0 25%;width:25%;min-width:0;box-sizing:border-box;margin:0;padding:7px 0 8px;border-radius:18px;background:transparent;color:#8a918b;font-size:10px;line-height:1.45}.item.active{background:#e8eee8;color:#34574a;font-weight:650}.icon-wrap{display:flex;align-items:center;justify-content:center;width:38px;height:27px;margin:0 auto 3px}.icon{width:21px;height:21px}.item.active .icon{animation:nav-appear .32s cubic-bezier(.2,.8,.2,1)}@keyframes nav-appear{from{opacity:.5;transform:translateY(4px)}to{opacity:1;transform:none}}
/* Match the Vue storefront's warm paper, sage surfaces and responsive card language. */
.brand{display:flex;align-items:baseline;gap:10px;margin-right:auto;white-space:nowrap}.brand-cn{font-size:19px;font-weight:650;letter-spacing:.05em;color:#304a3e}.brand-en{font-size:9px;font-weight:700;letter-spacing:.16em;color:#819183}.nav{top:12px;bottom:auto;width:min(1200px,calc(100% - 36px));max-width:1200px;padding:10px 18px;border:1px solid rgba(255,255,255,.9);border-radius:22px;background:rgba(255,254,250,.9);box-shadow:0 10px 38px rgba(38,59,50,.09);backdrop-filter:blur(18px)}.item{flex:0 0 auto;width:auto;min-width:72px;padding:8px 12px;border-radius:999px;font-size:13px}.item.active{background:#e5eae2;color:#304a3e}.icon-wrap{display:none}@media(max-width:700px){.nav{top:auto;bottom:calc(10px + env(safe-area-inset-bottom));width:calc(100% - 24px);padding:6px;border-radius:20px}.brand{display:none}.item{flex:1;width:25%;min-width:0;padding:6px 0;font-size:10px}.icon-wrap{display:flex}}
@media(min-width:701px){.nav{top:56px}}
</style>
