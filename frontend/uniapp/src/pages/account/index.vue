<script setup lang="ts">
import { ref } from 'vue'
import { onShow } from '@dcloudio/uni-app'
import { getAccountDeletion, getMe, hasConsumerSession, newRequestKey, requestAccountDeletion, type DeletionRequest, IdentityError } from '../../services/identity'

const phase = ref<'auth' | 'loading' | 'ready' | 'error'>('loading')
const request = ref<DeletionRequest | null>(null)
const reason = ref('')
const message = ref('')
const busy = ref(false)
let ownerId = ''
let pendingKey = ''
let pendingReason = ''
const statusLabels: Record<string, string> = { RECEIVED: '已受理', PENDING_OBLIGATIONS: '待处理事项核验中', COMPLETED: '已完成', REJECTED: '已拒绝' }
const reasonLabels: Record<string, string> = { OBLIGATION_CHECK_PENDING: '未结事项仍在核验' }

async function load() {
  if (!hasConsumerSession()) { phase.value = 'auth'; request.value = null; return }
  phase.value = 'loading'; message.value = ''
  try {
    const me = await getMe()
    ownerId = me.id
    const savedId = uni.getStorageSync(`slow_deletion_request_${ownerId}`) as string | undefined
    if (savedId) {
      try { request.value = await getAccountDeletion(savedId) }
      catch (error) {
        if (!(error instanceof IdentityError) || error.code !== 'NOT_FOUND') throw error
        uni.removeStorageSync(`slow_deletion_request_${ownerId}`)
        request.value = null
      }
    } else request.value = null
    phase.value = 'ready'
  } catch (error) {
    message.value = error instanceof Error ? error.message : '账号信息暂不可用'
    phase.value = error instanceof IdentityError && error.code === 'AUTH_REQUIRED' ? 'auth' : 'error'
  }
}
async function refresh() {
  if (busy.value || !request.value) return
  busy.value = true; message.value = ''
  try { request.value = await getAccountDeletion(request.value.id) }
  catch (error) { message.value = error instanceof Error ? error.message : '查询失败，请重试' }
  finally { busy.value = false }
}
async function submit() {
  if (busy.value || phase.value !== 'ready' || request.value) return
  const trimmed = reason.value.trim()
  if (trimmed.length > 500) { message.value = '申请原因不能超过 500 字'; return }
  const confirmation = await uni.showModal({ title: '确认提交注销申请', content: '提交申请不代表账号立即注销。未结订单、售后、票据等事项需先核验，相关记录按适用规则保留。', confirmText: '提交申请' })
  if (!confirmation.confirm) return
  if (trimmed !== pendingReason || !pendingKey) { pendingReason = trimmed; pendingKey = newRequestKey() }
  busy.value = true; message.value = ''
  try {
    request.value = await requestAccountDeletion(trimmed, pendingKey)
    uni.setStorageSync(`slow_deletion_request_${ownerId}`, request.value.id)
    pendingKey = ''; pendingReason = ''
    message.value = '申请已受理，请查看处理状态。'
  } catch (error) { message.value = error instanceof Error ? error.message : '申请结果未知，请勿重复提交' }
  finally { busy.value = false }
}
function openLogin() { uni.navigateTo({ url: '/pages/login/index' }) }
onShow(() => { void load() })
</script>

<template>
  <view class="page-shell account-page">
    <text class="eyebrow">ACCOUNT & PRIVACY</text>
    <view class="section-heading title">隐私与账号</view>
    <view v-if="phase === 'auth'" class="soft-card notice" role="status">登录后可查看账号申请状态<button class="retry" @click="openLogin">前往登录</button></view>
    <view v-else-if="phase === 'loading'" class="soft-card notice" role="status">正在读取账号信息…</view>
    <view v-else-if="phase === 'error'" class="soft-card notice" role="alert">{{ message }}<button class="retry" @click="load">重试</button></view>
    <view v-else class="soft-card panel">
      <view class="panel-title">账号注销申请</view>
      <view class="explanation">提交申请后，服务端会核验未结订单、售后与其他应履行事项。申请受理不代表注销完成；历史交易记录按适用规则处理。</view>
      <template v-if="request">
        <view class="status"><text>当前状态</text><strong>{{ statusLabels[request.status] || '处理中' }}</strong></view>
        <view v-if="request.blocking_reasons.length" class="explanation">待处理事项：{{ request.blocking_reasons.map(code => reasonLabels[code] || code).join('、') }}</view>
        <view class="explanation">下一步：{{ request.next_action }}</view>
        <button class="retry" :disabled="busy" @click="refresh">{{ busy ? '查询中…' : '刷新状态' }}</button>
      </template>
      <template v-else>
        <view class="field-label">申请原因（选填）</view>
        <textarea v-model="reason" class="reason" maxlength="500" placeholder="请简要说明，最多 500 字" aria-label="注销申请原因" />
        <button class="submit" :disabled="busy" @click="submit">{{ busy ? '提交中…' : '提交注销申请' }}</button>
      </template>
      <view v-if="message" class="feedback" role="status">{{ message }}</view>
    </view>
  </view>
</template>

<style scoped>
.account-page{max-width:900px}.title{margin:9px 0 28px}.panel{padding:28px}.panel-title{font-size:20px;font-weight:600;color:#282b27}.explanation{margin:12px 0;color:#657066;font-size:13px;line-height:1.8}.status{display:flex;justify-content:space-between;gap:18px;align-items:center;margin-top:24px;padding:16px;border-radius:12px;background:#e5eae2;color:#304a3e}.status strong{font-weight:650}.field-label{margin:24px 0 9px;color:#596e5d;font-size:12px;font-weight:600}.reason{box-sizing:border-box;width:100%;height:120px;padding:14px;border:1px solid #dedfd8;border-radius:12px;background:#fff;color:#282b27;font-size:14px}.submit{min-height:46px;margin:20px 0 0;padding:10px 22px;border-radius:99px;background:#304a3e;color:#fff;font-size:13px}.feedback{margin-top:16px;color:#755b49;font-size:12px;line-height:1.7}@media(max-width:560px){.panel{padding:20px}.submit{width:100%}}
</style>
