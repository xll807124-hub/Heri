import assert from 'node:assert/strict'
import { spawn } from 'node:child_process'
import { readFile } from 'node:fs/promises'
import { createServer } from 'node:net'
import { randomUUID } from 'node:crypto'
import { setTimeout as delay } from 'node:timers/promises'
import { chromium } from 'playwright-core'

const fixture = JSON.parse(await readFile('../../backend/.local/b-test-account.json', 'utf8'))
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
try {
  for (let i = 0; i < 40; i++) {
    try { if ((await fetch(`http://127.0.0.1:${port}`)).ok) break } catch { /* wait */ }
    await delay(250)
  }
  browser = await chromium.launch({ executablePath: process.env.EDGE_PATH || 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe', headless: true })
  const page = await browser.newPage({ viewport: { width: 390, height: 844 } })
  await page.goto(`http://127.0.0.1:${port}/admin`)
  await page.getByLabel('账号').fill(fixture.account)
  await page.getByLabel('密码').fill(fixture.password)
  await page.getByRole('button', { name: '登录', exact: true }).click()
  await page.getByRole('navigation', { name: '后台功能导航' }).getByRole('button', { name: '商品与内容' }).click()
  await page.getByRole('button', { name: '新建商品' }).click()
  const name = `T043验收分类${Date.now()}`
  await page.getByLabel('分类名称').fill(name)
  const categoryResponse = page.waitForResponse(response => response.url().endsWith('/staff/categories') && response.request().method() === 'POST')
  await page.getByRole('button', { name: '创建分类' }).click()
  const category = await categoryResponse
  assert.equal(category.status(), 201)
  const categoryId = (await category.json()).data.id
  await page.getByText(`分类已创建，ID ${categoryId}`).waitFor()
  await page.getByLabel('商品名称').fill(`T043验收草稿${Date.now()}`)
  await page.getByLabel('SKU 编码').fill(`T043-${randomUUID().slice(0, 8)}`)
  await page.getByLabel('规格', { exact: true }).fill('标准')
  await page.getByLabel('售价（分）').fill('1234')
  await page.getByLabel('成本（分）').fill('500')
  const productResponse = page.waitForResponse(response => response.url().endsWith('/staff/products') && response.request().method() === 'POST')
  await page.getByRole('button', { name: '创建草稿' }).click()
  const product = await productResponse
  assert.equal(product.status(), 201)
  const productId = (await product.json()).data.id
  await page.getByText(`商品草稿已创建，ID ${productId}`).waitFor()
  const publicResponse = await fetch(`${fixture.base_url}/products/${productId}`)
  assert.equal(publicResponse.status, 404)
  console.log(`PASS T043 real UI create category ${categoryId}, draft product ${productId}; draft hidden publicly`)
} finally {
  await browser?.close()
  server.kill()
}
