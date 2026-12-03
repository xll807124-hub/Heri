# A 切片本地接口与测试账号交接（2026-12-01）

仅限 `APP_ENV=development` 的本地 Docker Compose。用户本轮要求加载 A 接口并提供测试账号与授权数据；本记录是本地联调夹具，不是 T027/T029/T031/T035 独立 L1 或正式微信、员工账号验收。当前项目无 Git 元数据，无法给出提交号。服务镜像 manifest `sha256:c2382299e00906dfccfdd0892d888b531060f56af54f09ee001d03716ba81e38`。

入口：`http://127.0.0.1:8080/api/v1`。运行中服务：app、edge、PostgreSQL、Redis；app 经 edge 暴露，本机只绑定 127.0.0.1。实际 A 路径：`POST /auth/wechat/sessions`、`GET /me`、`GET/POST /me/addresses`、地址详情和默认切换、注销申请；`POST /staff/sessions`、`GET /staff/me`、`PUT /staff/grants/{id}`、`GET /staff/audit`。使用 `Idempotency-Key` 调用写接口。

凭据位于 `backend/.local/a-test-accounts.json`，文件被 `.gitignore` 和 `.dockerignore` 排除；不得上传仓库或复制到正式环境。`a_admin` 具 `staff.grant.manage`（employee_grant:*）与 `audit.read`（audit:*）；`a_auditor` 仅具 `audit.read`（audit:*）。本地消费者使用 `local:a-consumer` 开发微信码，账号由登录接口创建；其示例地址为“测试用户”，手机号落库 `+8613800138000`。员工密码和消费者令牌不写入本交接文档。

执行：`docker compose build app` PASS；`docker compose run --rm -v "${PWD}:/app" app python manage.py seed_a_local` PASS，创建 2 员工、3 条授权；`docker compose up -d --no-deps app edge` PASS。经本机 HTTP 入口实测：ready 200，管理员与审计员登录 201、`/staff/me` 200、审计读取 200，审计员修改授权 403；消费者本地微信登录 201、`/me` 200、建址 201、列表 200、匿名 `/me` 401。最初 Python 请求继承本机 HTTP 代理而连接失败，禁用代理直连后上述结果 PASS。`check`、`makemigrations --check --dry-run`、`migrate --check` PASS；`test identity staff foundation config --verbosity 1 --noinput` 27/27 PASS。

边界：本地微信码并非真实微信身份；未创建订单、支付、退款或发票事实。A 独立 L1 和前端实际联调 NOT_RUN；T030 前端进行中，T027/T029 由测试角色验收，T035 在页面和测试证据到位后联调。重复执行 `seed_a_local` 会拒绝覆盖既有密码及授权；如需重新生成须在受控本地库明确清理夹具。
