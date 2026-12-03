# T049 OpenAPI 0.1.1 四条管理 GET 产品会签记录

日期：2026-12-03。会签角色：产品经理（按用户授权）。会签对象：T049-C-openapi.json 0.1.1，SHA-256 DA7ABA406162F529F43482784F4BF29A2E8507E8F54A5222489318988879E20C。范围仅限新增的配送模板、自提点员工列表和详情 GET；原 T049 写入、库存、配送公开读取及订单链路仍按各自交付和验收记录判断。

## 产品结论

**四条 GET 的业务用途、权限、返回字段和主要异常口径确认，可作为本地 C 管理页面及适用 L1 的产品依据。** 后端应补齐列表 page 的最大值后再宣称 0.1.1 与当前实现逐边界一致；前端会签、后端契约一致性检查、T049/T059 DoD 由各自责任人另行留证。本记录是产品会签，不代签其他角色，也不改 T049/T059 状态。

## 核对范围和可观察断言

- GET /staff/shipping/templates：shipping.config.read，按 ID 稳定分页；200 返回模板完整字段 id、version、regions、base_fen、free_threshold_fen、eligible_sku_ids 及 items/page/has_next、request_id；401 未登录，403 无权限或撤权，422 非法分页。
- GET /staff/shipping/templates/{id}：同一读权限并按对象 ID 校验；200 返回当前完整模板与版本，404 表示对象不存在，不泄露其他敏感配置；401/403 保留。
- GET /staff/pickup-points：pickup.config.read，管理列表包含停用及非营业点位，返回 id、version、address、hours、contact、eligible_sku_ids、active 及 items/page/has_next、request_id；401/403/422 如上。公开 GET /pickup-points 仍只给新单可选的当前点位。
- GET /staff/pickup-points/{id}：同一读权限并按对象 ID 校验；200 返回完整当前配置及 active，停用点位仍可供员工维护，404 对象不存在；401/403 保留。

正常流程为员工读取列表、打开详情、依据当前完整版本编辑；旧版本写入 409 时重读后再确认。读取不写库存、订单、资金或配置版本。模板运费和点位状态变更只影响新试算及新单资格，历史订单中的地址、点位和运费快照不得倒改；订单 E 尚未交付的提交重校和历史查询标 NOT_RUN。首期关闭的返券、换货、人工减价退款及自提争议补救凭证不因管理读取开放。正式区域、费率、点位及营业时间仍需运营发布确认。

## 核验与差异

本轮读取 0.1.1 的四个 GET operation、参数、响应、权限和引用定义；JSON 解析、四条路径/字段/状态断言及全部内部引用检查通过。与 backend/shipping/api.py（SHA-256 C48FD5F59E409E6CE1A9CEB74B3FCC0E085B700A08C1136BDA0AF102C24A47A4）和 frontend/vue/src/FulfillmentAdmin.vue（SHA-256 DB2CC82A7F32A8FA8EFEB2BB061D6D632659AB2358762ADF64CE6BF1CEC61773）静态核对，字段、权限和管理/公开可见性符合前述口径。项目根目录无 Git 元数据。本轮未运行新的 HTTP、浏览器或独立 L1；T051/T053/T055/T060 的既有独立测试结果分别见测试资产记录，不能把它们当作本次产品会签的新执行。

**待后端修订：** 0.1.1 复用的 Page 参数只声明 minimum=1；当前两个员工列表的服务端上限均为 page=1000，page=1001 返回 422。该 Page 参数也供公开点位列表使用，其服务端没有同一上限；后端应在两条员工列表 GET 上单独声明 maximum=1000，或调整共享参数和实现至一致，并在 T049/T063 留机器契约核对证据。此项未关闭前，不宣称 0.1.1 全边界一致。

待前端确认 Vue 对管理 GET 的字段、401/403/404/422 与停用点位展示；uni-app 通用消费者端仅在其适用页面交付后验证，不用它阻塞 Vue 当前范围。待后端核对 0.1.1 与实际 HTTP 响应，待测试在切片记录中保留已执行结果和未具备条件的 E 场景。产品在这些证据到位后复核 T007 全项 DoD。
