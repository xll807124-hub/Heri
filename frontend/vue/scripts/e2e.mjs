import { spawn } from 'node:child_process'
import { setTimeout as delay } from 'node:timers/promises'
import assert from 'node:assert/strict'
import { createServer } from 'node:net'
import { chromium } from 'playwright-core'

const port = await new Promise((resolve, reject) => {
  const probe = createServer()
  probe.once('error', reject)
  probe.listen(0, '127.0.0.1', () => {
    const address = probe.address()
    probe.close(() => resolve(address.port))
  })
})
const server = spawn(process.execPath, ['./node_modules/vite/bin/vite.js', '--host', '127.0.0.1', '--port', String(port), '--strictPort'], { stdio: 'pipe' })
let browser
const base = `http://127.0.0.1:${port}`
async function waitForServer() {
  for (let i = 0; i < 30; i++) {
    try { if ((await fetch(base)).ok) return } catch { /* server not ready */ }
    await delay(250)
  }
  throw new Error('Vite did not start')
}
const envelope = data => ({ data, request_id: 'e2e-test' })
try {
  await waitForServer()
  browser = await chromium.launch({ executablePath: process.env.EDGE_PATH || 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe', headless: true, args: ['--no-sandbox'] })
  const page = await browser.newPage({ viewport: { width: 390, height: 844 } })
  let grantAttempts = 0
  const keys = []
  await page.route('**/api/v1/staff/**', async route => {
    const request = route.request()
    const path = new URL(request.url()).pathname
    if (path.endsWith('/sessions')) return route.fulfill({ status: 201, json: envelope({ access_token: 'test-token' }) })
    if (path.endsWith('/me')) return route.fulfill({ json: envelope({ id: '9', permissions: [
      { id: '1', code: 'staff.grant.manage', resource_type: 'employee_grant', resource_id: '*', version: 1, active: true },
      { id: '2', code: 'audit.read', resource_type: 'audit', resource_id: '*', version: 1, active: true },
    ] }) })
    if (path.endsWith('/audit')) return route.fulfill({ json: envelope({ items: [], page: 1, has_next: false }) })
    if (path.endsWith('/grants/42')) {
      keys.push(request.headers()['idempotency-key'])
      grantAttempts++
      if (grantAttempts === 1) return route.abort('failed')
      return route.fulfill({ json: envelope({ id: '42', active: false, version: 2 }) })
    }
    return route.fulfill({ status: 404, json: { code: 'NOT_FOUND', message: 'NOT_FOUND' } })
  })
  await page.goto(`${base}/admin`)
  await page.getByLabel('账号').fill('manager')
  await page.getByLabel('密码').fill('password')
  await page.getByRole('button', { name: '登录', exact: true }).click()
  await page.getByText('员工 ID 9').waitFor()
  await page.getByRole('button', { name: '查询记录' }).click()
  await page.getByText('暂无审计记录').waitFor()
  await page.getByLabel('授权 ID').fill('42')
  await page.getByLabel('当前版本').fill('1')
  await page.getByRole('button', { name: '确认变更' }).click()
  await page.getByText('授权结果尚未确认').waitFor()
  await page.getByRole('button', { name: '确认变更' }).click()
  await page.getByText('当前版本 2').waitFor()
  assert.equal(grantAttempts, 2)
  assert.equal(keys[0], keys[1])
  await page.getByRole('button', { name: '退出登录' }).click()
  await page.getByLabel('账号').waitFor()
  console.log('PASS Edge 390x844: login, permission, empty audit, network retry with same key, logout')
} finally {
  await browser?.close()
  server.kill()
}
