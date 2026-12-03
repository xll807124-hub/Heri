<script setup lang="ts">
import { computed, ref } from 'vue'
import { newKey, request, RequestError, type Staff } from './api'

type Stock = { sku_id: string; available: number; reserved: number; stock_status: string; version: number; recent_ledger: { id: string; kind: string; delta_on_hand: number; delta_reserved: number }[] }
type Mutation = { ledger_id: string; balance: number; reserved: number; version: number }
type Created = { id: string; version: number }
type Pickup = { id: string; address: string; hours: Record<string, unknown>; contact: string; version: number; active: boolean }
type Template = { id: string; version: number; regions: string[]; base_fen: number; free_threshold_fen: number; eligible_sku_ids: string[] }
type ManagedPoint = Pickup & { eligible_sku_ids: string[] }
const props = defineProps<{ token: string; staff: Staff }>()
const canReadStock = computed(() => props.staff.permissions.some(p => p.active && p.code === 'inventory.read'))
const canWriteStock = computed(() => props.staff.permissions.some(p => p.active && p.code === 'inventory.write'))
const canWriteShipping = computed(() => props.staff.permissions.some(p => p.active && p.code === 'shipping.config.write'))
const canWritePickup = computed(() => props.staff.permissions.some(p => p.active && p.code === 'pickup.config.write'))
const canReadShipping = computed(() => props.staff.permissions.some(p => p.active && p.code === 'shipping.config.read'))
const canReadPickup = computed(() => props.staff.permissions.some(p => p.active && p.code === 'pickup.config.read'))
const mode = ref<'stock' | 'shipping' | 'pickup'>(canReadStock.value ? 'stock' : canReadShipping.value ? 'shipping' : 'pickup')
const templates = ref<Template[]>([])
const managedPoints = ref<ManagedPoint[]>([])
const configLoading = ref(false)
const templatePage = ref(1)
const pointPage = ref(1)
const templateHasNext = ref(false)
const pointHasNext = ref(false)
const skuId = ref('')
const stock = ref<Stock | null>(null)
const stockLoading = ref(false)
const quantity = ref<number | null>(null)
const delta = ref<number | null>(null)
const reference = ref('')
const reason = ref('')
const regionCodes = ref('')
const eligibleSkus = ref('')
const baseFen = ref<number | null>(null)
const freeFen = ref<number | null>(null)
const templateId = ref('')
const templateVersion = ref<number | null>(null)
const address = ref('')
const contact = ref('')
const hoursJson = ref('{"0":[["09:00","18:00"]]}')
const pointSkus = ref('')
const pointActive = ref(true)
const pointId = ref('')
const pointVersion = ref<number | null>(null)
const points = ref<Pickup[]>([])
const pointsLoading = ref(false)
const pointsError = ref('')
const pointsPage = ref(1)
const pointsHasNext = ref(false)
const busy = ref(false)
const message = ref('')
const pending = ref<{ path: string; method: 'POST' | 'PUT'; body: string; key: string } | null>(null)

function errorText(error: unknown) {
  if (!(error instanceof RequestError)) return '操作失败，请稍后重试。'
  if (error.status === 401) return '会话已失效，请重新登录。'
  if (error.status === 403) return '当前授权不足或已撤销，请刷新权限。'
  if (error.status === 409) return '版本或配置冲突，请重新查询并核对后操作。'
  return error.message
}
async function loadStock(preserveMessage = false) {
  if (!canReadStock.value || !skuId.value.trim() || stockLoading.value) return
  stockLoading.value = true; if (!preserveMessage) message.value = ''; stock.value = null
  try { stock.value = await request<Stock>(`/staff/inventory/skus/${encodeURIComponent(skuId.value.trim())}`, {}, props.token) }
  catch (error) { message.value = errorText(error) }
  finally { stockLoading.value = false }
}
async function write<T>(path: string, payload: object, complete: (value: T) => void, method: 'POST' | 'PUT' = 'POST') {
  if (busy.value) return
  const body = JSON.stringify(payload)
  if (pending.value && (pending.value.path !== path || pending.value.method !== method || pending.value.body !== body)) {
    message.value = '上次请求结果未知，请用原内容和原键重试，或先核对服务端事实。'; return
  }
  const operation = pending.value || { path, method, body, key: newKey() }
  pending.value = operation; busy.value = true; message.value = ''
  try {
    const result = await request<T>(path, { method: operation.method, headers: { 'Idempotency-Key': operation.key }, body }, props.token)
    pending.value = null; complete(result)
  } catch (error) {
    if (error instanceof RequestError && error.status === 0) message.value = '网络中断，结果未知；恢复后用原内容重试。'
    else { pending.value = null; message.value = errorText(error) }
  } finally { busy.value = false }
}
function receiveStock() {
  if (!canWriteStock.value || !stock.value || !quantity.value || quantity.value < 1 || !reference.value.trim()) return
  void write<Mutation>('/staff/inventory/receipts', { sku_id: stock.value.sku_id, quantity: quantity.value, source_ref: reference.value.trim(), version: stock.value.version }, result => {
    message.value = `入库已记录，流水 ${result.ledger_id}，库存版本 ${result.version}`; void loadStock(true)
  })
}
function adjustStock() {
  if (!canWriteStock.value || !stock.value || !delta.value || !reference.value.trim() || !reason.value.trim()) return
  void write<Mutation>('/staff/inventory/adjustments', { sku_id: stock.value.sku_id, delta: delta.value, reason: reason.value.trim(), approved_ref: reference.value.trim(), version: stock.value.version }, result => {
    message.value = `调整已记录，流水 ${result.ledger_id}，库存版本 ${result.version}`; void loadStock(true)
  })
}
const split = (value: string) => value.split(',').map(item => item.trim()).filter(Boolean)
function createTemplate() {
  if (!canWriteShipping.value || baseFen.value === null || freeFen.value === null || baseFen.value < 0 || freeFen.value < 0 || !split(regionCodes.value).length) return
  void write<Created>('/staff/shipping/templates', { regions: split(regionCodes.value), base_fen: baseFen.value, free_threshold_fen: freeFen.value, eligible_sku_ids: split(eligibleSkus.value) }, result => {
    templateId.value = result.id; templateVersion.value = result.version
    message.value = `配送模板已创建，ID ${result.id}，版本 ${result.version}`
  })
}
function updateTemplate() {
  if (!canWriteShipping.value || !templateId.value || !templateVersion.value || baseFen.value === null || freeFen.value === null || !split(regionCodes.value).length) return
  void write<Created>(`/staff/shipping/templates/${encodeURIComponent(templateId.value)}`, { version: templateVersion.value, regions: split(regionCodes.value), base_fen: baseFen.value, free_threshold_fen: freeFen.value, eligible_sku_ids: split(eligibleSkus.value) }, result => {
    templateVersion.value = result.version; message.value = `配送模板已更新，版本 ${result.version}`
  }, 'PUT')
}
function resetTemplate() { templateId.value = ''; templateVersion.value = null; regionCodes.value = ''; eligibleSkus.value = ''; baseFen.value = null; freeFen.value = null }
function createPoint() {
  if (!canWritePickup.value || !address.value.trim() || !contact.value.trim()) return
  let hours: object
  try { hours = JSON.parse(hoursJson.value) as object }
  catch { message.value = '营业时间 JSON 格式不正确。'; return }
  void write<Created>('/staff/pickup-points', { address: address.value.trim(), hours, contact: contact.value.trim(), eligible_sku_ids: split(pointSkus.value), active: pointActive.value }, result => {
    pointId.value = result.id; pointVersion.value = result.version
    message.value = `自提点已创建，ID ${result.id}，版本 ${result.version}`
  })
}
function updatePoint() {
  if (!canWritePickup.value || !pointId.value || !pointVersion.value || !address.value.trim() || !contact.value.trim()) return
  let hours: object
  try { hours = JSON.parse(hoursJson.value) as object }
  catch { message.value = '营业时间 JSON 格式不正确。'; return }
  void write<Created>(`/staff/pickup-points/${encodeURIComponent(pointId.value)}`, { version: pointVersion.value, address: address.value.trim(), hours, contact: contact.value.trim(), eligible_sku_ids: split(pointSkus.value), active: pointActive.value }, result => {
    pointVersion.value = result.version; message.value = `自提点已更新，版本 ${result.version}`
  }, 'PUT')
}
function resetPoint() { pointId.value = ''; pointVersion.value = null; address.value = ''; contact.value = ''; pointSkus.value = ''; pointActive.value = true }
async function loadPoints(page = 1) {
  const ids = split(pointSkus.value)
  if (!ids.length || pointsLoading.value) { pointsError.value = '请先输入要查询的 SKU ID。'; return }
  pointsLoading.value = true; pointsError.value = ''
  const params = new URLSearchParams({ page: String(page), page_size: '10' })
  ids.forEach(id => params.append('sku_ids', id))
  try {
    const data = await request<{ items: Pickup[]; has_next: boolean }>(`/pickup-points?${params}`)
    points.value = data.items; pointsPage.value = page; pointsHasNext.value = data.has_next
  } catch (error) { points.value = []; pointsError.value = errorText(error) }
  finally { pointsLoading.value = false }
}
async function loadTemplates(page = 1) {
  if (!canReadShipping.value || configLoading.value) return
  configLoading.value = true; message.value = ''
  try {
    const data = await request<{ items: Template[]; has_next: boolean }>(`/staff/shipping/templates?page=${page}&page_size=10`, {}, props.token)
    templates.value = data.items; templatePage.value = page; templateHasNext.value = data.has_next
  } catch (error) { message.value = errorText(error) }
  finally { configLoading.value = false }
}
async function loadManagedPoints(page = 1) {
  if (!canReadPickup.value || configLoading.value) return
  configLoading.value = true; message.value = ''
  try {
    const data = await request<{ items: ManagedPoint[]; has_next: boolean }>(`/staff/pickup-points?page=${page}&page_size=10`, {}, props.token)
    managedPoints.value = data.items; pointPage.value = page; pointHasNext.value = data.has_next
  } catch (error) { message.value = errorText(error) }
  finally { configLoading.value = false }
}
async function selectTemplate(item: Template) {
  if (!canReadShipping.value) return
  configLoading.value = true
  try {
    const data = await request<Template>(`/staff/shipping/templates/${encodeURIComponent(item.id)}`, {}, props.token)
    templateId.value = data.id; templateVersion.value = data.version; regionCodes.value = data.regions.join(', ')
    baseFen.value = data.base_fen; freeFen.value = data.free_threshold_fen; eligibleSkus.value = data.eligible_sku_ids.join(', ')
  } catch (error) { message.value = errorText(error) }
  finally { configLoading.value = false }
}
async function selectManagedPoint(item: ManagedPoint) {
  if (!canReadPickup.value) return
  configLoading.value = true
  try {
    const data = await request<ManagedPoint>(`/staff/pickup-points/${encodeURIComponent(item.id)}`, {}, props.token)
    pointId.value = data.id; pointVersion.value = data.version; address.value = data.address
    contact.value = data.contact; hoursJson.value = JSON.stringify(data.hours, null, 2)
    pointSkus.value = data.eligible_sku_ids.join(', '); pointActive.value = data.active
  } catch (error) { message.value = errorText(error) }
  finally { configLoading.value = false }
}
</script>

<template>
  <section v-if="canReadStock || canWriteStock || canWriteShipping || canWritePickup || canReadShipping || canReadPickup" class="admin-workspace fulfillment-admin">
    <div class="admin-workspace-head"><div><span class="admin-overline">FULFILLMENT</span><h2>{{ mode === 'stock' ? '库存查询' : mode === 'shipping' ? '配送规则' : '自提网络' }}</h2></div><div class="admin-view-switch" aria-label="库存配送任务视图"><button v-if="canReadStock" type="button" :class="{ active: mode === 'stock' }" @click="mode = 'stock'">库存</button><button v-if="canReadShipping || canWriteShipping" type="button" :class="{ active: mode === 'shipping' }" @click="mode = 'shipping'">配送模板</button><button v-if="canReadPickup || canWritePickup" type="button" :class="{ active: mode === 'pickup' }" @click="mode = 'pickup'">自提点</button></div></div>
    <p v-if="message" class="notice" role="status">{{ message }}</p>
    <div v-if="mode === 'stock' && canReadStock" class="admin-stock-layout"><section class="admin-surface"><div class="admin-surface-head"><div><span class="admin-overline">INVENTORY LOOKUP</span><h3>查询库存</h3></div></div><form class="admin-search-form" @submit.prevent="loadStock()"><label>SKU ID<input v-model="skuId" required maxlength="100" placeholder="输入 SKU ID"></label><button :disabled="stockLoading">{{ stockLoading ? '查询中…' : '查询' }}</button></form><p v-if="stockLoading" role="status">正在加载库存…</p><p v-else-if="!stock" class="admin-empty">查询后查看可用量、预占和库存流水</p><template v-if="stock"><div class="admin-stat-grid"><div><span>可用</span><strong>{{ stock.available }}</strong></div><div><span>预占</span><strong>{{ stock.reserved }}</strong></div><div><span>版本</span><strong>{{ stock.version }}</strong></div></div><div class="admin-status-line"><span :class="['admin-status', stock.available > 0 ? 'is-live' : 'is-muted']">{{ stock.stock_status }}</span><span>SKU {{ stock.sku_id }}</span></div></template></section><section v-if="stock" class="admin-surface"><div class="admin-surface-head"><div><span class="admin-overline">RECENT ACTIVITY</span><h3>库存流水</h3></div></div><p v-if="!stock.recent_ledger.length" class="admin-empty">暂无流水</p><div v-else class="admin-record-list"><div v-for="item in stock.recent_ledger" :key="item.id" class="admin-record"><span class="admin-record-main"><strong>{{ item.kind }}</strong><small>流水 {{ item.id }}</small></span><span>在库 {{ item.delta_on_hand > 0 ? '+' : '' }}{{ item.delta_on_hand }} · 预占 {{ item.delta_reserved > 0 ? '+' : '' }}{{ item.delta_reserved }}</span></div></div></section></div>
    <div v-if="mode === 'stock' && canWriteStock && canReadStock && stock" class="admin-action-grid"><details class="admin-surface admin-action-card"><summary><span><span class="admin-overline">STOCK ACTION</span><strong>登记入库</strong></span><span aria-hidden="true">↗</span></summary><form @submit.prevent="receiveStock"><label>入库数量<input v-model.number="quantity" type="number" min="1" required></label><label>来源业务编号<input v-model="reference" maxlength="200" required></label><div class="admin-form-actions"><button :disabled="busy">提交入库</button></div></form></details><details class="admin-surface admin-action-card"><summary><span><span class="admin-overline">CONTROLLED CHANGE</span><strong>库存调整</strong></span><span aria-hidden="true">↗</span></summary><form @submit.prevent="adjustStock"><label>调整数量（可为负）<input v-model.number="delta" type="number" required></label><label>原因<input v-model="reason" maxlength="200" required></label><label>审批编号<input v-model="reference" maxlength="200" required></label><div class="admin-form-actions"><button :disabled="busy">提交调整</button></div></form></details></div>
    <div v-if="mode === 'shipping'" class="admin-config-layout"><section v-if="canReadShipping" class="admin-surface"><div class="admin-surface-head"><div><span class="admin-overline">DELIVERY RULES</span><h3>配送模板</h3></div><button class="secondary" :disabled="configLoading" @click="loadTemplates(1)">刷新</button></div><p v-if="configLoading" role="status">正在加载…</p><p v-if="!templates.length" class="admin-empty">读取模板后查看配送区域与运费</p><div v-else class="admin-record-list"><button v-for="item in templates" :key="item.id" class="admin-record" type="button" @click="selectTemplate(item)"><span class="admin-record-main"><strong>模板 {{ item.id }}</strong><small>版本 {{ item.version }} · {{ item.regions.length }} 个区域</small></span><span>基础运费 ¥{{ (item.base_fen / 100).toFixed(2) }}</span><span class="admin-record-arrow" aria-hidden="true">↗</span></button></div><div v-if="templates.length" class="pager"><button class="secondary" :disabled="templatePage <= 1 || configLoading" @click="loadTemplates(templatePage - 1)">上一页</button><span>{{ templatePage }}</span><button class="secondary" :disabled="!templateHasNext || configLoading" @click="loadTemplates(templatePage + 1)">下一页</button></div></section><section v-if="canWriteShipping" class="admin-surface admin-config-editor"><span class="admin-overline">{{ templateId ? 'EDIT RULE' : 'NEW RULE' }}</span><h3>{{ templateId ? `编辑模板 ${templateId}` : '建立配送规则' }}</h3><p v-if="templateId">当前模板 ID {{ templateId }}，版本 {{ templateVersion }}</p><form @submit.prevent="templateId ? updateTemplate() : createTemplate()"><div class="admin-field-grid"><label>区域编码（逗号分隔）<input v-model="regionCodes" required></label><label>适用 SKU ID（逗号分隔）<input v-model="eligibleSkus"></label><label>基础运费（分）<input v-model.number="baseFen" type="number" min="0" required></label><label>包邮门槛（分）<input v-model.number="freeFen" type="number" min="0" required></label></div><div class="admin-form-actions"><button :disabled="busy">{{ templateId ? '保存修改' : '创建模板' }}</button><button v-if="templateId" type="button" class="secondary" :disabled="busy" @click="resetTemplate">新建模板</button></div></form></section></div>
    <div v-if="mode === 'pickup'" class="admin-config-layout"><section v-if="canReadPickup" class="admin-surface"><div class="admin-surface-head"><div><span class="admin-overline">PICKUP NETWORK</span><h3>自提点</h3></div><button class="secondary" :disabled="configLoading" @click="loadManagedPoints(1)">刷新点位</button></div><p v-if="!managedPoints.length" class="admin-empty">读取点位后查看当前状态</p><div v-else class="admin-record-list"><button v-for="item in managedPoints" :key="item.id" class="admin-record" type="button" @click="selectManagedPoint(item)"><span class="admin-record-main"><strong>{{ item.address }}</strong><small>ID {{ item.id }} · 版本 {{ item.version }}</small></span><span :class="['admin-status', item.active ? 'is-live' : 'is-muted']">{{ item.active ? '启用' : '停用' }}</span><span class="admin-record-arrow" aria-hidden="true">↗</span></button></div><div v-if="managedPoints.length" class="pager"><button class="secondary" :disabled="pointPage <= 1 || configLoading" @click="loadManagedPoints(pointPage - 1)">上一页</button><span>{{ pointPage }}</span><button class="secondary" :disabled="!pointHasNext || configLoading" @click="loadManagedPoints(pointPage + 1)">下一页</button></div></section><section v-if="canWritePickup" class="admin-surface admin-config-editor"><span class="admin-overline">{{ pointId ? 'EDIT LOCATION' : 'NEW LOCATION' }}</span><h3>{{ pointId ? `编辑自提点 ${pointId}` : '建立自提点' }}</h3><p v-if="pointId">当前点位 ID {{ pointId }}，版本 {{ pointVersion }}</p><form @submit.prevent="pointId ? updatePoint() : createPoint()"><div class="admin-field-grid"><label class="admin-wide">地址<input v-model="address" required></label><label>联系信息<input v-model="contact" required></label><label>适用 SKU ID（逗号分隔）<input v-model="pointSkus"></label><label class="admin-wide">营业时间（JSON）<textarea v-model="hoursJson" required></textarea></label><label class="check"><input v-model="pointActive" type="checkbox">启用点位</label></div><div class="admin-form-actions"><button :disabled="busy">{{ pointId ? '保存修改' : '创建自提点' }}</button><button v-if="pointId" type="button" class="secondary" :disabled="busy" @click="resetPoint">新建点位</button></div></form></section><section v-if="canWritePickup" class="admin-surface admin-pickup-lookup"><div class="admin-surface-head"><div><span class="admin-overline">CUSTOMER VIEW</span><h3>可用自提点</h3></div><button type="button" class="secondary" :disabled="pointsLoading" @click="loadPoints(1)">查询</button></div><p v-if="pointsLoading" role="status">正在加载…</p><p v-if="pointsError" role="alert">{{ pointsError }}</p><p v-else-if="!pointsLoading && !points.length" class="admin-empty">按右侧 SKU 条件查询</p><div v-else class="admin-record-list"><div v-for="point in points" :key="point.id" class="admin-record"><span class="admin-record-main"><strong>{{ point.address }}</strong><small>ID {{ point.id }} · 版本 {{ point.version }}</small></span></div></div><div v-if="points.length" class="pager"><button class="secondary" :disabled="pointsLoading || pointsPage <= 1" @click="loadPoints(pointsPage - 1)">上一页</button><span>{{ pointsPage }}</span><button class="secondary" :disabled="pointsLoading || !pointsHasNext" @click="loadPoints(pointsPage + 1)">下一页</button></div></section></div>
  </section>
</template>
