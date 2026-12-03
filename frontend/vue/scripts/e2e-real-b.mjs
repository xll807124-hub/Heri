import assert from 'node:assert/strict'
import { spawn } from 'node:child_process'
import { readFile } from 'node:fs/promises'
import { createServer } from 'node:net'
import { randomUUID } from 'node:crypto'
import { setTimeout as delay } from 'node:timers/promises'
import { chromium } from 'playwright-core'

const fixture = JSON.parse(await readFile('../../backend/.local/b-test-account.json', 'utf8'))
const api = fixture.base_url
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
let token = ''
let unpublished = false
let currentVersion = 0

async function request(path, options = {}) {
  const response = await fetch(`${api}${path}`, {
    ...options,
    headers: { 'Content-Type': 'application/json', ...(token ? { Authorization: `Bearer ${token}` } : {}), ...options.headers },
  })
  const body = await response.json()
  return { status: response.status, body }
}

async function status(action) {
  const result = await request(`/staff/products/${fixture.product_id}/${action}`, {
    method: 'POST', headers: { 'Idempotency-Key': randomUUID() }, body: JSON.stringify({ version: currentVersion }),
  })
  assert.equal(result.status, 200, JSON.stringify(result.body))
  currentVersion = result.body.data.version
  unpublished = action === 'unpublish'
}

try {
  let ready = false
  for (let i = 0; i < 40; i++) {
    try { if ((await fetch(`http://127.0.0.1:${port}`)).ok) { ready = true; break } } catch { /* waiting */ }
    await delay(250)
  }
  assert(ready, 'Vite did not start')
  const login = await request('/staff/sessions', {
    method: 'POST', headers: { 'Idempotency-Key': randomUUID() },
    body: JSON.stringify({ account: fixture.account, password: fixture.password }),
  })
  assert.equal(login.status, 201)
  token = login.body.data.access_token
  const product = await request(`/staff/products/${fixture.product_id}`)
  assert.equal(product.status, 200)
  currentVersion = product.body.data.version
  assert.equal(product.body.data.skus.length, 2)

  browser = await chromium.launch({ executablePath: process.env.EDGE_PATH || 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe', headless: true, args: ['--no-sandbox'] })
  const page = await browser.newPage({ viewport: { width: 390, height: 844 } })
  await page.goto(`http://127.0.0.1:${port}/`)
  await page.getByRole('heading', { name: '探索商品' }).waitFor()
  await page.getByRole('heading', { name: '精选商品' }).waitFor()
  await page.getByRole('button', { name: /本地演示商品/ }).first().waitFor()
  await page.getByLabel('搜索商品').fill('本地演示商品')
  await page.getByRole('button', { name: '搜索', exact: true }).click()
  await page.getByLabel('商品分类').selectOption(String(fixture.category_id))
  await page.getByRole('button', { name: /本地演示商品/ }).first().waitFor()
  await page.getByRole('button', { name: /本地演示商品/ }).first().click()
  await page.getByRole('heading', { name: '本地演示商品' }).waitFor()
  await page.getByText('标准 · ¥10.00').waitFor()
  await page.getByText('加量 · ¥15.00').waitFor()
  await page.getByRole('radio', { name: /加量/ }).check()
  await page.getByText('¥15.00', { exact: true }).first().waitFor()
  await page.getByText('当前规格暂不可购买').waitFor()

  const admin = await browser.newPage({ viewport: { width: 390, height: 844 } })
  await admin.goto(`http://127.0.0.1:${port}/admin`)
  await admin.getByLabel('账号').fill(fixture.account)
  await admin.getByLabel('密码').fill(fixture.password)
  await admin.getByRole('button', { name: '登录', exact: true }).click()
  await admin.getByRole('navigation', { name: '后台功能导航' }).getByRole('button', { name: '商品与内容' }).click()
  await admin.getByRole('button', { name: '刷新商品' }).click()
  await admin.locator('.admin-record').filter({ hasText: '本地演示商品' }).first().click()
  await admin.getByText('SKU 2 项').waitFor()
  const originalDescription = product.body.data.description || ''
  const editor = admin.locator('.admin-editor').filter({ hasText: '商品资料' })
  await editor.getByLabel('描述').fill(originalDescription)
  const editResponse = admin.waitForResponse(response => response.url().includes(`/staff/products/${fixture.product_id}`) && response.request().method() === 'PATCH')
  await editor.getByRole('button', { name: '保存资料' }).click()
  assert.equal((await editResponse).status(), 200)
  currentVersion = (await request(`/staff/products/${fixture.product_id}`)).body.data.version
  await editor.getByLabel('当前版本').fill(String(currentVersion - 1))
  const staleResponse = admin.waitForResponse(response => response.url().includes(`/staff/products/${fixture.product_id}`) && response.request().method() === 'PATCH')
  await editor.getByRole('button', { name: '保存资料' }).click()
  assert.equal((await staleResponse).status(), 409)
  await admin.getByText('版本或配置已变化，请核对后重新提交。').waitFor()
  await editor.getByLabel('当前版本').fill(String(currentVersion))
  const unpublishResponse = admin.waitForResponse(response => response.url().includes(`/staff/products/${fixture.product_id}/unpublish`))
  await admin.getByRole('button', { name: '下架', exact: true }).click()
  assert.equal((await unpublishResponse).status(), 200)
  currentVersion = (await request(`/staff/products/${fixture.product_id}`)).body.data.version
  unpublished = true
  assert.equal((await request(`/products/${fixture.product_id}`)).status, 404)
  await page.goto(`http://127.0.0.1:${port}/`)
  await page.getByLabel('搜索商品').fill('本地演示商品')
  await page.getByRole('button', { name: '搜索', exact: true }).click()
  await page.getByText('暂时没有符合条件的商品').waitFor()
  const publishResponse = admin.waitForResponse(response => response.url().includes(`/staff/products/${fixture.product_id}/publish`))
  await admin.getByRole('button', { name: '上架', exact: true }).click()
  assert.equal((await publishResponse).status(), 200)
  currentVersion = (await request(`/staff/products/${fixture.product_id}`)).body.data.version
  unpublished = false
  assert.equal((await request(`/products/${fixture.product_id}`)).status, 200)
  await page.reload()
  await page.getByRole('button', { name: /本地演示商品/ }).first().waitFor()
  await page.route('**/products?**', route => route.abort('failed'))
  await page.getByLabel('搜索商品').fill('断网验证')
  await page.getByRole('button', { name: '搜索', exact: true }).click()
  await page.getByRole('button', { name: '重新加载' }).waitFor()
  await page.unroute('**/products?**')
  await page.getByLabel('搜索商品').fill('本地演示商品')
  await page.getByRole('button', { name: '重新加载' }).click()
  await page.getByRole('button', { name: /本地演示商品/ }).first().waitFor()
  console.log('PASS real B browser: category, search, two SKU, edit, stale 409, unpublish/republish, network recovery')
} finally {
  if (unpublished && token) {
    try { await status('publish') } catch (error) { console.error('Restore publish failed:', error.message) }
  }
  await browser?.close()
  server.kill()
}
