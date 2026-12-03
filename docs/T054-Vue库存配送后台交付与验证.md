# T054 Vue 库存配送后台交付与验证（2026-12-02）

状态：进行中；前端/Codex 已按共享规则原子领取。T049 C 契约由用户代表产品/前端确认可本地编码；T050/T052 后端接口和本地自测待验证。T042 商品切片仍已阻塞，不计完成。本任务仅改 `frontend/vue`，uni-app 后接入范围单列。

## 页面与接口

`src/FulfillmentAdmin.vue` 接入 `/admin`，复用 A 员工登录和现行授权。`inventory.read` 显示按 SKU 的余额/预占/状态/版本及最近流水；`inventory.write` 在已查询的 SKU 版本上入库或调整。`shipping.config.write` 可创建配送模板并更新本页面刚创建的模板；`pickup.config.write` 可创建/更新本页面刚创建的点位，并按 SKU 查询公开有效点位。后台写入带 Idempotency-Key，同一报文断网后保留原键重试；401 提示重新登录，403 提示刷新权限，409 提示重新查询/核对。按钮忙时禁用，金额仅输入整数分并由服务端校验，库存和资格以服务端事实为准。历史订单配置版本不得用当前页面覆盖，后续 E/G 只读成交/履约快照。

受影响接口：GET `/staff/inventory/skus/{sku_id}`、POST `/staff/inventory/receipts`、POST `/staff/inventory/adjustments`、POST/PUT `/staff/shipping/templates[/{id}]`、POST/PUT `/staff/pickup-points[/{id}]`、GET `/pickup-points?sku_ids=...`。页面不操作库存预占/释放或订单金额；这属于服务端 E/F 编排。能力关闭或撤权时服务端拒绝写入，前端权限仅隐藏入口。

## 验证

Windows、Node 24.14.0、npm 11.9.0、Vue 3/Vite。`npm ci` PASS；`npm run typecheck` PASS；`npm run test` 11/11 PASS（含 C 组件无权限隐藏入口、服务端版本与同键断网重试）；`npm run build` PASS；`npm run test:e2e` Edge 390×844 A 回归 PASS。项目根目录无 Git 元数据，无法记录提交号。真实 HTTP 使用 `curl.exe --noproxy '*'`：GET `/inventory/skus/fixture:sku-1/availability` 200 且 UNAVAILABLE/版本0；GET `/staff/inventory/skus/fixture:sku-1` 无令牌 401；POST `/staff/shipping/templates` 无令牌 401；GET `/pickup-points` 未带 SKU 422。未对真实数据库写入配置。

## 未完成与解阻

当前没有受控员工账号和真实 SKU/区域/点位数据，不能做页面经真实后台的正常写入、403撤权、409旧版本、同键重放和断网恢复联调；组件模拟不算 HTTP 联调。C 契约未提供后台模板列表/详情及停用自提点读取，页面只能安全更新本会话刚创建的完整配置；已有配置的安全编辑需要后端 T052 补管理读取契约/接口并由产品确认展示口径。适用独立 L1 T055 未执行，C 切片 DoD 不计通过。S0-03 订单库存链路需 E 交付，当前未具备条件。

## 2026-12-02 C 后端补齐后续做

用户报告 T052 管理读取及受控夹具已交付，复核后恢复 T054。`src/FulfillmentAdmin.vue` 新增员工模板和点位列表/详情读取，含停用点位，选择后以服务端完整字段和版本预填更新表单；公开点位仍只展示新单可用点位。页面权限使用 `shipping.config.read` / `pickup.config.read` 分开控制；服务端逐次授权为最终事实。新增组件定向测试覆盖停用点位管理可见及详情当前版本。

验证：Windows/Node 24.14.0/npm 11.9.0，Vue 3/Vite，Docker nginx。`npm ci` 本轮 PASS；`npm run typecheck` PASS；`npm run test` 14/14 PASS；`npm run build` PASS；`npm run test:e2e` Edge A 回归 PASS。受控 B/C 员工 Edge 实际浏览器查询模板和停用点位、选择详情预填 PASS；浏览器创建测试点位并停用 PASS，测试数据标记 `T054 本地页面验证点位`，仅留本地数据库且为停用状态，不作为正式经营配置。HTTP 员工模板/点位列表 200，包含两个点位且停用点位可见；用错误版本 PUT 得 409 VERSION_OR_REGION_CONFLICT。第一次旧版本验证误带只读 `id` 得 422 INVALID_INPUT，修正请求体后复测 409，未改配置。凭证从后端 `.local` 本机文件读取，未输出或入库；项目根目录无 Git 元数据。

Vue C 自测范围可交独立测试。T055 L1 未执行；库存真实入库/调整的浏览器正常写入、实际撤权 403、断网后原键重放与 E 订单跨域 S0-03 未作为本轮通过，适用 L1 和 E 交付后继续。uni-app 后接入，不能将 Vue 通过写成小程序通过。新增读取契约的产品/前端正式会签仍需产品确认。
