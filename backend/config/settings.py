import os
import json
from pathlib import Path
from urllib.parse import urlparse

BASE_DIR = Path(__file__).resolve().parent.parent
APP_ENV = os.getenv("APP_ENV", "development")
if APP_ENV not in {"development", "staging", "production"}:
    raise RuntimeError("APP_ENV must be development, staging or production")
DEBUG = APP_ENV == "development" and os.getenv("DJANGO_DEBUG", "0") == "1"
SECRET_KEY = os.getenv("DJANGO_SECRET_KEY", "")
if APP_ENV != "development" and (len(SECRET_KEY) < 32 or SECRET_KEY.startswith("dev-")):
    raise RuntimeError("A non-default DJANGO_SECRET_KEY is required")
if not SECRET_KEY:
    if APP_ENV != "development":
        raise RuntimeError("DJANGO_SECRET_KEY is required")
    SECRET_KEY = "dev-only-insecure-change-before-deploy"
allowed_hosts_raw = os.getenv("DJANGO_ALLOWED_HOSTS")
if APP_ENV != "development" and not allowed_hosts_raw:
    raise RuntimeError("Explicit DJANGO_ALLOWED_HOSTS required")
ALLOWED_HOSTS = [x.strip() for x in (allowed_hosts_raw or "localhost,127.0.0.1").split(",") if x.strip()]
if APP_ENV != "development" and (not ALLOWED_HOSTS or "*" in ALLOWED_HOSTS):
    raise RuntimeError("Explicit DJANGO_ALLOWED_HOSTS required")

INSTALLED_APPS = ["django.contrib.auth", "django.contrib.contenttypes", "rest_framework", "foundation", "identity", "staff", "inventory", "shipping", "catalog"]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "config.security.ApiQueryLimitsMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]
ROOT_URLCONF = "config.urls"
TEMPLATES = []
WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

database_url = urlparse(os.getenv("DATABASE_URL", "postgresql://demo:demo@localhost:5432/demo"))
if database_url.scheme not in {"postgres", "postgresql"} or not database_url.hostname or not database_url.path.strip("/"):
    raise RuntimeError("DATABASE_URL must be a PostgreSQL URL")
if APP_ENV != "development" and (database_url.password in {None, "demo", "postgres"} or database_url.hostname in {"localhost", "127.0.0.1"}):
    raise RuntimeError("Use a private database endpoint and non-default credentials")
DATABASES = {"default": {
    "ENGINE": "django.db.backends.postgresql", "NAME": database_url.path.lstrip("/"),
    "USER": database_url.username, "PASSWORD": database_url.password,
    "HOST": database_url.hostname, "PORT": database_url.port or 5432,
    "CONN_MAX_AGE": 60,
}}
REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")
redis_parts = urlparse(REDIS_URL)
if redis_parts.scheme not in {"redis", "rediss"} or not redis_parts.hostname:
    raise RuntimeError("REDIS_URL must be a Redis URL")
if APP_ENV != "development" and redis_parts.hostname in {"localhost", "127.0.0.1"}:
    raise RuntimeError("Use a private Redis endpoint")

REST_FRAMEWORK = {
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_PAGINATION_CLASS": "config.security.BoundedPageNumberPagination",
    "PAGE_SIZE": 20,
}
DATA_UPLOAD_MAX_MEMORY_SIZE = 1024 * 1024
FILE_UPLOAD_MAX_MEMORY_SIZE = 1024 * 1024
API_MAX_QUERY_BYTES = int(os.getenv("API_MAX_QUERY_BYTES", "2048"))
API_MAX_QUERY_PARAMS = int(os.getenv("API_MAX_QUERY_PARAMS", "50"))
try:
    SHIPPING_FIXTURE_PRICES_FEN = json.loads(os.getenv("SHIPPING_FIXTURE_PRICES_JSON", "{}"))
except json.JSONDecodeError as exc:
    raise RuntimeError("SHIPPING_FIXTURE_PRICES_JSON must be JSON") from exc
if not isinstance(SHIPPING_FIXTURE_PRICES_FEN, dict) or any(
    not isinstance(key, str) or not key.startswith("fixture:") or type(value) is not int or value <= 0
    for key, value in SHIPPING_FIXTURE_PRICES_FEN.items()
):
    raise RuntimeError("SHIPPING_FIXTURE_PRICES_JSON must map fixture SKUs to positive fen")
if APP_ENV != "development" and SHIPPING_FIXTURE_PRICES_FEN:
    raise RuntimeError("Shipping fixture prices are development-only")
CATALOG_ALLOWED_IMAGE_HOSTS = tuple(
    host.strip().lower() for host in os.getenv(
        "CATALOG_ALLOWED_IMAGE_HOSTS", "images.example.test" if APP_ENV == "development" else ""
    ).split(",") if host.strip()
)
if not 1 <= API_MAX_QUERY_BYTES <= 8192 or not 1 <= API_MAX_QUERY_PARAMS <= 100:
    raise RuntimeError("API query limits must be within supported bounds")
USE_TZ = True
TIME_ZONE = "Asia/Shanghai"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
SECURE_SSL_REDIRECT = APP_ENV != "development"
SESSION_COOKIE_SECURE = APP_ENV != "development"
CSRF_COOKIE_SECURE = APP_ENV != "development"
SECURE_HSTS_SECONDS = 31536000 if APP_ENV == "production" else 0
SECURE_HSTS_INCLUDE_SUBDOMAINS = APP_ENV == "production"
