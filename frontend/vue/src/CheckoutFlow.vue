<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { newKey, request, RequestError } from './api'

type Line = { skuId: string; title: string; spec: string; quantity: number; seenPriceFen: number; imageUrl: string }
type Address = { id: string; recipient: string; phone: string; region_code: string; detail: string; is_default: boolean; version: number }
type DeletionRequest = { id: string; status: string; blocking_reasons: string[]; next_action: string; updated_at: string }
const props = defineProps<{ lines: Line[]; initialTab?: 'checkout' | 'account' | 'orders' }>()
const emit = defineEmits<{ back: []; login: [value: boolean] }>()
const tab = ref<'checkout' | 'account' | 'orders'>(props.initialTab || 'checkout')
const token = ref(sessionStorage.getItem('consumer_token') || '')
const phone = ref('')
const password = ref('')
const code = ref('')
const method = ref<'password' | 'code'>('password')
const busy = ref(false)
const message = ref('')
const addresses = ref<Address[]>([])
const accountId = ref('')
const accountLoading = ref(false)
const addressLoading = ref(false)
const addressError = ref('')
const addressPage = ref(1)
const addressHasNext = ref(false)
const selectedAddress = ref('')
const recipient = ref('')
const region = ref('110000')
const detail = ref('')
const addressPhone = ref('')
const editingAddress = ref<Address | null>(null)
const editResultUnknown = ref(false)
const setPasswordCode = ref('')
const newPassword = ref('')
const deletion = ref<DeletionRequest | null>(null)
const deletionReason = ref('')
const deletionRequested = ref(false)
let pendingWrite = { signature: '', key: '' }
const delivery = ref<'shipping' | 'pickup'>('shipping')
const step = ref(1)
const subtotal = computed(() => props.lines.reduce((sum, line) => sum + line.seenPriceFen * line.quantity, 0))
const money = (fen: number) => `¥${(fen / 100).toFixed(2)}`
const deletionStatus = computed(() => {
  if (!deletion.value) return ''
  return ({ RECEIVED: '已受理', PENDING_OBLIGATIONS: '待处理事项核验中', COMPLETED: '已完成', REJECTED: '已拒绝' } as Record<string, string>)[deletion.value.status] || '处理中'
})
const deletionReasons = computed(() => (deletion.value?.blocking_reasons || []).map(code => ({ OBLIGATION_CHECK_PENDING: '未结事项仍在核验' } as Record<string, string>)[code] || '有待处理事项'))
function idempotencyKey(signature: string) {
  if (pendingWrite.signature !== signature) pendingWrite = { signature, key: newKey() }
  return pendingWrite.key
}
function clearWrite() { pendingWrite = { signature: '', key: '' } }
function clearSession() {
  token.value = ''; accountId.value = ''; addresses.value = []; selectedAddress.value = ''
  sessionStorage.removeItem('consumer_token'); emit('login', false)
}

function errorText(error: unknown) {
  if (error instanceof RequestError) {
    if (error.status === 401) { if (token.value && error.code !== 'INVALID_CODE' && error.code !== 'INVALID_CREDENTIALS') clearSession(); return '身份验证失败或登录已失效，请重新登录。' }
    if (error.status === 403) return '没有访问此账户资源的权限。'
    if (error.status === 409) return '信息已变化，请刷新后核对。'
    if (error.status === 429) return '操作过于频繁，请稍后再试。'
    if (error.status === 0) return '网络中断，操作结果可能未知。请刷新核对后再重试。'
    return error.message
  }
  return '操作失败，请稍后重试。'
}
async function loadAccount() {
  if (!token.value) return
  const currentToken = token.value
  accountLoading.value = true
  try { const me = await request<{ id: string; status: string }>('/me', {}, currentToken); if (token.value === currentToken) accountId.value = me.id }
  catch (error) { if (token.value === currentToken) message.value = errorText(error) }
  finally { accountLoading.value = false }
}
async function loadAddresses(reset = true) {
  if (!token.value) return
  const currentToken = token.value
  addressLoading.value = true; addressError.value = ''
  try {
    const page = reset ? 1 : addressPage.value + 1
    const result = await request<{ items: Address[]; page: number; has_next: boolean }>(`/me/addresses?page=${page}&page_size=50`, {}, currentToken)
    if (token.value !== currentToken) return
    addresses.value = reset ? result.items : [...addresses.value, ...result.items]
    if (reset && editingAddress.value) { resetAddressForm(); message.value = '地址已刷新；如需修改，请重新选择编辑。' }
    addressPage.value = result.page; addressHasNext.value = result.has_next
    if (!addresses.value.some(item => item.id === selectedAddress.value)) selectedAddress.value = addresses.value.find(item => item.is_default)?.id || addresses.value[0]?.id || ''
  } catch (error) { if (token.value === currentToken) addressError.value = errorText(error) }
  finally { addressLoading.value = false }
}
async function sendCode() {
  if (busy.value || !/^1[3-9]\d{9}$/.test(phone.value)) { message.value = '请填写正确的手机号。'; return }
  busy.value = true; message.value = ''
  try {
    const body = { phone: phone.value, purpose: 'LOGIN' }
    await request('/auth/phone/codes', { method: 'POST', headers: { 'Idempotency-Key': idempotencyKey(JSON.stringify(body)) }, body: JSON.stringify(body) })
    clearWrite(); message.value = '验证码请求已受理；是否送达以短信服务结果为准。'
  } catch (error) { message.value = errorText(error) }
  finally { busy.value = false }
}
async function login() {
  if (busy.value || !/^1[3-9]\d{9}$/.test(phone.value)) { message.value = '请填写正确的手机号。'; return }
  busy.value = true; message.value = ''
  try {
    const path = method.value === 'password' ? '/auth/phone/password-sessions' : '/auth/phone/sessions'
    const body = method.value === 'password' ? { phone: phone.value, password: password.value } : { phone: phone.value, code: code.value }
    const result = await request<{ access_token: string }>(path, { method: 'POST', headers: { 'Idempotency-Key': idempotencyKey(`${path}:${JSON.stringify(body)}`) }, body: JSON.stringify(body) })
    clearWrite()
    token.value = result.access_token; sessionStorage.setItem('consumer_token', token.value); password.value = ''; code.value = ''; emit('login', true)
    message.value = '登录成功。'; await loadAccount(); await loadAddresses()
  } catch (error) { message.value = errorText(error) }
  finally { busy.value = false }
}
async function logout() {
  if (busy.value) return
  busy.value = true
  try { await request('/auth/phone/sessions/revoke', { method: 'POST' }, token.value) }
  catch (error) { message.value = errorText(error) }
  finally { clearSession(); busy.value = false }
}
function editAddress(address: Address) {
  editingAddress.value = address; recipient.value = address.recipient; addressPhone.value = address.phone.replace(/^\+86/, '')
  region.value = address.region_code; detail.value = address.detail; tab.value = 'account'; editResultUnknown.value = false; clearWrite()
}
function resetAddressForm() { editingAddress.value = null; recipient.value = ''; addressPhone.value = ''; region.value = '110000'; detail.value = ''; editResultUnknown.value = false; clearWrite() }
async function saveAddress() {
  if (busy.value || !token.value || editResultUnknown.value) return
  if (!/^1[3-9]\d{9}$/.test(addressPhone.value) || !/^\d{6}$/.test(region.value)) { message.value = '请填写 11 位手机号和 6 位地区编码。'; return }
  busy.value = true; message.value = ''
  try {
    const body = { recipient: recipient.value.trim(), phone: addressPhone.value, region_code: region.value, detail: detail.value.trim(), is_default: editingAddress.value?.is_default || !addresses.value.length }
    if (editingAddress.value) {
      await request(`/me/addresses/${encodeURIComponent(editingAddress.value.id)}`, { method: 'PATCH', body: JSON.stringify({ ...body, version: editingAddress.value.version }) }, token.value)
    } else {
      await request('/me/addresses', { method: 'POST', headers: { 'Idempotency-Key': idempotencyKey(`create:${JSON.stringify(body)}`) }, body: JSON.stringify(body) }, token.value)
    }
    resetAddressForm(); await loadAddresses(); message.value = '收货地址已保存。'
  } catch (error) { message.value = errorText(error); if (editingAddress.value && error instanceof RequestError && error.status === 0) { editResultUnknown.value = true; addressError.value = '编辑结果未知，请先刷新地址确认，避免重复覆盖。' } }
  finally { busy.value = false }
}
async function changeAddress(address: Address, action: 'default' | 'delete') {
  if (busy.value || !token.value) return
  if (action === 'delete' && !window.confirm('确定删除此收货地址？已有订单的地址快照不会改变。')) return
  busy.value = true; message.value = ''
  const key = idempotencyKey(`${action}:${address.id}:${address.version}`)
  try {
    if (action === 'default') await request(`/me/addresses/${encodeURIComponent(address.id)}/default`, { method: 'PUT', headers: { 'Idempotency-Key': key }, body: JSON.stringify({ version: address.version }) }, token.value)
    else await request(`/me/addresses/${encodeURIComponent(address.id)}?version=${address.version}`, { method: 'DELETE', headers: { 'Idempotency-Key': key } }, token.value)
    clearWrite(); await loadAddresses(); message.value = action === 'default' ? '默认地址已更新。' : '地址已删除。'
  } catch (error) { message.value = errorText(error); if (error instanceof RequestError && error.status === 409) await loadAddresses() }
  finally { busy.value = false }
}
async function sendPasswordCode() {
  if (busy.value || !token.value || !/^1[3-9]\d{9}$/.test(phone.value)) { message.value = '请先填写本人登录手机号。'; return }
  busy.value = true; message.value = ''
  const body = { phone: phone.value, purpose: 'SET_PASSWORD' }
  try { await request('/auth/phone/codes', { method: 'POST', headers: { 'Idempotency-Key': idempotencyKey(JSON.stringify(body)) }, body: JSON.stringify(body) }, token.value); clearWrite(); message.value = '密码验证码请求已受理；是否送达以短信服务结果为准。' }
  catch (error) { message.value = errorText(error) }
  finally { busy.value = false }
}
async function savePassword() {
  if (busy.value || !token.value || !/^\d{6}$/.test(setPasswordCode.value) || newPassword.value.length < 8) { message.value = '请输入 6 位验证码和至少 8 位新密码。'; return }
  busy.value = true; message.value = ''
  const body = { code: setPasswordCode.value, password: newPassword.value }
  try { await request('/me/password', { method: 'PUT', headers: { 'Idempotency-Key': idempotencyKey(`password:${JSON.stringify(body)}`) }, body: JSON.stringify(body) }, token.value); clearWrite(); setPasswordCode.value = ''; newPassword.value = ''; message.value = '密码已更新；其他会话已撤销。' }
  catch (error) { message.value = errorText(error) }
  finally { busy.value = false }
}
async function requestDeletion() {
  if (busy.value || !token.value || !window.confirm('确定提交账号注销申请？提交后仍需核对未结事项。')) return
  busy.value = true; message.value = ''
  const body = { reason: deletionReason.value.trim() }
  try { deletion.value = await request<DeletionRequest>('/me/deletion-requests', { method: 'POST', headers: { 'Idempotency-Key': idempotencyKey(`deletion:${JSON.stringify(body)}`) }, body: JSON.stringify(body) }, token.value); clearWrite(); deletionRequested.value = true; message.value = '注销申请已收到，正在核对未完成的订单和服务事项。' }
  catch (error) { message.value = errorText(error) }
  finally { busy.value = false }
}
async function refreshDeletion() {
  if (!deletion.value || !token.value || busy.value) return
  busy.value = true
  try { deletion.value = await request<DeletionRequest>(`/me/deletion-requests/${encodeURIComponent(deletion.value.id)}`, {}, token.value) }
  catch (error) { message.value = errorText(error) }
  finally { busy.value = false }
}
onMounted(() => { if (token.value) { void loadAccount(); void loadAddresses() } })
</script>

<template>
  <section class="shop-flow">
    <button class="shop-back" @click="emit('back')">← 返回购物袋</button>
    <div class="shop-flow-heading"><h1>{{ tab === 'orders' ? '我的订单' : tab === 'account' ? '我的账户' : '确认订单' }}</h1></div>
    <nav class="shop-flow-tabs" aria-label="购物流程"><button :class="{ active: tab === 'checkout' }" @click="tab = 'checkout'">结算</button><button :class="{ active: tab === 'account' }" @click="tab = 'account'">我的账户</button><button :class="{ active: tab === 'orders' }" @click="tab = 'orders'">我的订单</button></nav>
    <p v-if="message" class="shop-inline-notice" role="status">{{ message }}</p>
    <div v-if="!token" class="shop-flow-card shop-login-card"><div><span class="shop-kicker">MEMBER ACCESS</span><h2>登录后继续</h2></div><form @submit.prevent="login"><div class="shop-segment"><button type="button" :class="{ active: method === 'password' }" @click="method = 'password'">密码登录</button><button type="button" :class="{ active: method === 'code' }" @click="method = 'code'">验证码登录</button></div><label>手机号<input v-model="phone" type="tel" autocomplete="tel" inputmode="numeric" maxlength="11" required placeholder="请输入手机号"></label><label v-if="method === 'password'">密码<input v-model="password" type="password" autocomplete="current-password" minlength="8" required placeholder="至少 8 位"></label><label v-else>验证码<div class="shop-code-row"><input v-model="code" inputmode="numeric" maxlength="6" required placeholder="6 位验证码"><button type="button" :disabled="busy" @click="sendCode">获取验证码</button></div></label><button class="shop-primary" :disabled="busy" type="submit">{{ busy ? '正在处理…' : '登录并继续' }}</button></form></div>
    <template v-if="tab === 'account' && token">
      <div class="shop-flow-card"><div class="shop-flow-row"><div><span class="shop-kicker">ACCOUNT</span><h2>账户信息</h2><p v-if="accountLoading" role="status">正在核验账户…</p><p v-else-if="accountId">账户 ID {{ accountId }}</p></div><button class="shop-ghost" :disabled="busy" @click="logout">退出登录</button></div></div>
      <div class="shop-flow-card"><div class="shop-flow-row"><h2>我的收货地址</h2><button class="shop-ghost" :disabled="addressLoading" @click="loadAddresses()">刷新地址</button></div><p v-if="addressLoading && !addresses.length" role="status">正在加载地址…</p><p v-if="addressError" role="alert">{{ addressError }}</p><p v-if="!addressLoading && !addressError && !addresses.length">尚未保存地址。</p><div v-for="address in addresses" :key="address.id" class="shop-address-item"><strong>{{ address.recipient }} · {{ address.phone }}</strong><span>{{ address.region_code }} {{ address.detail }}</span><small v-if="address.is_default">默认地址</small><div class="shop-flow-row"><button class="shop-ghost" :disabled="busy" @click="editAddress(address)">编辑</button><button v-if="!address.is_default" class="shop-ghost" :disabled="busy" @click="changeAddress(address, 'default')">设为默认</button><button class="shop-ghost" :disabled="busy" @click="changeAddress(address, 'delete')">删除</button></div></div><button v-if="addressHasNext" class="shop-ghost" :disabled="addressLoading" @click="loadAddresses(false)">加载更多</button><form class="shop-address-form" @submit.prevent="saveAddress"><h3>{{ editingAddress ? '编辑地址' : '添加地址' }}</h3><div class="shop-form-grid"><label>收件人<input v-model="recipient" required maxlength="100"></label><label>联系电话<input v-model="addressPhone" required inputmode="tel" maxlength="11"></label><label>地区代码<input v-model="region" required maxlength="6" placeholder="如 110000"></label><label>详细地址<input v-model="detail" required maxlength="500"></label></div><button class="shop-primary" :disabled="busy || editResultUnknown">{{ busy ? '处理中…' : '保存地址' }}</button><button v-if="editingAddress" type="button" class="shop-ghost" :disabled="busy" @click="resetAddressForm">取消编辑</button></form></div>
      <div class="shop-flow-card"><h2>设置或重置密码</h2><p>需本人当前会话及短信验证码；设置后其他会话将失效。</p><form class="shop-address-form" @submit.prevent="savePassword"><div class="shop-form-grid"><label>本人登录手机号<input v-model="phone" type="tel" inputmode="numeric" maxlength="11" required></label><label>短信验证码<input v-model="setPasswordCode" inputmode="numeric" maxlength="6" required></label><label>新密码<input v-model="newPassword" type="password" autocomplete="new-password" minlength="8" maxlength="128" required></label></div><button type="button" class="shop-ghost" :disabled="busy" @click="sendPasswordCode">获取设置密码验证码</button><button class="shop-primary" :disabled="busy">保存新密码</button></form></div>
      <div class="shop-flow-card"><h2>账号注销申请</h2><p>提交申请不代表注销完成；有未结事项时会保留账号与交易记录。</p><template v-if="deletion"><p role="status">申请状态：{{ deletionStatus }}。{{ deletion.next_action }}</p><p v-if="deletionReasons.length">待处理事项：{{ deletionReasons.join('、') }}</p><button class="shop-ghost" :disabled="busy" @click="refreshDeletion">刷新申请状态</button></template><form v-else @submit.prevent="requestDeletion"><label>申请原因（选填）<input v-model="deletionReason" maxlength="500"></label><button class="shop-ghost" :disabled="busy || deletionRequested">提交注销申请</button></form></div>
    </template>
    <template v-if="tab === 'orders'"><div class="shop-flow-card shop-flow-empty"><span class="shop-kicker">ORDER HISTORY</span><h2>订单暂不可查询</h2><p>订单列表接口尚未交付；这里不显示虚构的历史订单。</p><button class="shop-ghost" @click="tab = 'checkout'">返回结算</button></div></template>
    <template v-if="tab === 'checkout'"><div class="shop-steps"><span :class="{ active: step === 1 }">01 联系与配送</span><span :class="{ active: step === 2 }">02 确认付款</span><span>03 完成</span></div><div class="shop-checkout-grid"><div><div v-if="step === 1" class="shop-flow-card"><span class="shop-kicker">DELIVERY</span><h2>选择收货方式</h2><div class="shop-choice-row"><label><input v-model="delivery" type="radio" value="shipping"> 快递配送</label><label><input v-model="delivery" type="radio" value="pickup"> 门店自提</label></div><template v-if="delivery === 'shipping'"><p>收货地址</p><label v-for="address in addresses" :key="address.id" class="shop-address-choice"><input v-model="selectedAddress" type="radio" :value="address.id"><span><strong>{{ address.recipient }} · {{ address.phone }}</strong><small>{{ address.region_code }} {{ address.detail }}</small></span></label><p v-if="!addresses.length">暂无收货地址</p><button class="shop-ghost" @click="tab = 'account'">管理收货地址 →</button></template><div v-else class="shop-flow-empty"><p>门店自提即将开放</p></div><button class="shop-primary" :disabled="!token || delivery !== 'shipping' || !selectedAddress" @click="step = 2">继续确认付款</button></div><div v-else class="shop-flow-card"><span class="shop-kicker">PAYMENT</span><h2>确认付款</h2><p>应付金额将在提交订单前确认</p><div class="shop-payment-method"><span>支付方式</span><strong>即将开放</strong></div><button class="shop-primary" disabled>提交订单并付款 · 即将开放</button><button class="shop-ghost" @click="step = 1">返回配送信息</button></div></div><aside class="shop-flow-card shop-order-summary"><span class="shop-kicker">ORDER SUMMARY</span><h2>购物清单</h2><div v-for="line in lines" :key="line.skuId" class="shop-summary-line"><span>{{ line.title }}<small>{{ line.spec }} · 数量 {{ line.quantity }}</small></span><strong>{{ money(line.seenPriceFen * line.quantity) }}</strong></div><div class="shop-summary-total"><span>商品展示价合计</span><strong>{{ money(subtotal) }}</strong></div><p>运费与优惠以结算结果为准</p></aside></div></template>
  </section>
</template>

