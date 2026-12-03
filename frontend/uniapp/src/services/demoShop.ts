// Local presentation state only. No order, payment, stock or price is submitted to a server.
export interface DemoLine { skuId: string; productId: string; title: string; spec: string; image: string; priceFen: number; quantity: number }
export interface DemoOrder { id: string; createdAt: string; lines: DemoLine[]; totalFen: number; status: '演示订单 · 待付款' }
const CART_KEY = 'slow_objects_demo_cart_v1'
const ORDER_KEY = 'slow_objects_demo_orders_v1'
function read<T>(key: string): T[] { try { const value = uni.getStorageSync(key); return Array.isArray(value) ? value : [] } catch { return [] } }
export function getDemoCart() { return read<DemoLine>(CART_KEY) }
export function saveDemoCart(lines: DemoLine[]) { uni.setStorageSync(CART_KEY, lines) }
export function addDemoLine(line: DemoLine) {
  const lines = getDemoCart()
  const found = lines.find(item => item.skuId === line.skuId)
  if (found) found.quantity = Math.min(99, found.quantity + 1)
  else lines.push({ ...line, quantity: 1 })
  saveDemoCart(lines)
}
export function getDemoOrders() { return read<DemoOrder>(ORDER_KEY) }
export function createDemoOrder(lines: DemoLine[]) {
  const order: DemoOrder = { id: `DEMO-${Date.now()}`, createdAt: new Date().toLocaleString(), lines: lines.map(line => ({ ...line })), totalFen: lines.reduce((sum, line) => sum + line.priceFen * line.quantity, 0), status: '演示订单 · 待付款' }
  uni.setStorageSync(ORDER_KEY, [order, ...getDemoOrders()])
  saveDemoCart([])
  return order
}
export function money(fen: number) { return `¥${(fen / 100).toFixed(2)}` }
