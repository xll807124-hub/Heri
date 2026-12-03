import assert from 'node:assert/strict'
import { chromium } from '../../frontend/vue/node_modules/playwright-core/index.mjs'

const browser = await chromium.launch({
  executablePath: process.env.EDGE_PATH || 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe',
  headless: true,
  args: ['--no-sandbox'],
})
try {
  const page = await browser.newPage({ viewport: { width: 390, height: 844 } })
  page.on('pageerror', error => console.error('H5 page error:', error.message))
  page.on('console', message => { if (message.type() === 'error') console.error('H5 console:', message.text()) })
  await page.goto('http://127.0.0.1:5188/#/pages/profile/index')
  await page.getByText('欢迎来到慢物').waitFor()
  await page.getByText('前往登录 ↗').click()
  await page.getByText('进入本地演示账号').waitFor()
  const loginResponse = page.waitForResponse(response => response.url().includes('/api/v1/auth/wechat/sessions'))
  await page.getByText('进入本地演示账号').click()
  assert.equal((await loginResponse).status(), 201)
  await page.getByText('我的账户').waitFor()
  await page.getByText('退出登录').click()
  await page.getByText('欢迎来到慢物').waitFor()
  console.log('PASS uni-app H5 local demo login, profile state, logout')
} finally {
  await browser.close()
}
