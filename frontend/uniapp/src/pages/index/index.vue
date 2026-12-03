<script setup lang="ts">
import { ref } from 'vue'
import { displayImage } from '../../services/demoImage'
import { onShow } from '@dcloudio/uni-app'
import MainNav from '../../components/MainNav.vue'
import { getHome, type HomeContent } from '../../services/catalog'
const home = ref<HomeContent | null>(null)
const phase = ref<'loading' | 'ready' | 'error'>('loading')
const errorMessage = ref('')
let requestVersion = 0
async function load() {
  const version = ++requestVersion
  phase.value = 'loading'
  try {
    const result = await getHome()
    if (version !== requestVersion) return
    home.value = result
    phase.value = 'ready'
  } catch (error) {
    if (version !== requestVersion) return
    errorMessage.value = error instanceof Error ? error.message : '加载失败'
    phase.value = 'error'
  }
}
function openProduct(id: string) { uni.navigateTo({ url: `/pages/product/index?id=${encodeURIComponent(id)}` }) }
function openCatalog() { uni.reLaunch({ url: '/pages/catalog/index' }) }
onShow(() => { void load() })
</script>
<template>
  <view class="page-shell">
    <view class="hero rise">
      <view class="hero-copy">
        <text class="eyebrow">HERI · VOL. 01</text>
        <view class="hero-title">让喜欢的<br />事物，慢慢来。</view>
        <view class="hero-description">如禾栖于静处，自然柔和。</view>
        <button class="hero-button" @click="openCatalog">探索选物 ↗</button>
      </view>
      <view class="hero-art" aria-hidden="true"><view class="art-shape"><text>栖禾</text></view><view class="float-note"><text class="eyebrow">THIS WEEK'S PICK</text><text class="note-title">一切都刚刚好。</text></view></view>
    </view>
    <view class="section-top"><view><text class="eyebrow">CURATED FOR YOU</text><view class="section-heading">本期精选</view></view><button class="all" @click="openCatalog">全部 <text>→</text></button></view>
    <view v-if="phase === 'loading'" class="soft-card notice" role="status">正在加载…</view>
    <view v-else-if="phase === 'error'" class="soft-card notice" role="status">{{ errorMessage }}<button class="retry" @click="load">重试</button></view>
    <view v-else-if="!home?.featured_products.length" class="soft-card notice" role="status">暂无精选商品</view>
    <view v-else class="featured">
      <button v-for="(item, index) in home.featured_products" :key="item.id" class="card rise" :style="{ animationDelay: `${index * 80}ms` }" @click="openProduct(item.id)">
        <view class="image-wrap"><image v-if="item.cover_image_url" class="cover" :src="displayImage(item.cover_image_url)" mode="aspectFill" /><view v-else class="cover fallback">栖禾</view><text class="card-arrow">↗</text></view>
        <view class="card-bottom"><text class="name">{{ item.title }}</text><text class="price">¥{{ (item.min_price_fen / 100).toFixed(2) }}</text></view>
      </button>
    </view>
    <MainNav current="index" />
  </view>
</template>
<style scoped>
.hero{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,.9fr);align-items:center;gap:5%;min-height:550px;padding:38px 0 75px}.hero-copy{position:relative;z-index:1}.hero-title{margin:27px 0 20px;font-family:Georgia,"Songti SC","Noto Serif CJK SC",serif;font-size:clamp(52px,6vw,86px);font-weight:400;line-height:1.2;letter-spacing:-.06em}.hero-description{max-width:380px;color:#777e78;font-size:15px;line-height:1.9}.hero-button{display:inline-flex;align-items:center;justify-content:center;margin:32px 0 0;padding:13px 25px;border-radius:99px;background:#34574a;color:#fffdfa;font-size:13px;letter-spacing:.06em;box-shadow:0 12px 24px rgba(52,87,74,.16)}.hero-art{position:relative;height:440px}.art-shape{display:flex;align-items:center;justify-content:center;width:82%;height:90%;margin-left:auto;border-radius:230px 230px 30px 30px;background:linear-gradient(145deg,#dce6db 4%,#f1eadf 70%,#d5d6c5);box-shadow:24px 28px 55px rgba(63,76,60,.12);animation:art-float 8s ease-in-out infinite}.art-shape text{font-family:Georgia,"Songti SC",serif;font-size:45px;font-weight:400;letter-spacing:.24em;color:#34574a}.float-note{position:absolute;left:0;bottom:12px;display:flex;flex-direction:column;gap:10px;box-sizing:border-box;width:205px;padding:22px;background:#fffdfa;border:1px solid #e4e1d9;border-radius:3px 18px 18px 18px;box-shadow:0 20px 40px rgba(43,55,45,.09)}.note-title{font-family:Georgia,"Songti SC",serif;font-size:19px}.section-top{display:flex;align-items:end;justify-content:space-between;gap:18px;margin:8px 0 27px}.section-heading{margin-top:10px}.all{margin:0;padding:7px 2px;border-bottom:1px solid #a77f60;background:transparent;color:#34574a;font-size:13px}.featured{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:22px}.card{display:block;min-width:0;margin:0;padding:0;background:transparent;text-align:left}.card:nth-child(even){margin-top:36px}.image-wrap{position:relative;overflow:hidden;height:290px;border-radius:190px 190px 22px 22px;background:#e5ebe5}.cover{width:100%;height:100%;transition:transform .6s cubic-bezier(.2,.8,.2,1)}.fallback{display:flex;align-items:center;justify-content:center;color:#34574a;font-family:Georgia,"Songti SC",serif;font-size:30px;letter-spacing:.12em}.card-arrow{position:absolute;right:14px;bottom:14px;display:flex;align-items:center;justify-content:center;width:34px;height:34px;border-radius:50%;background:#fffdfa;color:#34574a}.card-bottom{display:flex;flex-direction:column;gap:5px;padding:14px 3px 0}.name{overflow:hidden;color:#252b28;font-size:15px;text-overflow:ellipsis;white-space:nowrap}.price{color:#34574a;font-size:16px;font-weight:600}@media(hover:hover){.card:hover .cover{transform:scale(1.035)}}@keyframes art-float{50%{transform:translateY(-8px)}}
@media(max-width:700px){.hero{display:block;min-height:0;padding:20px 0 70px}.hero-title{margin:23px 0 16px;font-size:clamp(43px,11vw,62px)}.hero-description{font-size:13px}.hero-button{margin-top:25px}.hero-art{height:320px;margin-top:37px}.art-shape{width:83%}.art-shape text{font-size:34px}.float-note{width:176px;padding:17px}.image-wrap{height:210px}.featured{gap:15px}.card:nth-child(even){margin-top:24px}}
/* Match the Vue storefront's warm paper, sage surfaces and responsive card language. */
.hero{min-height:450px;gap:clamp(28px,5vw,72px);padding:30px 0 45px}.hero-title{max-width:560px;margin:20px 0 18px;font-family:inherit;font-size:clamp(40px,4.2vw,58px);font-weight:560;line-height:1.18;letter-spacing:-.055em}.hero-description{max-width:420px;font-size:15px;line-height:1.75}.hero-button{min-height:46px;margin-top:28px;padding:10px 24px;background:#304a3e;box-shadow:0 12px 26px rgba(48,74,62,.18)}.hero-art{height:420px;overflow:hidden;border-radius:32px;background:radial-gradient(circle at 77% 18%,#f8f0e2 0,transparent 35%),linear-gradient(135deg,#d9e4d9,#b6c8b8 56%,#829d89);box-shadow:0 26px 55px rgba(44,77,58,.18)}.art-shape{width:45%;height:60%;margin:18% auto 0;border-radius:43% 42% 12% 12%;background:linear-gradient(104deg,#b7c4af,#718974 47%,#4e6b5b 52%,#8ca38a);box-shadow:26px 30px 45px rgba(38,62,43,.27);transform:rotate(-11deg)}.art-shape text{color:#f9faf5;font-family:inherit;font-size:29px;font-weight:500}.float-note{left:auto;right:22px;bottom:22px;width:170px;border:1px solid #fff;border-radius:20px;background:rgba(255,254,250,.84);box-shadow:0 16px 36px rgba(33,59,48,.16)}.note-title{font-family:inherit;font-size:17px;font-weight:550}.section-top{margin:12px 0 24px}.featured{grid-template-columns:repeat(3,minmax(0,1fr));gap:20px}.card,.card:nth-child(even){margin-top:0;padding:10px;border:1px solid #fff;border-radius:24px;background:rgba(255,255,255,.72);box-shadow:0 12px 30px rgba(66,94,74,.07);transition:transform .25s,box-shadow .25s}.image-wrap{height:300px;border-radius:17px;background:#e9eee8}.card-bottom{padding:14px 8px 7px}.name{font-weight:520}.price{color:#304a3e}@media(hover:hover){.card:hover{transform:translateY(-4px);box-shadow:0 18px 40px rgba(66,94,74,.15)}}@media(max-width:800px){.hero{display:block;min-height:0;padding:20px 0 34px}.hero-title{font-size:clamp(36px,6vw,48px)}.hero-art{height:350px;margin-top:20px}.featured{grid-template-columns:repeat(2,minmax(0,1fr));gap:14px}.image-wrap{height:220px}}@media(max-width:560px){.hero-title{font-size:34px}.hero-description{font-size:14px}.hero-art{height:290px;border-radius:24px}.float-note{width:145px;padding:14px}.image-wrap{height:170px}.card{padding:8px}.card-bottom{padding:10px 3px 4px}.name{font-size:13px}.price{font-size:13px}}
</style>
