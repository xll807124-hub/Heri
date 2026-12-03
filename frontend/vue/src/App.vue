<script setup lang="ts">
import { computed, ref, onMounted } from 'vue'
import { request, newKey, RequestError, type Staff, type Audit } from './api'
import CatalogAdmin from './CatalogAdmin.vue'
import FulfillmentAdmin from './FulfillmentAdmin.vue'

const token = ref(sessionStorage.getItem('staff_token') || '')
const account = ref('')
const password = ref('')
const staff = ref<Staff | null>(null)
const audits = ref<Audit[]>([])
const grantId = ref('')
const version = ref<number | null>(null)
const grantActive = ref(false)
const busy = ref(false)
const loading = ref(false)
const message = ref('')
const auditPage = ref(1)
const auditHasNext = ref(false)
const pendingGrant = ref<{ id: string; active: boolean; version: number; key: string } | null>(null)
const canManage = computed(() => staff.value?.permissions.some(p => p.code === 'staff.grant.manage') || false)
const canAudit = computed(() => staff.value?.permissions.some(p => p.code === 'audit.read') || false)
type AdminPage = 'overview' | 'access' | 'catalog' | 'inventory' | 'marketing' | 'orders' | 'payments' | 'delivery' | 'service' | 'afterSales' | 'finance'
const activePage = ref<AdminPage>('access')
const adminPages: { id: AdminPage; label: string; group: string; description: string; ready: boolean; capabilities: string[] }[] = [
  { id: 'overview', label: '工作台', group: '总览', description: '经营概览、待办和风险提醒', ready: false, capabilities: ['关键指标与统计口径', '待办事项与异常提醒', '最近操作与快捷入口'] },
  { id: 'access', label: '员工与权限', group: '基础设置', description: '当前授权、授权变更和审计记录', ready: true, capabilities: [] },
  { id: 'catalog', label: '商品与内容', group: '商品经营', description: '分类、商品、SKU 和首页内容', ready: true, capabilities: [] },
  { id: 'inventory', label: '库存与配送', group: '商品经营', description: '库存流水、运费模板和自提点', ready: true, capabilities: [] },
  { id: 'marketing', label: '营销活动', group: '交易运营', description: '活动、优惠券和使用记录', ready: false, capabilities: ['活动与优惠券列表', '规则编辑与生效时间', '领取、核销和冲突记录'] },
  { id: 'orders', label: '订单管理', group: '交易运营', description: '订单查询、详情和处理记录', ready: false, capabilities: ['按状态、时间和订单号筛选', '订单金额与商品快照', '状态时间线与操作审计'] },
  { id: 'payments', label: '支付与差异', group: '交易运营', description: '收款记录和差异处理', ready: false, capabilities: ['支付尝试与回调记录', '账实差异和待处理队列', '结果未知与人工核查'] },
  { id: 'delivery', label: '履约发货', group: '服务履约', description: '发货、自提与物流进度', ready: false, capabilities: ['待发货与待核销列表', '物流单与配送状态', '自提核销和异常记录'] },
  { id: 'service', label: '客服与评价', group: '服务履约', description: '客服会话、消息与商品评价', ready: false, capabilities: ['客服待办与消息', '评价审核与回复', '会话处理记录'] },
  { id: 'afterSales', label: '售后与退款', group: '服务履约', description: '售后受理、退款审批和异常', ready: false, capabilities: ['售后申请与验收', '退款审批与出款进度', '异常处理及凭证'] },
  { id: 'finance', label: '发票与报表', group: '数据财务', description: '发票申请、报表和导出', ready: false, capabilities: ['发票申请与开票状态', '经营报表与统计口径', '权限控制的异步导出'] },
]
const currentPage = computed(() => adminPages.find(page => page.id === activePage.value)!)
const pageGroups = ['总览', '基础设置', '商品经营', '交易运营', '服务履约', '数据财务']

function handleError(error: unknown) {
  if (error instanceof RequestError) {
    if (error.status === 401 && token.value) { logout(); message.value = '登录已失效，请重新登录'; return }
    if (error.status === 403) { void loadMe(true); message.value = '当前账号无权执行此操作，权限可能已变更'; return }
    if (error.status === 409) { message.value = '数据版本已变化，请重新获取并核对后操作'; return }
    message.value = error.message
  } else message.value = '操作失败，请稍后重试'
}
function logout() { token.value = ''; staff.value = null; audits.value = []; pendingGrant.value = null; sessionStorage.removeItem('staff_token') }
async function loadMe(preserveMessage = false) {
  if (!token.value) return
  loading.value = true
  try { staff.value = await request<Staff>('/staff/me', {}, token.value); if (!preserveMessage) message.value = '' }
  catch (error) { handleError(error) }
  finally { loading.value = false }
}
async function login() {
  if (busy.value || !account.value.trim() || !password.value) return
  busy.value = true; message.value = ''
  try {
    const result = await request<{ access_token: string }>('/staff/sessions', { method: 'POST', headers: { 'Idempotency-Key': newKey() }, body: JSON.stringify({ account: account.value.trim(), password: password.value }) })
    token.value = result.access_token; sessionStorage.setItem('staff_token', token.value); password.value = ''; await loadMe()
  } catch (error) { handleError(error) }
  finally { busy.value = false }
}
async function changeGrant() {
  if (busy.value || !canManage.value || !grantId.value.trim() || !version.value || version.value < 1) return
  busy.value = true; message.value = ''
  try {
    const draft = { id: grantId.value.trim(), active: grantActive.value, version: version.value }
    if (pendingGrant.value && (pendingGrant.value.id !== draft.id || pendingGrant.value.active !== draft.active || pendingGrant.value.version !== draft.version)) { message.value = '上次提交结果尚未确认，请先用原内容重试或刷新权限后核对'; return }
    const operation = pendingGrant.value || { ...draft, key: newKey() }
    pendingGrant.value = operation
    const result = await request<{ version: number; active: boolean }>(`/staff/grants/${encodeURIComponent(operation.id)}`, { method: 'PUT', headers: { 'Idempotency-Key': operation.key }, body: JSON.stringify({ active: operation.active, version: operation.version }) }, token.value)
    pendingGrant.value = null; version.value = result.version; await loadMe(true); message.value = `授权已${result.active ? '启用' : '停用'}，当前版本 ${result.version}`
  } catch (error) { if (error instanceof RequestError && error.status === 0) message.value = '授权结果尚未确认；恢复连接后请用原内容重试'; else { pendingGrant.value = null; handleError(error) } }
  finally { busy.value = false }
}
async function loadAudit(page = 1) {
  if (!canAudit.value) return
  loading.value = true; message.value = ''
  try {
    const data = await request<{ items: Audit[]; has_next: boolean }>(`/staff/audit?page=${page}&page_size=20`, {}, token.value)
    audits.value = data.items; auditPage.value = page; auditHasNext.value = data.has_next
  } catch (error) { handleError(error) }
  finally { loading.value = false }
}
onMounted(() => { if (token.value) void loadMe() })
</script>

<template>
  <main class="shell admin-shell">
    <header class="admin-topbar"><div class="admin-brand"><span class="admin-brand-mark">栖</span><div><strong>栖禾运营</strong><small>HERI OPERATIONS</small></div></div><div class="admin-top-actions"><a href="/">查看商城 ↗</a><button v-if="token" class="secondary" @click="logout">退出登录</button></div></header>
    <p v-if="message" class="notice" role="status">{{ message }}</p>
    <section v-if="!token" class="admin-login-view"><div class="admin-login-intro"><span class="eyebrow">STAFF ACCESS</span><h1>欢迎回来</h1><p>登录后继续管理商品、库存与运营事务。</p></div><div class="panel login"><h2>员工登录</h2><form @submit.prevent="login"><label>账号<input v-model="account" autocomplete="username" required></label><label>密码<input v-model="password" type="password" autocomplete="current-password" required></label><button :disabled="busy">{{ busy ? '登录中…' : '登录' }}</button></form></div></section>
    <div v-else class="admin-layout"><nav class="admin-nav" aria-label="后台功能导航"><div class="admin-nav-home"><span>工作空间</span><small>选择要处理的业务</small></div><div v-for="group in pageGroups" :key="group" class="admin-nav-group"><p>{{ group }}</p><button v-for="page in adminPages.filter(item => item.group === group)" :key="page.id" type="button" :class="{ selected: activePage === page.id }" :aria-current="activePage === page.id ? 'page' : undefined" @click="activePage = page.id"><span>{{ page.label }}</span><span v-if="!page.ready" class="nav-soon">稍后</span></button></div></nav><div class="admin-content"><div class="admin-page-heading"><div><span class="eyebrow">{{ currentPage.group }}</span><h1>{{ currentPage.label }}</h1></div><span class="admin-page-index">{{ String(adminPages.findIndex(page => page.id === activePage) + 1).padStart(2, '0') }} / {{ adminPages.length }}</span></div>
      <section v-if="activePage === 'overview'" class="admin-overview"><div class="admin-overview-hero"><span class="admin-overline">TODAY'S WORKSPACE</span><h2>从重要的事开始</h2><p>选择一个业务区域，查看当前记录并继续处理。</p></div><div class="admin-overview-grid"><button v-for="page in adminPages.filter(item => item.id !== 'overview')" :key="page.id" type="button" @click="activePage = page.id"><span class="admin-overline">{{ page.group }}</span><strong>{{ page.label }}</strong><small>{{ page.ready ? '进入工作区' : '即将开放' }} ↗</small></button></div></section>
      <section v-else-if="!currentPage.ready" class="admin-roadmap"><div class="admin-roadmap-intro"><span class="admin-status is-muted">即将开放</span><h2>{{ currentPage.label }}</h2><p>{{ currentPage.description }}</p></div><div class="admin-roadmap-grid"><article v-for="(capability, index) in currentPage.capabilities" :key="capability"><span>0{{ index + 1 }}</span><h3>{{ capability }}</h3></article></div></section>
      <template v-else-if="activePage === 'access'"><div class="admin-access-grid"><section class="admin-surface admin-permission-panel"><div class="admin-surface-head"><div><span class="admin-overline">YOUR ACCESS</span><h2>当前授权</h2><p>员工 ID {{ staff?.id || '加载中…' }}</p></div><button class="secondary" :disabled="loading" @click="loadMe()">刷新权限</button></div><p v-if="loading && !staff">正在加载权限…</p><p v-else-if="staff && !staff.permissions.length" class="admin-empty">当前没有已启用的授权。</p><ul v-else class="admin-permission-grid"><li v-for="item in staff?.permissions" :key="item.id"><span class="admin-permission-icon">↗</span><strong>{{ item.code }}</strong><span>{{ item.resource_type }} / {{ item.resource_id }}</span><small>ID {{ item.id }} · 版本 {{ item.version }}</small></li></ul></section><section v-if="canManage" class="admin-surface admin-grant-panel"><span class="admin-overline">CONTROLLED ACTION</span><h2>变更授权</h2><form class="grant-form" @submit.prevent="changeGrant"><label>授权 ID<input v-model="grantId" required placeholder="输入授权 ID"></label><label>当前版本<input v-model.number="version" type="number" min="1" required placeholder="版本号"></label><label class="check"><input v-model="grantActive" type="checkbox">启用授权</label><button :disabled="busy">{{ busy ? '提交中…' : '确认变更' }}</button></form></section></div><section v-if="canAudit" class="admin-surface admin-audit-panel"><div class="admin-surface-head"><div><span class="admin-overline">ACTIVITY</span><h2>授权审计</h2></div><button class="secondary" :disabled="loading" @click="loadAudit(1)">查询记录</button></div><p v-if="loading">正在加载…</p><p v-else-if="!audits.length" class="admin-empty">{{ auditPage === 1 ? '暂无审计记录，点击查询获取。' : '本页暂无记录。' }}</p><ul v-else class="audit-list"><li v-for="item in audits" :key="item.id"><strong>{{ item.action }}</strong><span>{{ item.decision }} · {{ item.actor_type }} {{ item.actor_id }}</span><time>{{ item.created_at }}</time></li></ul><div class="pager"><button class="secondary" :disabled="loading || auditPage <= 1" @click="loadAudit(auditPage - 1)">上一页</button><span>第 {{ auditPage }} 页</span><button class="secondary" :disabled="loading || !auditHasNext" @click="loadAudit(auditPage + 1)">下一页</button></div></section></template>
      <CatalogAdmin v-else-if="staff && activePage === 'catalog'" :token="token" :staff="staff" />
      <FulfillmentAdmin v-else-if="staff && activePage === 'inventory'" :token="token" :staff="staff" />
    </div></div>
  </main>
</template>
