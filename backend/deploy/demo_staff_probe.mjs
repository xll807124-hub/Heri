import { readFile } from 'node:fs/promises'
import { chromium } from '../../frontend/vue/node_modules/playwright-core/index.mjs'

const fixture = JSON.parse(await readFile(new URL('../.local/b-test-account.json', import.meta.url), 'utf8'))
const browser = await chromium.launch({
  executablePath: process.env.EDGE_PATH || 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe',
  headless: true,
  args: ['--no-sandbox'],
})
try {
  const page = await browser.newPage({ viewport: { width: 390, height: 844 } })
  await page.goto('http://127.0.0.1:5187/admin')
  await page.getByLabel('账号').fill(fixture.account)
  await page.getByLabel('密码').fill(fixture.password)
  await page.getByRole('button', { name: '登录', exact: true }).click()
  await page.getByText('catalog.write').waitFor()
  await page.getByRole('button', { name: '退出登录' }).click()
  await page.getByLabel('账号').waitFor()
  console.log('PASS Vue admin local demo login, current grants, logout')
} finally {
  await browser.close()
}
