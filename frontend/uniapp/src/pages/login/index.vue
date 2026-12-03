<script setup lang="ts">
import { computed, onUnmounted, ref } from 'vue'
import { onLoad } from '@dcloudio/uni-app'
import { hasConsumerSession, loginLocalDemo, loginPhone, newRequestKey, requestPhoneCode, setPhonePassword } from '../../services/identity'

const phone = ref('')
const code = ref('')
const password = ref('')
const method = ref<'code' | 'password' | 'setup'>('code')
const busy = ref(false)
const message = ref('')
const countdown = ref(0)
let timer: ReturnType<typeof setInterval> | undefined
let pendingKey = ''
let pendingSignature = ''
const validPhone = computed(() => /^1[3-9]\d{9}$/.test(phone.value.trim()))
const canSubmit = computed(() => validPhone.value && (method.value === 'password' ? password.value.length >= 8 : /^\d{6}$/.test(code.value)) && (method.value !== 'setup' || password.value.length >= 8))
onLoad((query) => { if (query?.mode === 'setup' && hasConsumerSession()) method.value = 'setup' })
onUnmounted(() => { if (timer) clearInterval(timer) })
function changeMethod(next: 'code' | 'password') { if (busy.value) return; method.value = next; message.value = ''; pendingKey = ''; pendingSignature = '' }
async function sendCode() {
  if (busy.value || countdown.value || !validPhone.value) return
  const signature = `send:${method.value}:${phone.value.trim()}`
  if (signature !== pendingSignature) { pendingKey = newRequestKey(); pendingSignature = signature }
  busy.value = true; message.value = ''
  try {
    const result = await requestPhoneCode(phone.value.trim(), method.value === 'setup' ? 'SET_PASSWORD' : 'LOGIN', pendingKey)
    pendingKey = ''; pendingSignature = ''
    countdown.value = result.retry_after_seconds
    if (timer) clearInterval(timer)
    timer = setInterval(() => { countdown.value = Math.max(0, countdown.value - 1); if (!countdown.value && timer) clearInterval(timer) }, 1000)
    message.value = import.meta.env.DEV ? '请求已受理；本地环境不会发送真实短信，请使用受控测试验证码。' : '验证码请求已受理，送达状态以短信服务为准。'
  } catch (error) { message.value = error instanceof Error ? error.message : '请求失败，请重试' }
  finally { busy.value = false }
}
async function submitLogin() {
  if (busy.value || !canSubmit.value) return
  const signature = JSON.stringify([method.value, phone.value.trim(), method.value === 'password' ? password.value : code.value, method.value === 'setup' ? password.value : ''])
  if (signature !== pendingSignature) { pendingKey = newRequestKey(); pendingSignature = signature }
  busy.value = true; message.value = ''
  try {
    if (method.value === 'setup') { await setPhonePassword(code.value, password.value, pendingKey); message.value = '密码已设置'; pendingKey = ''; pendingSignature = '' }
    else { await loginPhone(phone.value.trim(), method.value === 'password' ? password.value : code.value, method.value, pendingKey); pendingKey = ''; pendingSignature = ''; returnToProfile() }
  } catch (error) { message.value = error instanceof Error ? error.message : '操作失败，请重试' }
  finally { busy.value = false }
}
const demoBusy = ref(false)
const demoMessage = ref('')
const showLocalDemo = import.meta.env.DEV
function returnToProfile() {
  if (getCurrentPages().length > 1) uni.navigateBack({ delta: 1, fail: () => uni.reLaunch({ url: '/pages/profile/index' }) })
  else uni.reLaunch({ url: '/pages/profile/index' })
}
async function enterLocalDemo() {
  if (demoBusy.value) return
  demoBusy.value = true
  demoMessage.value = ''
  try {
    await loginLocalDemo()
    returnToProfile()
  } catch (error) {
    demoMessage.value = error instanceof Error ? error.message : '本地演示登录失败'
  } finally {
    demoBusy.value = false
  }
}
</script>

<template>
  <view class="login-page">
    <view class="brand rise">
      <view class="brand-mark" aria-hidden="true"><view class="mark-leaf leaf-one" /><view class="mark-leaf leaf-two" /><view class="mark-stem" /></view>
      <text class="eyebrow">HERI</text>
      <view class="headline">欢迎来到栖禾</view>
    </view>
    <view class="action-area rise">
      <view v-if="method !== 'setup'" class="method-tabs" role="group" aria-label="登录方式"><button :class="{ selected: method === 'code' }" @click="changeMethod('code')">验证码登录</button><button :class="{ selected: method === 'password' }" @click="changeMethod('password')">密码登录</button></view>
      <view v-else class="setup-title">设置登录密码</view>
      <view class="field"><text class="field-label">手机号</text><input v-model="phone" type="number" maxlength="11" placeholder="请输入手机号" aria-label="手机号" /></view>
      <view v-if="method !== 'password'" class="field"><text class="field-label">验证码</text><input v-model="code" type="number" maxlength="6" placeholder="请输入短信验证码" aria-label="短信验证码" /></view>
      <view v-if="method !== 'code'" class="field"><text class="field-label">密码</text><input v-model="password" password maxlength="128" placeholder="至少 8 位密码" aria-label="密码" /></view>
      <button v-if="method !== 'password'" class="code-button" :disabled="busy || !validPhone || countdown > 0" @click="sendCode">{{ countdown ? `${countdown} 秒后重试` : '获取验证码' }}</button>
      <button class="login-button" :disabled="busy || !canSubmit" @click="submitLogin">{{ busy ? '处理中…' : method === 'setup' ? '设置密码' : '手机登录' }}</button>
      <text v-if="message" class="availability" role="status">{{ message }}</text>
      <button v-if="showLocalDemo" class="demo-button" :disabled="demoBusy" @click="enterLocalDemo">{{ demoBusy ? '登录中…' : '进入本地演示账号' }}</button>
      <text v-if="showLocalDemo" class="availability">本地演示身份与手机号账户独立；正式短信送达仍待服务接入。</text>
      <text v-if="demoMessage" class="availability" role="alert">{{ demoMessage }}</text>
    </view>
  </view>
</template>

<style scoped>
.login-page{position:relative;box-sizing:border-box;display:grid;grid-template-columns:minmax(0,1fr) minmax(0,440px);align-items:center;gap:8%;min-height:calc(100vh - 44px);max-width:1100px;margin:0 auto;padding:40px clamp(24px,5vw,60px) calc(45px + env(safe-area-inset-bottom));background:#f6f4ef}.brand{display:flex;flex-direction:column;align-items:flex-start;justify-content:center;min-height:440px;text-align:left}.brand-mark{position:relative;width:112px;height:112px;margin-bottom:40px;border:1px solid #e4e1d9;border-radius:32px;background:linear-gradient(145deg,#e6ede5,#f0e9dd);box-shadow:0 20px 40px rgba(43,55,45,.06);animation:mark-float 7s ease-in-out infinite}.mark-leaf{position:absolute;width:28px;height:43px;border-radius:100% 0 100% 0;background:#34574a}.leaf-one{left:35px;top:24px;transform:rotate(-38deg)}.leaf-two{left:56px;top:32px;transform:rotate(46deg);background:#93ad9d}.mark-stem{position:absolute;left:53px;top:48px;width:3px;height:36px;background:#34574a;transform:rotate(10deg)}.headline{margin-top:12px;color:#252b28;font-family:Georgia,"Songti SC",serif;font-size:clamp(35px,5vw,56px);font-weight:400;line-height:1.35}.action-area{box-sizing:border-box;padding:35px;background:#fffdfa;border:1px solid #e4e1d9;border-radius:24px;box-shadow:0 24px 55px rgba(43,55,45,.06);text-align:left}.field{margin-bottom:17px}.field-label{display:block;margin-bottom:9px;color:#34574a;font-size:12px;font-weight:600}.field input{box-sizing:border-box;width:100%;height:51px;padding:0 16px;border:1px solid #e4e1d9;border-radius:13px;background:#f9f8f4;color:#252b28;font-size:14px}.code-button{margin:0 0 18px;padding:5px 0;background:transparent;color:#34574a;text-align:left;font-size:12px}.login-button{width:100%;height:52px;margin:0;border-radius:99px;background:#34574a;color:#fffdfa;font-size:14px;font-weight:600;line-height:52px}.login-button[disabled]{background:#9caea2;color:#fffdfa;opacity:1}.availability{display:block;margin-top:13px;color:#777e78;font-size:11px;line-height:1.6;text-align:center}.demo-button{width:100%;height:48px;margin-top:22px;border:1px solid #e4e1d9;border-radius:99px;background:#fffdfa;color:#34574a;font-size:13px;line-height:48px}@keyframes mark-float{50%{transform:translateY(-7px)}}@media(max-width:700px){.login-page{display:flex;flex-direction:column;gap:18px;min-height:calc(100vh - 44px);padding:22px 20px calc(30px + env(safe-area-inset-bottom))}.brand{align-items:center;min-height:0;padding:34px 0 15px;text-align:center}.brand-mark{width:86px;height:86px;margin-bottom:21px;transform:scale(.78)}.headline{font-size:35px}.action-area{width:100%;padding:24px 20px}}
.method-tabs{display:flex;gap:8px;margin-bottom:22px;padding:4px;border-radius:12px;background:#eef1eb}.method-tabs button{flex:1;margin:0;padding:9px 4px;border-radius:9px;background:transparent;color:#5d6b60;font-size:13px}.method-tabs button.selected{background:#fffefa;color:#304a3e;font-weight:650;box-shadow:0 3px 10px rgba(48,74,62,.08)}.setup-title{margin-bottom:22px;font-size:20px;font-weight:600;color:#304a3e}
/* Match the Vue storefront's warm paper, sage surfaces and responsive card language. */
.login-page{max-width:1100px;gap:7%;background:#f8f7f3}.brand-mark{border-radius:24px;background:linear-gradient(140deg,#d9e4d9,#b6c8b8)}.headline{font-family:inherit;font-size:clamp(36px,4vw,52px);font-weight:560;letter-spacing:-.045em}.action-area{border:1px solid #fff;border-radius:26px;background:rgba(255,254,250,.9);box-shadow:0 20px 48px rgba(48,74,62,.09)}.field-label{color:#596e5d}.field input{border-color:#dedfd8;border-radius:12px;background:#fff}.login-button{background:#304a3e}.login-button[disabled]{background:#a8b6a9}.demo-button{border-color:#dedfd8;border-radius:12px;background:#e5eae2;color:#304a3e;font-weight:600}@media(max-width:700px){.login-page{padding:26px 18px 45px}.brand{align-items:flex-start;padding:20px 0 0;text-align:left}.brand-mark{display:none}.headline{font-size:32px}.action-area{padding:23px}}
</style>
