# T000 最小后端工程

Python 3.12、Django/DRF、PostgreSQL 与 Redis。开发环境执行：

```powershell
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt
docker compose up -d
.venv/Scripts/python manage.py migrate
.venv/Scripts/python manage.py runserver
```

也可用 `docker compose up --build -d` 启动全套服务，再执行 `docker compose exec app python manage.py migrate`。Compose 中数据库、Redis 和 Django 仅在容器网络开放；开发代理绑定本机 `127.0.0.1:8080`。本机运行 Django 时需另备本机私有数据库与 Redis。

`deploy/nginx.conf` 对 IP 设置连接数和请求速率上限，并限制请求体和超时。当前是开发入口，未配置公网 TLS、CDN/WAF 或可信代理 IP；上线前须由 T271 接入实际边缘防护、证书和网络策略。敏感路径限流仅是预设，业务接口落地后 T272 应按账号、动作及真实负载调整，并验证误拦截。不要信任客户端传入的 `X-Forwarded-For` 作为身份或资金事实。

配置从环境变量读取，参考 `.env.example`；文件不会自动加载。预发/生产须提供独立密钥、私网数据库及 Redis 地址、明确的 `DJANGO_ALLOWED_HOSTS`，关闭 DEBUG。`migrate` 可重复执行；回滚使用 `python manage.py migrate <app> <previous_migration>`，实际执行前需审查数据影响并备份。当前只包含 Django 内置 auth/contenttypes 迁移，不含业务表。

`GET /api/v1/health/live/` 返回进程存活；`GET /api/v1/health/ready/` 检查 PostgreSQL 与 Redis，依赖不可用时返回 503。健康接口不提供交易事实。

业务接口契约、唯一键、状态机和事务事件表由 T005 设计。T000 的写入责任仅限 Django 内置迁移；无业务状态或外部回执。重复迁移由 Django 迁移记录控制；启动失败时修复配置并重试，不进行资金补偿。
