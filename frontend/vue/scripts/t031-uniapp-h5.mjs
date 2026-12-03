import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { chromium } from 'playwright-core'

const browser = await chromium.launch({ executablePath: process.env.EDGE_PATH || 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe', headless: true, args: ['--no-sandbox'] })
const page = await browser.newPage({ viewport: { width: 390, height: 844 } })
const desktop = await browser.newPage({ viewport: { width: 1280, height: 800 } })
const phone = `139${String(Date.now() % 100000000).padStart(8, '0')}`
const host = process.env.T031_UNIAPP_URL || 'http://127.0.0.1:5176'

function localCode() {
  const code = `from identity.models import PhoneCode; from identity.phone import local_code,secret_digest; p=PhoneCode.objects.filter(phone_hash=secret_digest('+86${phone}'),purpose='LOGIN').latest('id'); print(local_code(p.challenge_id))`
  return execFileSync('docker', ['compose', 'exec', '-T', 'app', 'python', 'manage.py', 'shell', '-c', code],
    { cwd: '../../backend', encoding: 'utf8' }).trim().split(/\s+/).at(-1)
}

try {
  await desktop.goto(`${host}/#/pages/login/index`)
  await desktop.getByText('手机登录', { exact: true }).waitFor()
  assert(await desktop.getByText('手机登录', { exact: true }).getAttribute('disabled') !== null)
  assert(await desktop.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth))
  await desktop.locator('uni-input[aria-label="手机号"] input').fill(phone)
  await desktop.route('**/api/v1/auth/phone/codes', route => route.fulfill({ status: 429, contentType: 'application/json', body: JSON.stringify({ code: 'RATE_LIMITED', message: 'limit' }) }))
  await desktop.getByText('获取验证码', { exact: true }).click()
  await desktop.getByText('操作过于频繁，请稍后重试', { exact: true }).waitFor()
  await page.goto(`${host}/#/pages/login/index`)
  const submit = page.getByText('手机登录', { exact: true })
  await submit.waitFor()
  assert(await submit.getAttribute('disabled') !== null)
  await page.locator('uni-input[aria-label="手机号"] input').fill(phone)
  await page.getByText('获取验证码', { exact: true }).click()
  await page.getByText('请求已受理', { exact: false }).waitFor()
  await page.locator('uni-input[aria-label="短信验证码"] input').fill('000000')
  await submit.click()
  await page.getByText('验证码错误或已失效', { exact: false }).waitFor()
  await page.locator('uni-input[aria-label="短信验证码"] input').fill(localCode())
  const me = page.waitForResponse(response => response.url().includes('/api/v1/me') && response.status() === 200)
  await submit.click()
  await me
  await page.getByText('我的', { exact: true }).first().waitFor()
  const setup = `from identity.models import PhoneIdentity; from django.contrib.auth.hashers import make_password; PhoneIdentity.objects.filter(normalized_phone='+86${phone}').update(password_hash=make_password('t031-local-password'))`
  execFileSync('docker', ['compose', 'exec', '-T', 'app', 'python', 'manage.py', 'shell', '-c', setup],
    { cwd: '../../backend', encoding: 'utf8' })
  await page.goto(`${host}/#/pages/login/index`)
  await page.getByText('密码登录', { exact: true }).click()
  await page.locator('uni-input[aria-label="手机号"] input').fill(phone)
  await page.locator('uni-input[aria-label="密码"] input').fill('t031-local-password')
  const passwordMe = page.waitForResponse(response => response.url().includes('/api/v1/me') && response.status() === 200)
  await page.getByText('手机登录', { exact: true }).click()
  await passwordMe
  await page.route('**/api/v1/me/addresses*', route => route.fulfill({ status: 403, contentType: 'application/json', body: JSON.stringify({ code: 'PERMISSION_DENIED', message: 'denied' }) }))
  await page.locator('uni-button.service').filter({ hasText: '收货地址' }).click()
  await page.getByText('无权操作地址', { exact: false }).waitFor()
  await page.unroute('**/api/v1/me/addresses*')
  await page.getByText('重试', { exact: true }).click()
  await page.getByText('暂无收货地址', { exact: true }).waitFor()
  await page.getByText('新增地址', { exact: true }).click()
  await page.locator('uni-input[aria-label="收件人"] input').fill('T031测试')
  await page.locator('uni-input[aria-label="手机号"] input').fill(phone)
  await page.locator('uni-input[aria-label="地区编码"] input').fill('110000')
  await page.locator('uni-textarea[aria-label="详细地址"] textarea').fill('T031 本地验收地址')
  const created = page.waitForResponse(response => response.url().includes('/api/v1/me/addresses') && response.request().method() === 'POST')
  await page.getByText('保存', { exact: true }).click()
  assert.equal((await created).status(), 201)
  await page.getByText('T031 本地验收地址', { exact: false }).waitFor()
  await page.getByText('编辑', { exact: true }).click()
  await page.locator('uni-textarea[aria-label="详细地址"] textarea').fill('T031 更新后的地址')
  await page.route('**/api/v1/me/addresses/*', route => route.fulfill({ status: 409, contentType: 'application/json', body: JSON.stringify({ code: 'VERSION_CONFLICT', message: 'stale' }) }))
  await page.getByText('保存', { exact: true }).click()
  await page.getByText('数据已变更，请刷新后重试', { exact: false }).waitFor()
  await page.unroute('**/api/v1/me/addresses/*')
  const updated = page.waitForResponse(response => response.url().includes('/api/v1/me/addresses/') && response.request().method() === 'PATCH')
  await page.getByText('保存', { exact: true }).click()
  assert.equal((await updated).status(), 200)
  await page.getByText('T031 更新后的地址', { exact: false }).waitFor()
  await page.getByText('新增地址', { exact: true }).click()
  await page.locator('uni-input[aria-label="收件人"] input').fill('T031第二')
  await page.locator('uni-input[aria-label="手机号"] input').fill(phone)
  await page.locator('uni-input[aria-label="地区编码"] input').fill('110000')
  await page.locator('uni-textarea[aria-label="详细地址"] textarea').fill('T031 第二地址')
  await page.getByText('保存', { exact: true }).click()
  const second = page.locator('.address').filter({ hasText: 'T031 第二地址' }).first()
  await second.waitFor()
  await second.getByText('设为默认', { exact: true }).click()
  await second.getByText('默认', { exact: true }).waitFor()
  await second.getByText('删除', { exact: true }).click()
  await page.getByText('删除', { exact: true }).last().click()
  await page.getByText('删除', { exact: true }).first().click()
  await page.getByText('删除', { exact: true }).last().click()
  await page.getByText('暂无收货地址', { exact: true }).waitFor()
  await page.goBack()
  await page.getByText('隐私与账号', { exact: false }).first().click()
  await page.getByText('提交注销申请', { exact: true }).click()
  await page.getByText('提交申请', { exact: true }).last().click()
  await page.getByText('待处理事项核验中', { exact: true }).waitFor()
  await page.goBack()
  const revoke = page.waitForResponse(response => response.url().includes('/api/v1/auth/phone/sessions/revoke'))
  await page.getByText('退出登录', { exact: true }).click()
  assert.equal((await revoke).status(), 204)
  await page.getByText('慢物访客', { exact: true }).waitFor()
  console.log('PASS T031 uni-app H5: code/password login, address CRUD, deletion pending and revoke UI')
} finally {
  await browser.close()
  const cleanup = `from django.contrib.auth import get_user_model; from identity.models import PhoneCode,IdentityRequest,PhoneIdentity,ConsumerSession,Address,DeletionRequest; from identity.phone import secret_digest; i=PhoneIdentity.objects.filter(normalized_phone='+86${phone}').first(); u=i.user if i else None; p='+86${phone}'; DeletionRequest.objects.filter(user=u).delete() if u else None; Address.objects.filter(user=u).delete() if u else None; ConsumerSession.objects.filter(user=u).delete() if u else None; PhoneIdentity.objects.filter(user=u).delete() if u else None; PhoneCode.objects.filter(phone_hash=secret_digest(p)).delete(); IdentityRequest.objects.filter(subject__in=([str(u.pk),secret_digest(p)] if u else [secret_digest(p)])).delete(); u.delete() if u else None`
  execFileSync('docker', ['compose', 'exec', '-T', 'app', 'python', 'manage.py', 'shell', '-c', cleanup],
    { cwd: '../../backend', encoding: 'utf8' })
}
