<script setup lang="ts">
import { ref } from 'vue'
import { onShow } from '@dcloudio/uni-app'
import { getAddresses, hasConsumerSession, saveAddress, setDefaultAddress, deleteAddress, type Address, type AddressInput, IdentityError } from '../../services/identity'

const items = ref<Address[]>([])
const phase = ref<'auth' | 'loading' | 'ready' | 'error'>('auth')
const message = ref('')
const nextPage = ref(1)
const hasNext = ref(false)
let requestVersion = 0
const editing = ref<Address | null>(null)
const formOpen = ref(false)
const form = ref<AddressInput>({ recipient: '', phone: '', region_code: '', detail: '', is_default: false })
const busy = ref(false)
const operationMessage = ref('')
let pendingKey = ''
let pendingSignature = ''
function newKey() { return `addr-${Date.now()}-${Math.random().toString(36).slice(2)}` }
function openForm(item?: Address) {
  editing.value = item || null
  form.value = item ? { recipient: item.recipient, phone: item.phone.replace(/^\+86/, ''), region_code: item.region_code, detail: item.detail, is_default: item.is_default } : { recipient: '', phone: '', region_code: '', detail: '', is_default: false }
  formOpen.value = true; operationMessage.value = ''; pendingKey = ''; pendingSignature = ''
}
function closeForm() { if (!busy.value) formOpen.value = false }
function changeDefault(event: Event) { form.value.is_default = !!(event as Event & { detail: { value: boolean } }).detail.value }
async function submitForm() {
  if (busy.value) return
  const input = { ...form.value, recipient: form.value.recipient.trim(), detail: form.value.detail.trim(), phone: form.value.phone.trim(), region_code: form.value.region_code.trim() }
  if (!input.recipient || !/^1\d{10}$/.test(input.phone) || !/^\d{6}$/.test(input.region_code) || !input.detail) { operationMessage.value = '请填写姓名、11 位手机号、6 位地区编码和详细地址'; return }
  const signature = JSON.stringify({ input, id: editing.value?.id, version: editing.value?.version })
  if (signature !== pendingSignature) { pendingKey = newKey(); pendingSignature = signature }
  busy.value = true; operationMessage.value = ''
  try { await saveAddress(input, editing.value?.id, editing.value?.version, pendingKey); formOpen.value = false; pendingKey = ''; pendingSignature = ''; await load() }
  catch (error) { operationMessage.value = error instanceof Error ? error.message : '保存结果未知，请刷新确认'; if (error instanceof IdentityError && error.code === 'VERSION_CONFLICT') await load() }
  finally { busy.value = false }
}
async function act(item: Address, action: 'default' | 'delete') {
  if (busy.value) return
  if (action === 'delete') {
    const confirmation = await uni.showModal({ title: '删除收货地址', content: '删除后不会改变已有订单的地址快照。', confirmText: '删除' })
    if (!confirmation.confirm) return
  }
  const signature = `${action}:${item.id}:${item.version}`
  if (signature !== pendingSignature) { pendingKey = newKey(); pendingSignature = signature }
  busy.value = true; operationMessage.value = ''
  try {
    if (action === 'default') await setDefaultAddress(item.id, item.version, pendingKey)
    else await deleteAddress(item.id, item.version, pendingKey)
    pendingSignature = ''; pendingKey = ''; await load()
  } catch (error) { operationMessage.value = error instanceof Error ? error.message : '操作结果未知，请刷新确认'; if (error instanceof IdentityError && error.code === 'VERSION_CONFLICT') await load() }
  finally { busy.value = false }
}

async function load(reset = true) {
  const version = ++requestVersion
  if (!hasConsumerSession()) { phase.value = 'auth'; items.value = []; return }
  if (reset) { items.value = []; nextPage.value = 1 }
  phase.value = 'loading'
  try {
    const result = await getAddresses(nextPage.value)
    if (version !== requestVersion) return
    items.value = reset ? result.items : [...items.value, ...result.items]
    nextPage.value = result.page + 1
    hasNext.value = result.has_next
    phase.value = 'ready'
  } catch (error) {
    if (version !== requestVersion) return
    message.value = error instanceof Error ? error.message : '加载失败'
    phase.value = error instanceof IdentityError && error.code === 'AUTH_REQUIRED' ? 'auth' : 'error'
  }
}
function openLogin() { uni.navigateTo({ url: '/pages/login/index' }) }
onShow(() => { void load() })
</script>

<template>
  <view class="page-shell">
    <view class="eyebrow">MY ACCOUNT</view><view class="section-heading title">收货地址</view>
    <view v-if="phase === 'auth'" class="soft-card notice" role="status">{{ message || '登录后可管理收货地址' }}<button class="retry" @click="openLogin">前往登录</button></view>
    <view v-else-if="phase === 'loading' && !items.length" class="soft-card notice" role="status">正在加载地址…</view>
    <view v-else-if="phase === 'error' && !items.length" class="soft-card notice" role="status">{{ message }}<button class="retry" @click="load()">重试</button></view>
    <view v-else>
      <view v-if="!items.length" class="soft-card notice" role="status">暂无收货地址</view>
      <button class="retry" :disabled="busy" @click="openForm()">新增地址</button>
      <view v-for="item in items" :key="item.id" class="soft-card address">
        <view class="person">{{ item.recipient }} <text class="phone">{{ item.phone }}</text><text v-if="item.is_default" class="badge">默认</text></view>
        <view class="detail">{{ item.region_code }} {{ item.detail }}</view>
        <view class="actions"><button class="retry" :disabled="busy" @click="openForm(item)">编辑</button><button v-if="!item.is_default" class="retry" :disabled="busy" @click="act(item, 'default')">设为默认</button><button class="retry" :disabled="busy" @click="act(item, 'delete')">删除</button></view>
      </view>
      <view v-if="phase === 'error'" class="notice" role="status">{{ message }}<button class="retry" @click="load(false)">重试</button></view>
      <button v-else-if="hasNext" class="retry" :disabled="phase === 'loading'" @click="load(false)">{{ phase === 'loading' ? '加载中…' : '加载更多' }}</button>
    </view>
    <view v-if="operationMessage" class="notice" role="status">{{ operationMessage }}<button class="retry" :disabled="busy" @click="load()">刷新确认</button></view>
    <view v-if="formOpen" class="soft-card address form" role="group" aria-label="地址编辑">
      <view class="person">{{ editing ? '编辑地址' : '新增地址' }}</view>
      <input v-model="form.recipient" class="field" maxlength="40" placeholder="收件人" aria-label="收件人" />
      <input v-model="form.phone" class="field" type="number" maxlength="11" placeholder="手机号" aria-label="手机号" />
      <input v-model="form.region_code" class="field" type="number" maxlength="6" placeholder="6 位地区编码" aria-label="地区编码" />
      <textarea v-model="form.detail" class="field detail-field" maxlength="200" placeholder="详细地址" aria-label="详细地址" />
      <label class="default-row"><switch :checked="form.is_default" @change="changeDefault" /> 设为默认地址</label>
      <view class="actions"><button class="retry" :disabled="busy" @click="closeForm">取消</button><button class="retry" :disabled="busy" @click="submitForm">{{ busy ? '保存中…' : '保存' }}</button></view>
    </view>
    <view class="hint">地址归属、默认状态与修改结果以服务端为准；网络中断后请刷新确认。</view>
  </view>
</template>

<style scoped>
.title{margin:11px 0 28px}.address{position:relative;margin-bottom:14px;padding:22px;animation:address-rise .4s ease both}.person{display:flex;align-items:center;flex-wrap:wrap;gap:8px;color:#252b28;font-size:16px;font-weight:600}.phone{color:#777e78;font-size:12px;font-weight:400}.badge{padding:4px 9px;border-radius:99px;background:#e8eee8;color:#34574a;font-size:10px}.detail{margin-top:13px;color:#777e78;font-size:13px;line-height:1.7;overflow-wrap:anywhere}.actions{display:flex;flex-wrap:wrap;gap:8px;margin-top:16px;padding-top:13px;border-top:1px solid #e4e1d9}.actions .retry{margin:0}.retry{padding:9px 19px;color:#34574a}.hint{margin-top:25px;color:#777e78;text-align:center;font-size:11px;line-height:1.7}.field{box-sizing:border-box;width:100%;min-height:46px;margin-top:13px;padding:10px 14px;border:1px solid #e4e1d9;border-radius:12px;background:#f9f8f4;color:#252b28}.detail-field{height:100px}.default-row{display:flex;align-items:center;gap:9px;margin-top:17px;color:#34574a;font-size:13px}.form{margin-top:20px;padding:25px;border-color:#ccd9ce;box-shadow:0 20px 45px rgba(43,55,45,.08)}@keyframes address-rise{from{opacity:0;transform:translateY(10px)}to{opacity:1;transform:none}}
/* Match the Vue storefront's warm paper, sage surfaces and responsive card language. */
.page-shell{max-width:940px}.title{margin:8px 0 28px}.address{border-radius:18px}.person{color:#282b27}.phone{color:#697169}.badge{background:#e5eae2;color:#304a3e}.detail{color:#697169}.actions{border-color:#dedfd8}.retry{border-radius:11px;color:#304a3e}.field{border-color:#dedfd8;border-radius:11px;background:#fff}.form{border-color:#d5e0d5}.form .actions .retry:last-child{border-color:#304a3e;background:#304a3e;color:#fff}@media(max-width:560px){.address{padding:18px}.actions{gap:6px}.actions .retry{padding:8px 12px}.form{padding:18px}}
</style>
