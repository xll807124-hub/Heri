import assert from 'node:assert/strict'
import { spawn } from 'node:child_process'
import { readFile } from 'node:fs/promises'
import { createServer } from 'node:net'
import { randomUUID } from 'node:crypto'
import { setTimeout as delay } from 'node:timers/promises'
import { chromium } from 'playwright-core'

const fixture = JSON.parse(await readFile('../../backend/.local/b-test-account.json', 'utf8'))
const cFixture = JSON.parse(await readFile('../../backend/.local/c-test-fixture.json', 'utf8'))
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

async function get(path) {
  const response = await fetch(`${api}${path}`)
  return { status: response.status, body: await response.json() }
}

try {
  let ready = false
  for (let i = 0; i < 40; i++) {
    try { if ((await fetch(`http://127.0.0.1:${port}`)).ok) { ready = true; break } } catch { /* waiting */ }
    await delay(250)
  }
  assert(ready, 'Vite did not start')
  const before = (await get(`/inventory/skus/${fixture.sku_id}/availability`)).body.data
  browser = await chromium.launch({ executablePath: process.env.EDGE_PATH || 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe', headless: true, args: ['--no-sandbox'] })
  const page = await browser.newPage({ viewport: { width: 390, height: 844 } })
  await page.goto(`http://127.0.0.1:${port}/admin`)
  await page.getByLabel('账号').fill(fixture.account)
  await page.getByLabel('密码').fill(fixture.password)
  await page.getByRole('button', { name: '登录', exact: true }).click()
  await page.getByRole('navigation', { name: '后台功能导航' }).getByRole('button', { name: '库存与配送' }).click()
  await page.getByRole('heading', { name: '库存查询' }).first().waitFor()
  await page.getByLabel('SKU ID', { exact: true }).fill(String(fixture.sku_id))
  await page.locator('.admin-search-form').getByRole('button', { name: '查询' }).click()
  await page.locator('.admin-stat-grid').getByText(String(before.available), { exact: true }).waitFor()

  const receiptRef = `t059-receipt-${randomUUID()}`
  await page.getByText('登记入库', { exact: true }).click()
  await page.getByLabel('入库数量').fill('1')
  await page.getByLabel('来源业务编号').fill(receiptRef)
  const receiptResponse = page.waitForResponse(response => response.url().endsWith('/staff/inventory/receipts'))
  await page.getByRole('button', { name: '提交入库' }).click()
  const receipt = await receiptResponse
  assert.equal(receipt.status(), 201)
  const receiptBody = await receipt.json()
  await page.locator('.admin-stat-grid').getByText(String(before.available + 1), { exact: true }).waitFor()

  await page.getByText('库存调整', { exact: true }).click()
  await page.getByLabel('调整数量（可为负）').fill('-1')
  await page.getByLabel('原因').fill('T059 本地联调抵消入库')
  await page.getByLabel('审批编号').fill(`t059-adjust-${randomUUID()}`)
  const adjustResponse = page.waitForResponse(response => response.url().endsWith('/staff/inventory/adjustments'))
  await page.getByRole('button', { name: '提交调整' }).click()
  assert.equal((await adjustResponse).status(), 201)
  const after = (await get(`/inventory/skus/${fixture.sku_id}/availability`)).body.data
  assert.equal(after.available, before.available)
  assert.equal(after.reserved, before.reserved)
  assert.equal(after.on_hand, before.on_hand)

  await page.getByRole('button', { name: '配送模板', exact: true }).click()
  await page.getByRole('button', { name: '刷新', exact: true }).click()
  await page.getByRole('button', { name: new RegExp(`模板 ${fixture.template_id}`) }).first().waitFor()
  await page.getByRole('button', { name: new RegExp(`模板 ${fixture.template_id}`) }).first().click()
  await page.getByText(`当前模板 ID ${fixture.template_id}`, { exact: false }).waitFor()
  await page.getByRole('button', { name: '自提点', exact: true }).click()
  await page.getByRole('button', { name: '刷新点位' }).click()
  await page.getByText('本地联调停用点 B', { exact: false }).waitFor()
  const quote = await fetch(`${api}/shipping/quotes`, { method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ region_code: fixture.region_code, sku_items: [{ sku_id: String(fixture.sku_id), quantity: 1 }] }) })
  assert.equal(quote.status, 200)
  assert.equal((await quote.json()).data.shipping_fen, 500)
  const point = await get(`/pickup-points?sku_ids=${fixture.sku_id}&at=2026-12-07T10:00:00%2B08:00`)
  assert.equal(point.status, 200)
  assert(point.body.data.items.some(item => item.id === String(cFixture.active_point_id)))
  assert(!point.body.data.items.some(item => item.id === String(cFixture.inactive_point_id)))
  console.log('PASS real C browser: stock receipt/adjustment, template/point management, quote and inactive point filter')
} finally {
  await browser?.close()
  server.kill()
}
