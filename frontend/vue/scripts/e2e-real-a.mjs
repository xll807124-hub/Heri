import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { randomUUID } from 'node:crypto'
import { readFile } from 'node:fs/promises'
import { chromium } from 'playwright-core'

const fixture = JSON.parse(await readFile('../../backend/.local/a-test-accounts.json', 'utf8'))
const base = process.env.A_TEST_UI_URL || 'http://127.0.0.1:5173'
const backend = new URL('../../../backend/', import.meta.url).pathname.replace(/^\/(?:[A-Za-z]:)/, match => match.slice(1))
const username = `t030-browser-${randomUUID().slice(0, 12)}`
let browser
let temporaryUser = 0
let grantId = 0

function django(code) {
  return execFileSync('docker', ['compose', 'exec', '-T', 'app', 'python', 'manage.py', 'shell', '-c', code], { cwd: backend, encoding: 'utf8' }).trim().split('\n').at(-1)
}
async function login(page, credentials) {
  await page.goto(`${base}/admin`)
  await page.getByLabel('账号').fill(credentials.account)
  await page.getByLabel('密码').fill(credentials.password)
  const response = page.waitForResponse(item => item.url().endsWith('/staff/sessions'))
  await page.getByRole('button', { name: '登录', exact: true }).click()
  assert.equal((await response).status(), 201)
  await page.getByText('员工 ID', { exact: false }).first().waitFor()
}

try {
  assert.equal((await fetch(`${base}/admin`)).status, 200)
  assert.equal((await fetch(`${base}/api/v1/health/live/`)).status, 200)
  const created = django(`from django.contrib.auth import get_user_model; from foundation.models import EmployeeGrant; u=get_user_model().objects.create_user(username='${username}',password='temporary-test-only',is_staff=True); g=EmployeeGrant.objects.create(employee=u,permission_code='audit.read',resource_type='audit',resource_id='*'); print(f'{u.pk}:{g.pk}')`)
  ;[temporaryUser, grantId] = created.split(':').map(Number)
  assert(temporaryUser > 0 && grantId > 0)

  browser = await chromium.launch({ executablePath: process.env.EDGE_PATH || 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe', headless: true, args: ['--no-sandbox'] })
  const page = await browser.newPage({ viewport: { width: 390, height: 844 } })
  await login(page, fixture.staff.admin)
  await page.getByText('staff.grant.manage').first().waitFor()
  const auditResponse = page.waitForResponse(item => item.url().includes('/staff/audit?'))
  await page.getByRole('button', { name: '查询记录' }).click()
  assert.equal((await auditResponse).status(), 200)
  await page.getByText('第 1 页').waitFor()

  await page.getByLabel('授权 ID').fill(String(grantId))
  await page.getByLabel('当前版本').fill('1')
  let lostResponse = false
  const retryKeys = []
  await page.route(`**/api/v1/staff/grants/${grantId}`, async route => {
    retryKeys.push(route.request().headers()['idempotency-key'])
    if (!lostResponse) {
      lostResponse = true
      const committed = await route.fetch()
      assert.equal(committed.status(), 200)
      await route.abort('failed')
    } else await route.continue()
  })
  await page.getByRole('button', { name: '确认变更' }).click()
  await page.getByText('授权结果尚未确认', { exact: false }).waitFor()
  const replayResponse = page.waitForResponse(item => item.url().endsWith(`/staff/grants/${grantId}`) && item.status() === 200)
  await page.getByRole('button', { name: '确认变更' }).click()
  assert.equal((await replayResponse).status(), 200)
  assert.equal(retryKeys[0], retryKeys[1])
  await page.getByText('当前版本 2').waitFor()

  await page.getByLabel('当前版本').fill('1')
  await page.getByLabel('启用授权').check()
  const conflict = page.waitForResponse(item => item.url().endsWith(`/staff/grants/${grantId}`))
  await page.getByRole('button', { name: '确认变更' }).click()
  assert.equal((await conflict).status(), 409)
  await page.getByText('数据版本已变化', { exact: false }).waitFor()
  await page.getByLabel('当前版本').fill('2')
  const restore = page.waitForResponse(item => item.url().endsWith(`/staff/grants/${grantId}`))
  await page.getByRole('button', { name: '确认变更' }).click()
  assert.equal((await restore).status(), 200)
  await page.getByText('当前版本 3').waitFor()
  await page.getByRole('button', { name: '退出登录' }).click()
  await page.getByLabel('账号').waitFor()

  const denied = await browser.newPage({ viewport: { width: 390, height: 844 } })
  await login(denied, fixture.staff.auditor)
  const auditorToken = await denied.evaluate(() => sessionStorage.getItem('staff_token'))
  const auditorMe = await denied.evaluate(async token => { const response = await fetch('/api/v1/staff/me', { headers: { Authorization: `Bearer ${token}` } }); return response.json() }, auditorToken)
  assert(!auditorMe.data.permissions.some(item => item.code === 'staff.grant.manage'))
  const forbidden = await denied.evaluate(async ({ token, id }) => {
    const response = await fetch(`/api/v1/staff/grants/${id}`, { method: 'PUT', headers: { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json', 'Idempotency-Key': crypto.randomUUID() }, body: JSON.stringify({ active: false, version: 3 }) })
    return response.status
  }, { token: auditorToken, id: grantId })
  assert.equal(forbidden, 403)
  await denied.evaluate(() => sessionStorage.setItem('staff_token', 'expired-test-token'))
  await denied.reload()
  await denied.getByLabel('账号').waitFor()
  assert.equal(await denied.evaluate(() => sessionStorage.getItem('staff_token')), null)
  console.log('PASS real Edge 390x844 + backend: admin login/me/audit, grant response loss and same-key replay, 409, restore, auditor 403, stale-session 401, logout')
} finally {
  await browser?.close()
  if (temporaryUser && grantId) {
    django(`from django.contrib.auth import get_user_model; from foundation.models import EmployeeGrant; from staff.models import StaffRequest; StaffRequest.objects.filter(result_id='${grantId}').delete(); EmployeeGrant.objects.filter(pk=${grantId},employee_id=${temporaryUser}).delete(); get_user_model().objects.filter(pk=${temporaryUser},username='${username}').delete(); print('fixture cleaned')`)
  }
}
