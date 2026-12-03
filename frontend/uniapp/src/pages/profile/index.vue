<script setup lang="ts">
import { computed, ref } from 'vue'
import { onShow } from '@dcloudio/uni-app'
import MainNav from '../../components/MainNav.vue'
import { getMe, hasConsumerSession, revokePhoneSession, IdentityError } from '../../services/identity'
import { getDemoOrders, money, type DemoOrder } from '../../services/demoShop'
const signedIn = ref(false)
const accountMessage = ref('')
const signingOut = ref(false)
const orders = ref<DemoOrder[]>([])
const filters = ['全部', '待付款', '待发货', '待收货', '已完成'] as const
const selectedFilter = ref<(typeof filters)[number]>('全部')
const selectedOrder = ref<DemoOrder | null>(null)
const visibleOrders = computed(() => selectedFilter.value === '全部' ? orders.value : orders.value.filter(order => order.status.includes(selectedFilter.value)))
const services = [
  { label: '收货地址', detail: '管理本人地址', key: 'addresses' },
  { label: '我的收藏', detail: '待收藏服务接入', key: 'favorites' },
  { label: '优惠券', detail: '待营销服务接入', key: 'coupons' },
  { label: '消息中心', detail: '待通知服务接入', key: 'messages' },
  { label: '发票服务', detail: '待开票服务接入', key: 'invoices' },
  { label: '品牌客服', detail: '待客服服务接入', key: 'support' },
] as const
onShow(() => { signedIn.value = hasConsumerSession(); orders.value = getDemoOrders(); accountMessage.value = ''; if (signedIn.value) void verifySession() })
async function verifySession() {
  try { await getMe(); signedIn.value = true }
  catch (error) { if (error instanceof IdentityError && error.code === 'AUTH_REQUIRED') signedIn.value = false; accountMessage.value = error instanceof Error ? error.message : '账号状态暂不可用' }
}
function openLogin() { uni.navigateTo({ url: '/pages/login/index' }) }
function openPasswordSetup() { if (signedIn.value) uni.navigateTo({ url: '/pages/login/index?mode=setup' }); else openLogin() }
function openAccount() { uni.navigateTo({ url: '/pages/account/index' }) }
function openAddresses() { uni.navigateTo({ url: '/pages/addresses/index' }) }
function openCart() { uni.reLaunch({ url: '/pages/cart/index' }) }
async function signOut() {
  if (signingOut.value) return
  signingOut.value = true; accountMessage.value = ''
  try { await revokePhoneSession(); signedIn.value = false }
  catch (error) { signedIn.value = false; accountMessage.value = error instanceof Error ? `${error.message}，本机已退出` : '退出结果未知，本机已退出' }
  finally { signingOut.value = false }
}
function openService(key: string, detail: string) {
  if (key === 'addresses') { openAddresses(); return }
  uni.showToast({ title: detail, icon: 'none' })
}
function showUnavailable(label: string) { uni.showToast({ title: `${label}待服务接入`, icon: 'none' }) }
function showAbout() { uni.showModal({ title: '关于栖禾', content: '如禾栖于静处，自然柔和。当前订单只保存在本机，仅供本地开发演示。', showCancel: false }) }
</script>
<template>
  <view class="page-shell">
    <view class="identity rise"><view class="avatar" aria-hidden="true">栖</view><view class="identity-copy"><text class="eyebrow">MY SPACE · HERI</text><view class="section-heading">{{ signedIn ? '我的账户' : '栖禾访客' }}</view><text class="sub">把喜欢的日常，慢慢收藏起来。</text></view><button class="identity-action" :disabled="signingOut" @click="signedIn ? signOut() : openLogin()">{{ signingOut ? '退出中…' : signedIn ? '退出登录' : '前往登录 ↗' }}</button></view>
    <view v-if="accountMessage" class="account-message" role="status">{{ accountMessage }}</view>
    <view class="profile-grid"><view class="primary-column">
      <view class="section-head"><view><text class="eyebrow">ORDER JOURNAL</text><view class="section-title">我的订单</view></view><text class="count">{{ orders.length }} 笔本机演示订单</text></view>
      <view class="order-tabs" role="group" aria-label="筛选演示订单"><button v-for="filter in filters" :key="filter" class="tab" :class="{ active: selectedFilter === filter }" @click="selectedFilter = filter; selectedOrder = null">{{ filter }}</button></view>
      <view v-if="!visibleOrders.length" class="soft-card empty" role="status"><view class="empty-title">{{ selectedFilter === '全部' ? '还没有演示订单' : `没有${selectedFilter}的演示订单` }}</view><text class="sub">购物车可生成本机演示订单，不会产生真实交易。</text><button class="browse" @click="openCart">去购物车 ↗</button></view>
      <view v-for="order in visibleOrders" :key="order.id" class="soft-card order"><view class="order-top"><text>{{ order.id }}</text><text>{{ order.status }}</text></view><view class="order-products">{{ order.lines.map(line => `${line.title} × ${line.quantity}`).join(' · ') }}</view><view class="order-bottom"><text>{{ order.createdAt }}</text><text>{{ money(order.totalFen) }}</text></view><button class="text-link" @click="selectedOrder = selectedOrder?.id === order.id ? null : order">{{ selectedOrder?.id === order.id ? '收起明细' : '查看明细 ↗' }}</button><view v-if="selectedOrder?.id === order.id" class="order-detail"><view v-for="line in order.lines" :key="line.skuId" class="detail-row"><text>{{ line.title }} · {{ line.spec }} × {{ line.quantity }}</text><text>{{ money(line.priceFen * line.quantity) }}</text></view><view class="detail-total"><text>演示合计</text><text>{{ money(order.totalFen) }}</text></view><text class="sub">此记录仅存于当前设备，未发起真实支付或配送。</text></view></view>
      <view class="section-head services-head"><view><text class="eyebrow">EVERYDAY</text><view class="section-title">常用服务</view></view></view>
      <view class="services"><button v-for="service in services" :key="service.key" class="service soft-card" @click="openService(service.key, service.detail)"><text class="service-mark">{{ service.label.slice(0, 1) }}</text><text class="service-name">{{ service.label }}</text><text class="service-detail">{{ service.detail }}</text></button></view>
    </view><view class="side-column"><view class="section-head"><view><text class="eyebrow">SETTINGS</text><view class="section-title">更多设置</view></view></view><view class="soft-card settings"><button @click="openAccount">隐私与账号 <text>→</text></button><button @click="openPasswordSetup">设置登录密码 <text>→</text></button><button @click="showAbout">关于栖禾 <text>→</text></button></view><view class="footnote">演示订单仅保存在当前设备，没有真实支付、发货或售后服务。</view></view></view>
    <MainNav current="profile" />
  </view>
</template>
<style scoped>
.identity{display:flex;align-items:center;gap:20px;padding:34px;margin:8px 0 37px;border:1px solid #dfe6dd;border-radius:28px;background:linear-gradient(125deg,#e9eee8,#f4f0e7 72%);box-shadow:0 20px 45px rgba(43,55,45,.045)}.avatar{display:flex;align-items:center;justify-content:center;flex:none;width:72px;height:72px;border-radius:23px;background:#fffdfa;color:#34574a;font-family:Georgia,"Songti SC",serif;font-size:30px}.identity-copy{flex:1;min-width:0}.identity-copy .section-heading{margin:8px 0;font-size:clamp(30px,4vw,43px)}.sub{display:block;color:#777e78;font-size:12px;line-height:1.7}.identity-action{flex:none;margin:0;padding:11px 21px;border-radius:99px;background:#34574a;color:#fffdfa;font-size:12px;box-shadow:0 10px 24px rgba(52,87,74,.13)}.profile-grid{display:grid;grid-template-columns:minmax(0,1fr) 265px;gap:35px}.section-head{display:flex;align-items:end;justify-content:space-between;gap:12px;margin-bottom:17px}.section-title{margin-top:8px;font-family:Georgia,"Songti SC",serif;font-size:28px;font-weight:400;letter-spacing:-.025em}.count{color:#777e78;font-size:11px}.order-tabs{display:flex;flex-wrap:wrap;gap:8px;margin-bottom:18px}.tab{min-height:40px;margin:0;padding:8px 15px;border:1px solid #e4e1d9;border-radius:99px;background:#fffdfa;color:#777e78;font-size:11px}.tab.active{border-color:#34574a;background:#34574a;color:#fffdfa}.empty{display:flex;flex-direction:column;align-items:center;padding:48px 20px;text-align:center}.empty-title{margin-bottom:7px;font-family:Georgia,"Songti SC",serif;font-size:20px}.browse{margin-top:21px;padding:10px 21px;border-radius:99px;background:#34574a;color:#fffdfa;font-size:12px}.order{margin-bottom:14px;padding:20px;animation:order-rise .45s ease both}.order-top,.order-bottom,.detail-row,.detail-total{display:flex;justify-content:space-between;gap:12px}.order-top{color:#34574a;font-size:11px}.order-products{margin:17px 0;color:#252b28;font-size:14px;line-height:1.7}.order-bottom{padding-top:13px;border-top:1px solid #e4e1d9;color:#777e78;font-size:11px}.text-link{margin:13px 0 0;padding:0;background:transparent;color:#34574a;font-size:12px}.order-detail{margin-top:15px;padding-top:14px;border-top:1px solid #e4e1d9}.detail-row{padding:7px 0;color:#777e78;font-size:12px}.detail-total{margin:9px 0;padding-top:11px;border-top:1px solid #e4e1d9;font-size:13px}.services-head{margin-top:38px}.services{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px}.service{display:flex;flex-direction:column;align-items:flex-start;min-height:120px;margin:0;padding:17px;text-align:left}.service-mark{display:flex;align-items:center;justify-content:center;width:30px;height:30px;border-radius:10px;background:#e8eee8;color:#34574a;font-family:Georgia,"Songti SC",serif;font-size:15px}.service-name{margin-top:12px;color:#252b28;font-size:13px;font-weight:600}.service-detail{margin-top:4px;color:#777e78;font-size:10px;line-height:1.5}.settings{padding:3px 16px}.settings button{display:flex;justify-content:space-between;width:100%;min-height:51px;margin:0;padding:15px 0;border-bottom:1px solid #e4e1d9;background:transparent;color:#252b28;text-align:left;font-size:12px}.settings button:last-child{border-bottom:0}.settings button text{color:#a77f60}.footnote{margin-top:18px;color:#777e78;font-size:11px;line-height:1.7}@keyframes order-rise{from{opacity:0;transform:translateY(9px)}to{opacity:1;transform:none}}@media(hover:hover){.service:hover{box-shadow:0 18px 38px rgba(43,55,45,.08)}}
@media(max-width:700px){.identity{flex-wrap:wrap;gap:14px;padding:22px 20px}.avatar{width:58px;height:58px;font-size:25px}.identity-copy{min-width:calc(100% - 76px)}.identity-copy .section-heading{font-size:30px}.identity-action{margin-left:72px}.profile-grid{display:block}.side-column{margin-top:34px}.services{grid-template-columns:repeat(2,minmax(0,1fr))}.section-title{font-size:25px}}
/* Match the Vue storefront's warm paper, sage surfaces and responsive card language. */
.identity{margin:8px 0 34px;padding:30px;border:1px solid #dce6dd;border-radius:26px;background:linear-gradient(120deg,#e1ebe1,#f4f1e8 76%);box-shadow:0 16px 40px rgba(48,74,62,.06)}.avatar{border-radius:17px;color:#304a3e;font-family:inherit;font-size:25px;font-weight:650}.identity-copy .section-heading{font-size:clamp(27px,3vw,36px)}.identity-action,.browse{min-height:44px;background:#304a3e}.profile-grid{grid-template-columns:minmax(0,1fr) 290px;gap:28px}.section-title{font-family:inherit;font-size:25px;font-weight:560}.tab{border-radius:11px}.tab.active{border-color:#596e5d;background:#e5eae2;color:#304a3e;font-weight:650}.empty-title{font-family:inherit;font-size:19px;font-weight:550}.order{border-radius:18px}.services{gap:12px}.service{border-radius:17px}.service-mark{background:#e5eae2;color:#304a3e;font-family:inherit;font-weight:650}.service-name{color:#282b27}.settings{border-radius:18px}@media(max-width:900px){.profile-grid{grid-template-columns:1fr}.services{grid-template-columns:repeat(3,minmax(0,1fr))}}@media(max-width:560px){.identity{flex-wrap:wrap;gap:14px;padding:20px}.avatar{width:56px;height:56px}.identity-copy .section-heading{font-size:27px}.identity-action{width:100%}.services{grid-template-columns:repeat(2,minmax(0,1fr))}.service{min-height:116px}.section-head{align-items:start;flex-wrap:wrap}.order-tabs{flex-wrap:nowrap;overflow-x:auto;padding-bottom:5px}.tab{flex:none}}
@media(max-width:560px){.identity{display:grid;grid-template-columns:56px minmax(0,1fr);gap:14px}.identity-action{grid-column:1/-1;box-sizing:border-box;width:100%;min-width:0;margin-left:0}}
.account-message{margin:-18px 0 24px;padding:12px 16px;border-radius:12px;background:#f5eee7;color:#755b49;font-size:12px}
</style>
