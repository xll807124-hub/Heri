import assert from 'node:assert/strict'
import { randomUUID } from 'node:crypto'
import { readFile } from 'node:fs/promises'

const b = JSON.parse(await readFile('../../backend/.local/b-test-account.json', 'utf8'))
const c = JSON.parse(await readFile('../../backend/.local/c-test-fixture.json', 'utf8'))
const origin = process.env.VUE_PROBE_ORIGIN || 'http://127.0.0.1:5173'

async function call(path, options = {}) {
  const response = await fetch(`${origin}/api/v1${path}`, { ...options, headers: { 'Content-Type': 'application/json', ...options.headers } })
  return { status: response.status, body: await response.json() }
}

const sku = encodeURIComponent(String(b.sku_id))
const ids = new URLSearchParams({ sku_ids: String(b.sku_id) })
const availability = await call(`/inventory/skus/${sku}/availability`)
assert.equal(availability.status, 200)
assert.equal(String(availability.body.data.sku_id), String(b.sku_id))
assert.equal(typeof availability.body.data.available, 'number')

const region = await call(`/shipping/regions/${encodeURIComponent(b.region_code)}/availability?${ids}`)
assert.equal(region.status, 200)
assert.equal(region.body.data.eligible, true)
const missingRegion = await call(`/shipping/regions/999999/availability?${ids}`)
assert.equal(missingRegion.status, 200)
assert.equal(missingRegion.body.data.eligible, false)

const quote = await call('/shipping/quotes', { method: 'POST', body: JSON.stringify({ region_code: b.region_code, sku_items: [{ sku_id: String(b.sku_id), quantity: 1 }] }) })
assert.equal(quote.status, 200)
assert.equal(quote.body.data.eligible, true)
assert.equal(typeof quote.body.data.shipping_fen, 'number')
const rejectedQuote = await call('/shipping/quotes', { method: 'POST', body: JSON.stringify({ region_code: '999999', sku_items: [{ sku_id: String(b.sku_id), quantity: 1 }] }) })
assert.equal(rejectedQuote.status, 422)
assert.equal(rejectedQuote.body.code, 'NO_COMMON_FULFILLMENT')

const pointsQuery = new URLSearchParams({ sku_ids: String(c.sku_id), at: '2026-11-30T10:00:00+08:00' })
const points = await call(`/pickup-points?${pointsQuery}`)
assert.equal(points.status, 200)
const publicPointIds = new Set(points.body.data.items.map(item => String(item.id)))
assert(publicPointIds.has(String(c.active_point_id)))
assert(!publicPointIds.has(String(c.inactive_point_id)))

const session = await call('/staff/sessions', { method: 'POST', headers: { 'Idempotency-Key': randomUUID() }, body: JSON.stringify({ account: b.account, password: b.password }) })
assert.equal(session.status, 201)
const category = await call(`/staff/categories/${encodeURIComponent(b.category_id)}`, { headers: { Authorization: `Bearer ${session.body.data.access_token}` } })
assert.equal(category.status, 200)
assert.equal(String(category.body.data.id), String(b.category_id))
assert.equal(typeof category.body.data.version, 'number')

console.log('PASS Vue proxy + backend: stock 200, region yes/no 200, quote 200/422, active/inactive pickup filtering 200, staff category detail 200')
