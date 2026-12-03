<script setup lang="ts">
import { computed, ref } from 'vue'
import { newKey, request, RequestError, type Staff } from './api'

const props = defineProps<{ token: string; staff: Staff }>()
const canWrite = computed(() => props.staff.permissions.some(p => p.code === 'catalog.write' && p.active))
const canCost = computed(() => props.staff.permissions.some(p => p.code === 'catalog.cost.write' && p.active))
const canRead = computed(() => props.staff.permissions.some(p => p.code === 'catalog.read' && p.active))
const canReadHome = computed(() => props.staff.permissions.some(p => p.code === 'content.read' && p.active))
const canWriteHome = computed(() => props.staff.permissions.some(p => p.code === 'content.write' && p.active))
const mode = ref<'browse' | 'create' | 'home'>(canRead.value ? 'browse' : canWrite.value ? 'create' : 'home')
const editor = ref<'category' | 'product' | ''>('')
type CategoryRow = { id: string; title: string; visible: boolean; version: number }
type ProductRow = { id: string; title: string; status: string; version: number; category_id: string; images?: string[]; description?: string; after_sale_summary?: string; skus?: { id: string; sku_code: string; spec: string; price_fen: number; price_version: number; cost_fen?: number }[] }
type Banner = { image_url: string; target_type: string; target_id: number; starts_at: string; ends_at: string }
type HomeConfig = { banners: Banner[]; featured_product_ids: number[]; config_version: number }
const categoryRows = ref<CategoryRow[]>([])
const productRows = ref<ProductRow[]>([])
const selectedProduct = ref<ProductRow | null>(null)
const listLoading = ref(false)
const categoryPage = ref(1)
const productPage = ref(1)
const categoryHasNext = ref(false)
const productHasNext = ref(false)
const homeConfig = ref<HomeConfig | null>(null)
const bannersJson = ref('[]')
const featuredText = ref('')
const categoryTitle = ref('')
const categoryVisible = ref(true)
const categoryId = ref('')
const productTitle = ref('')
const imageUrl = ref('')
const description = ref('')
const afterSale = ref('')
const skuCode = ref('')
const skuSpec = ref('')
const priceFen = ref<number | null>(null)
const costFen = ref<number | null>(null)
const productId = ref('')
const productVersion = ref<number | null>(null)
const categoryEditId = ref('')
const categoryEditVersion = ref<number | null>(null)
const categoryEditTitle = ref('')
const categoryEditVisible = ref(true)
const productEditTitle = ref('')
const productEditDescription = ref('')
const productEditAfterSale = ref('')
const productEditImage = ref('')
const skuEditCode = ref('')
const skuEditSpec = ref('')
const skuEditPrice = ref<number | null>(null)
const skuEditCost = ref<number | null>(null)
const busy = ref(false)
const message = ref('')
const pending = ref<{ path: string; method: string; body: string; key: string } | null>(null)

function report(error: unknown) {
  if (error instanceof RequestError) {
    message.value = error.status === 401 ? '会话已失效，请重新登录。' : error.status === 403 ? '当前权限不足或已撤销，请刷新授权。' : error.status === 409 ? '版本或配置已变化，请核对后重新提交。' : error.message
  } else message.value = '请求失败，请重试。'
}
async function submit(path: string, method: string, payload: object, done: (result: { id?: string; version?: number; status?: string; config_version?: number }) => void) {
  if (busy.value) return
  const body = JSON.stringify(payload)
  if (pending.value && (pending.value.path !== path || pending.value.method !== method || pending.value.body !== body)) {
    message.value = '上次结果未知，请先用原内容重试并核对结果。'; return
  }
  const operation = pending.value || { path, method, body, key: newKey() }
  pending.value = operation; busy.value = true; message.value = ''
  try {
    const result = await request<{ id?: string; version?: number; status?: string; config_version?: number }>(path, { method, headers: { 'Idempotency-Key': operation.key }, body }, props.token)
    pending.value = null; done(result)
  } catch (error) {
    if (error instanceof RequestError && error.status === 0) message.value = '网络中断，结果未知；恢复后用原内容重试。'
    else { pending.value = null; report(error) }
  } finally { busy.value = false }
}
function createCategory() {
  if (!canWrite.value || !categoryTitle.value.trim()) return
  void submit('/staff/categories', 'POST', { title: categoryTitle.value.trim(), visible: categoryVisible.value }, result => {
    categoryId.value = result.id || ''; message.value = `分类已创建，ID ${result.id}，版本 ${result.version}`
  })
}
function createProduct() {
  if (!canWrite.value || !canCost.value || !categoryId.value || !productTitle.value.trim() || !skuCode.value.trim() || !skuSpec.value.trim() || priceFen.value === null || costFen.value === null) return
  void submit('/staff/products', 'POST', { category_id: Number(categoryId.value), title: productTitle.value.trim(), images: imageUrl.value ? [imageUrl.value.trim()] : [], description: description.value, after_sale_summary: afterSale.value, skus: [{ sku_code: skuCode.value.trim(), spec: skuSpec.value.trim(), price_fen: priceFen.value, cost_fen: costFen.value }] }, result => {
    productId.value = result.id || ''; productVersion.value = result.version || null; message.value = `商品草稿已创建，ID ${result.id}，版本 ${result.version}`
  })
}
function changeStatus(action: 'publish' | 'unpublish') {
  if (!canWrite.value || !productId.value || !productVersion.value) return
  void submit(`/staff/products/${encodeURIComponent(productId.value)}/${action}`, 'POST', { version: productVersion.value }, result => {
    productVersion.value = result.version || null; message.value = `商品状态 ${result.status}，版本 ${result.version}`
  })
}
function updateCategory() {
  if (!canWrite.value || !categoryEditId.value || !categoryEditVersion.value || !categoryEditTitle.value.trim()) return
  void submit(`/staff/categories/${encodeURIComponent(categoryEditId.value)}`, 'PATCH', { version: categoryEditVersion.value, title: categoryEditTitle.value.trim(), visible: categoryEditVisible.value }, result => {
    categoryEditVersion.value = result.version || null; message.value = `分类已更新，版本 ${result.version}`
  })
}
function updateProductTitle() {
  if (!canWrite.value || !productId.value || !productVersion.value || !productEditTitle.value.trim()) return
  const images = productEditImage.value.trim() ? [productEditImage.value.trim(), ...(selectedProduct.value?.images?.slice(1) || [])] : (selectedProduct.value?.images?.slice(1) || [])
  void submit(`/staff/products/${encodeURIComponent(productId.value)}`, 'PATCH', { version: productVersion.value, title: productEditTitle.value.trim(), description: productEditDescription.value, after_sale_summary: productEditAfterSale.value, images }, result => {
    productVersion.value = result.version || null; message.value = `商品已更新，版本 ${result.version}`
  })
}
function updateSku() {
  if (!canWrite.value || !canCost.value || !productId.value || !productVersion.value || !skuEditCode.value.trim() || !skuEditSpec.value.trim() || skuEditPrice.value === null || skuEditCost.value === null) return
  void submit(`/staff/products/${encodeURIComponent(productId.value)}`, 'PATCH', { version: productVersion.value, skus: [{ sku_code: skuEditCode.value.trim(), spec: skuEditSpec.value.trim(), price_fen: skuEditPrice.value, cost_fen: skuEditCost.value }] }, result => {
    productVersion.value = result.version || null; message.value = `SKU 已更新，商品版本 ${result.version}；请重新读取详情核对价格版本。`
  })
}
async function loadCategories(page = 1) {
  if (!canRead.value) return
  listLoading.value = true; message.value = ''
  try {
    const data = await request<{ items: CategoryRow[]; has_next: boolean }>(`/staff/categories?page=${page}&page_size=10`, {}, props.token)
    categoryRows.value = data.items; categoryPage.value = page; categoryHasNext.value = data.has_next
  } catch (error) { report(error) }
  finally { listLoading.value = false }
}
async function loadProducts(page = 1) {
  if (!canRead.value) return
  listLoading.value = true; message.value = ''
  try {
    const data = await request<{ items: ProductRow[]; has_next: boolean }>(`/staff/products?page=${page}&page_size=10`, {}, props.token)
    productRows.value = data.items; productPage.value = page; productHasNext.value = data.has_next
  } catch (error) { report(error) }
  finally { listLoading.value = false }
}
function selectCategory(item: CategoryRow) {
  categoryEditId.value = item.id; categoryEditVersion.value = item.version; categoryEditTitle.value = item.title; categoryEditVisible.value = item.visible; categoryId.value = item.id
}
async function selectProduct(item: ProductRow) {
  if (!canRead.value) return
  listLoading.value = true
  try {
    selectedProduct.value = await request<ProductRow>(`/staff/products/${encodeURIComponent(item.id)}`, {}, props.token)
    productId.value = selectedProduct.value.id; productVersion.value = selectedProduct.value.version; productEditTitle.value = selectedProduct.value.title
    productEditDescription.value = selectedProduct.value.description || ''; productEditAfterSale.value = selectedProduct.value.after_sale_summary || ''; productEditImage.value = selectedProduct.value.images?.[0] || ''
    const firstSku = selectedProduct.value.skus?.[0]
    skuEditCode.value = firstSku?.sku_code || ''; skuEditSpec.value = firstSku?.spec || ''; skuEditPrice.value = firstSku?.price_fen ?? null; skuEditCost.value = firstSku?.cost_fen ?? null
  } catch (error) { report(error) }
  finally { listLoading.value = false }
}
async function loadHome() {
  if (!canReadHome.value) return
  listLoading.value = true
  try {
    homeConfig.value = await request<HomeConfig>('/staff/home', {}, props.token)
    bannersJson.value = JSON.stringify(homeConfig.value.banners, null, 2)
    featuredText.value = homeConfig.value.featured_product_ids.join(', ')
  } catch (error) { report(error) }
  finally { listLoading.value = false }
}
function saveHome() {
  if (!canWriteHome.value || !homeConfig.value) return
  let banners: Banner[]
  try { banners = JSON.parse(bannersJson.value) as Banner[]; if (!Array.isArray(banners)) throw Error('array required') }
  catch { message.value = '轮播配置必须是 JSON 数组。'; return }
  const featuredIds = featuredText.value.split(',').map(item => item.trim()).filter(Boolean).map(Number)
  if (featuredIds.some(id => !Number.isSafeInteger(id) || id < 1)) { message.value = '精选商品 ID 必须是正整数。'; return }
  void submit('/staff/home', 'PUT', { version: homeConfig.value.config_version, banners, featured_product_ids: featuredIds }, result => {
    homeConfig.value = { banners, featured_product_ids: featuredIds, config_version: result.config_version || 0 }
    message.value = `首页配置已保存，版本 ${result.config_version}`
  })
}
</script>

<template>
  <section class="admin-workspace catalog-admin">
    <div class="admin-workspace-head"><div><span class="admin-overline">MERCHANDISE</span><h2>{{ mode === 'browse' ? '目录浏览' : mode === 'create' ? '创建商品' : '首页陈列' }}</h2></div><div class="admin-view-switch" aria-label="商品任务视图"><button v-if="canRead" type="button" :class="{ active: mode === 'browse' }" @click="mode = 'browse'">商品目录</button><button v-if="canWrite" type="button" :class="{ active: mode === 'create' }" @click="mode = 'create'">新建商品</button><button v-if="canReadHome" type="button" :class="{ active: mode === 'home' }" @click="mode = 'home'">首页内容</button></div></div>
    <p v-if="message" role="status" class="notice">{{ message }}</p>
    <div v-if="mode === 'browse' && canRead" class="admin-collection-grid">
      <section class="admin-surface"><div class="admin-surface-head"><div><span class="admin-overline">01 / CATEGORY</span><h3>分类</h3></div><button class="secondary" :disabled="listLoading" @click="loadCategories(1)">刷新分类</button></div><p v-if="listLoading" role="status">正在加载…</p><p v-else-if="!categoryRows.length" class="admin-empty">选择“刷新分类”查看分类</p><div v-else class="admin-record-list"><button v-for="item in categoryRows" :key="item.id" class="admin-record" type="button" @click="selectCategory(item); editor = 'category'"><span class="admin-record-main"><strong>{{ item.title }}</strong><small>ID {{ item.id }} · 版本 {{ item.version }}</small></span><span :class="['admin-status', item.visible ? 'is-live' : 'is-muted']">{{ item.visible ? '可见' : '隐藏' }}</span><span class="admin-record-arrow" aria-hidden="true">↗</span></button></div><div v-if="categoryRows.length" class="pager"><button class="secondary" :disabled="categoryPage <= 1 || listLoading" @click="loadCategories(categoryPage - 1)">上一页</button><span>{{ categoryPage }}</span><button class="secondary" :disabled="!categoryHasNext || listLoading" @click="loadCategories(categoryPage + 1)">下一页</button></div></section>
      <section class="admin-surface"><div class="admin-surface-head"><div><span class="admin-overline">02 / PRODUCT</span><h3>商品</h3></div><button class="secondary" :disabled="listLoading" @click="loadProducts(1)">刷新商品</button></div><p v-if="!productRows.length" class="admin-empty">选择“刷新商品”查看商品</p><div v-else class="admin-record-list"><button v-for="item in productRows" :key="item.id" class="admin-record" type="button" @click="selectProduct(item); editor = 'product'"><span class="admin-record-main"><strong>{{ item.title }}</strong><small>ID {{ item.id }} · 版本 {{ item.version }}</small></span><span :class="['admin-status', item.status === 'PUBLISHED' ? 'is-live' : 'is-muted']">{{ item.status }}</span><span class="admin-record-arrow" aria-hidden="true">↗</span></button></div><div v-if="productRows.length" class="pager"><button class="secondary" :disabled="productPage <= 1 || listLoading" @click="loadProducts(productPage - 1)">上一页</button><span>{{ productPage }}</span><button class="secondary" :disabled="!productHasNext || listLoading" @click="loadProducts(productPage + 1)">下一页</button></div></section>
    </div>
    <section v-if="mode === 'browse' && editor === 'category' && canWrite" class="admin-surface admin-editor"><div class="admin-surface-head"><div><span class="admin-overline">EDIT CATEGORY</span><h3>{{ categoryEditTitle }}</h3></div><button class="secondary" type="button" @click="editor = ''">收起</button></div><form @submit.prevent="updateCategory"><div class="admin-field-grid"><label>分类 ID<input v-model="categoryEditId" type="number" min="1" required></label><label>当前版本<input v-model.number="categoryEditVersion" type="number" min="1" required></label><label>分类名称<input v-model="categoryEditTitle" maxlength="100" required></label><label class="check"><input v-model="categoryEditVisible" type="checkbox">对外可见</label></div><div class="admin-form-actions"><button :disabled="busy">保存分类</button></div></form></section>
    <section v-if="mode === 'browse' && editor === 'product' && selectedProduct" class="admin-surface admin-editor"><div class="admin-surface-head"><div><span class="admin-overline">PRODUCT DETAIL</span><h3>{{ selectedProduct.title }}</h3><p>ID {{ selectedProduct.id }} · {{ selectedProduct.status }} · 版本 {{ selectedProduct.version }}</p></div><button class="secondary" type="button" @click="editor = ''">收起</button></div><div class="admin-product-facts"><span>分类 {{ selectedProduct.category_id }}</span><span>SKU {{ selectedProduct.skus?.length || 0 }} 项</span><span v-for="item in selectedProduct.skus" :key="item.id">{{ item.spec }} · ¥{{ (item.price_fen / 100).toFixed(2) }}</span></div><div v-if="canWrite" class="admin-editor-grid"><form @submit.prevent="updateProductTitle"><h4>商品资料</h4><div class="admin-field-grid"><label>商品 ID<input v-model="productId" type="number" min="1" required></label><label>当前版本<input v-model.number="productVersion" type="number" min="1" required></label><label>名称<input v-model="productEditTitle" maxlength="200" required></label><label>主图 HTTPS 地址<input v-model="productEditImage" type="url"></label><label class="admin-wide">描述<textarea v-model="productEditDescription" maxlength="10000"></textarea></label><label class="admin-wide">售后说明<textarea v-model="productEditAfterSale" maxlength="500"></textarea></label></div><div class="admin-form-actions"><button :disabled="busy">保存资料</button></div></form><div class="admin-editor-side"><form v-if="canCost" @submit.prevent="updateSku"><h4>SKU 与价格</h4><label>SKU 编码<input v-model="skuEditCode" required></label><label>规格<input v-model="skuEditSpec" required></label><div class="admin-field-grid"><label>售价（分）<input v-model.number="skuEditPrice" type="number" min="1" required></label><label>成本（分）<input v-model.number="skuEditCost" type="number" min="0" required></label></div><div class="admin-form-actions"><button :disabled="busy">保存 SKU</button></div></form><form @submit.prevent="changeStatus('publish')"><h4>上架状态</h4><p>操作前请核对商品版本。</p><div class="admin-form-actions"><button :disabled="busy">上架</button><button type="button" class="secondary" :disabled="busy" @click="changeStatus('unpublish')">下架</button></div></form></div></div></section>
    <div v-if="mode === 'create' && canWrite" class="admin-create-grid"><section class="admin-surface"><span class="admin-overline">STEP 01</span><h3>建立分类</h3><form @submit.prevent="createCategory"><label>分类名称<input v-model="categoryTitle" maxlength="100" required placeholder="例如：居家美学"></label><label class="check"><input v-model="categoryVisible" type="checkbox">对外可见</label><div class="admin-form-actions"><button :disabled="busy">创建分类</button></div></form></section><section v-if="canCost" class="admin-surface"><span class="admin-overline">STEP 02</span><h3>新建商品草稿</h3><form @submit.prevent="createProduct"><div class="admin-field-grid"><label>分类 ID<input v-model="categoryId" type="number" min="1" required></label><label>商品名称<input v-model="productTitle" maxlength="200" required></label><label>图片 HTTPS 地址<input v-model="imageUrl" type="url" placeholder="https://..."></label><label>SKU 编码<input v-model="skuCode" required></label><label>规格<input v-model="skuSpec" required></label><label>售价（分）<input v-model.number="priceFen" type="number" min="1" required></label><label>成本（分）<input v-model.number="costFen" type="number" min="0" required></label><label class="admin-wide">商品描述<textarea v-model="description" maxlength="10000"></textarea></label><label class="admin-wide">售后说明<textarea v-model="afterSale" maxlength="500"></textarea></label></div><div class="admin-form-actions"><button :disabled="busy">创建草稿</button></div></form></section></div>
    <section v-if="mode === 'home' && canReadHome" class="admin-surface admin-home-editor"><div class="admin-surface-head"><div><span class="admin-overline">STOREFRONT</span><h3>首页内容</h3></div><button type="button" class="secondary" :disabled="listLoading" @click="loadHome">读取配置</button></div><div v-if="homeConfig" class="admin-home-layout"><div class="admin-home-preview"><span class="admin-overline">当前版本 {{ homeConfig.config_version }}</span><strong>首页精选</strong><span>{{ homeConfig.featured_product_ids.length }} 件商品 · {{ homeConfig.banners.length }} 条轮播</span></div><form @submit.prevent="saveHome"><label>精选商品 ID（逗号分隔）<input v-model="featuredText"></label><label>轮播配置 JSON<textarea v-model="bannersJson" rows="8"></textarea></label><div class="admin-form-actions"><button :disabled="busy || !canWriteHome">保存首页</button></div></form></div><p v-else class="admin-empty">读取配置后可编辑首页内容</p></section>
  </section>
</template>
