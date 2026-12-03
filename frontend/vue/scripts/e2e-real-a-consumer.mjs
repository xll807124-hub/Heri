import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { randomInt, randomUUID } from 'node:crypto'
import { chromium } from 'playwright-core'

const backend = new URL('../../../backend/', import.meta.url).pathname.replace(/^\/(?:[A-Za-z]:)/, match => match.slice(1))
const origin = 'http://127.0.0.1:5173'
const phone = `1390000${randomInt(1000, 10000)}`
let userId = ''
let browser

function django(code) {
  return execFileSync('docker', ['compose', 'exec', '-T', 'app', 'python', 'manage.py', 'shell', '-c', code], { cwd: backend, encoding: 'utf8' }).trim()
}
async function api(path, token) {
  const response = await fetch(`${origin}/api/v1${path}`, { headers: token ? { Authorization: `Bearer ${token}` } : {} })
  return { status: response.status, body: response.status === 204 ? null : await response.json() }
}

try {
  assert.equal((await fetch(origin)).status, 200, 'Vite is not running')
  assert.equal(django(`from identity.models import PhoneIdentity; print(PhoneIdentity.objects.filter(normalized_phone='+86${phone}').exists())`).split('\n').at(-1), 'False', 'fixture phone already exists')
  browser = await chromium.launch({ executablePath: process.env.EDGE_PATH || 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe', headless: true, args: ['--no-sandbox'] })
  const page = await browser.newPage({ viewport: { width: 390, height: 844 } })
  await page.goto(origin)
  await page.getByRole('button', { name: '我的账户' }).click()
  await page.getByRole('button', { name: '验证码登录' }).click()
  await page.getByLabel('手机号').fill(phone)
  const codeResponse = page.waitForResponse(response => response.url().endsWith('/auth/phone/codes'))
  await page.getByRole('button', { name: '获取验证码' }).click()
  assert.equal((await codeResponse).status(), 202)
  const code = execFileSync('docker', ['compose', 'exec', '-T', 'app', 'python', 'manage.py', 'show_local_phone_code', phone], { cwd: backend, encoding: 'utf8' }).trim().split('\n').at(-1)
  assert.match(code, /^\d{6}$/)
  await page.getByLabel('验证码').fill(code)
  const loginResponse = page.waitForResponse(response => response.url().endsWith('/auth/phone/sessions'))
  await page.getByRole('button', { name: '登录并继续' }).click()
  const login = await loginResponse
  assert.equal(login.status(), 201)
  userId = (await login.json()).data.user.id
  await page.getByText('账户 ID').waitFor()
  const token = await page.evaluate(() => sessionStorage.getItem('consumer_token'))
  assert(token)
  const me = await api('/me', token)
  assert.equal(me.status, 200)
  userId = me.body.data.id
  const addressForm = page.locator('.shop-address-form')
  await addressForm.getByLabel('收件人').fill('受控测试用户')
  await addressForm.getByLabel('联系电话').fill(phone)
  await addressForm.getByLabel('地区代码').fill('110000')
  await addressForm.getByLabel('详细地址').fill(`测试地址 ${randomUUID()}`)
  const createResponse = page.waitForResponse(response => response.url().endsWith('/me/addresses') && response.request().method() === 'POST')
  await addressForm.getByRole('button', { name: '保存地址' }).click()
  assert.equal((await createResponse).status(), 201)
  await page.getByText('受控测试用户').first().waitFor()
  const addresses = await api('/me/addresses?page=1&page_size=20', token)
  assert.equal(addresses.status, 200)
  assert.equal(addresses.body.data.items.length, 1)
  await page.getByRole('button', { name: '编辑' }).click()
  await addressForm.getByLabel('详细地址').fill(`更新地址 ${randomUUID()}`)
  const patchResponse = page.waitForResponse(response => response.url().endsWith(`/me/addresses/${addresses.body.data.items[0].id}`) && response.request().method() === 'PATCH')
  await addressForm.getByRole('button', { name: '保存地址' }).click()
  assert.equal((await patchResponse).status(), 200)
  await addressForm.getByLabel('收件人').fill('第二地址')
  await addressForm.getByLabel('联系电话').fill(phone)
  await addressForm.getByLabel('地区代码').fill('110000')
  await addressForm.getByLabel('详细地址').fill(`第二地址 ${randomUUID()}`)
  const secondResponse = page.waitForResponse(response => response.url().endsWith('/me/addresses') && response.request().method() === 'POST')
  await addressForm.getByRole('button', { name: '保存地址' }).click()
  assert.equal((await secondResponse).status(), 201)
  const second = page.locator('.shop-address-item').filter({ hasText: '第二地址' })
  const defaultResponse = page.waitForResponse(response => response.url().includes('/default') && response.request().method() === 'PUT')
  await second.getByRole('button', { name: '设为默认' }).click()
  assert.equal((await defaultResponse).status(), 200)
  page.once('dialog', dialog => dialog.accept())
  const deleteResponse = page.waitForResponse(response => response.url().includes(`/me/addresses/${addresses.body.data.items[0].id}?version=`) && response.request().method() === 'DELETE')
  await page.locator('.shop-address-item').filter({ hasText: '受控测试用户' }).getByRole('button', { name: '删除' }).click()
  assert.equal((await deleteResponse).status(), 204)
  const finalAddresses = await api('/me/addresses?page=1&page_size=20', token)
  assert.equal(finalAddresses.body.data.items.length, 1)
  assert.equal(finalAddresses.body.data.items[0].recipient, '第二地址')
  assert.equal(finalAddresses.body.data.items[0].is_default, true)
  django(`from datetime import timedelta; from django.utils import timezone; from identity.models import PhoneCode; from identity.phone import secret_digest; PhoneCode.objects.filter(phone_hash=secret_digest('+86${phone}')).update(created_at=timezone.now()-timedelta(seconds=61))`)
  const passwordCard = page.locator('.shop-flow-card').filter({ has: page.getByRole('heading', { name: '设置或重置密码' }) })
  await passwordCard.getByLabel('本人登录手机号').fill(phone)
  const passwordCodeResponse = page.waitForResponse(response => response.url().endsWith('/auth/phone/codes'))
  await passwordCard.getByRole('button', { name: '获取设置密码验证码' }).click()
  assert.equal((await passwordCodeResponse).status(), 202)
  const passwordCode = execFileSync('docker', ['compose', 'exec', '-T', 'app', 'python', 'manage.py', 'show_local_phone_code', phone, '--purpose', 'SET_PASSWORD'], { cwd: backend, encoding: 'utf8' }).trim().split('\n').at(-1)
  assert.match(passwordCode, /^\d{6}$/)
  await passwordCard.getByLabel('短信验证码').fill(passwordCode)
  await passwordCard.getByLabel('新密码').fill('TestPassword123!')
  const setPasswordResponse = page.waitForResponse(response => response.url().endsWith('/me/password'))
  await passwordCard.getByRole('button', { name: '保存新密码' }).click()
  assert.equal((await setPasswordResponse).status(), 204)
  page.once('dialog', dialog => dialog.accept())
  const deletionResponse = page.waitForResponse(response => response.url().endsWith('/me/deletion-requests') && response.request().method() === 'POST')
  await page.getByRole('button', { name: '提交注销申请' }).click()
  assert.equal((await deletionResponse).status(), 202)
  await page.getByText('待处理事项核验中', { exact: false }).waitFor()
  const deletionRead = page.waitForResponse(response => /\/me\/deletion-requests\/\d+$/.test(response.url()))
  await page.getByRole('button', { name: '刷新申请状态' }).click()
  assert.equal((await deletionRead).status(), 200)
  await page.getByRole('button', { name: '退出登录' }).click()
  await page.getByRole('button', { name: '登录并继续' }).waitFor()
  assert.equal((await api('/me', token)).status, 401)
  await page.getByRole('button', { name: '密码登录' }).click()
  await page.getByLabel('手机号').fill(phone)
  await page.getByLabel('密码').fill('TestPassword123!')
  const passwordLoginResponse = page.waitForResponse(response => response.url().endsWith('/auth/phone/password-sessions'))
  await page.getByRole('button', { name: '登录并继续' }).click()
  assert.equal((await passwordLoginResponse).status(), 201)
  await page.getByText(`账户 ID ${userId}`).waitFor()
  await page.getByRole('button', { name: '退出登录' }).click()
  console.log('PASS real Edge + HTTP: phone code/password login, address CRUD/default, password setup, deletion request/read, revoke; no order or payment calls')
} finally {
  await browser?.close()
  if (userId) {
    django(`from django.contrib.auth import get_user_model; from identity.models import PhoneCode,IdentityRequest,PhoneIdentity,ConsumerSession,Address,DeletionRequest; from identity.phone import secret_digest; u=get_user_model().objects.get(pk=${Number(userId)}); p=PhoneIdentity.objects.get(user=u).normalized_phone; DeletionRequest.objects.filter(user=u).delete(); Address.objects.filter(user=u).delete(); ConsumerSession.objects.filter(user=u).delete(); PhoneIdentity.objects.filter(user=u).delete(); PhoneCode.objects.filter(phone_hash=secret_digest(p)).delete(); IdentityRequest.objects.filter(subject__in=[str(u.pk),secret_digest(p)]).delete(); u.delete(); print('fixture cleaned')`)
  }
}
