"""Run local B HTTP contract and fact checks against the controlled fixtures."""
import json
import uuid
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener


ROOT = Path(__file__).resolve().parents[1]
fixture = json.loads((ROOT / ".local" / "b-test-account.json").read_text(encoding="utf-8"))
a_fixture = json.loads((ROOT / ".local" / "a-test-accounts.json").read_text(encoding="utf-8"))
base = fixture["base_url"]
opener = build_opener(ProxyHandler({}))


def call(path, *, method="GET", payload=None, token=None, key=None):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if key:
        headers["Idempotency-Key"] = key
    body = json.dumps(payload).encode() if payload is not None else None
    request = Request(base + path, data=body, headers=headers, method=method)
    try:
        with opener.open(request, timeout=10) as response:
            return response.status, json.load(response)
    except HTTPError as error:
        return error.code, json.load(error)


def login(account, password):
    status, body = call("/staff/sessions", method="POST", payload={"account": account, "password": password}, key=str(uuid.uuid4()))
    assert status == 201, (status, body.get("code"))
    return body["data"]["access_token"]


b_token = login(fixture["account"], fixture["password"])
a_token = login(a_fixture["staff"]["auditor"]["account"], a_fixture["staff"]["auditor"]["password"])
assert call("/staff/products")[0] == 401
assert call("/staff/products", token=a_token)[0] == 403
product_id = fixture["product_id"]
sku_id = fixture["sku_id"]
assert call(f"/products/{product_id}")[0] == 200
before_stock = call(f"/inventory/skus/{sku_id}/availability")[1]["data"]
status, product = call(f"/staff/products/{product_id}", token=b_token)
assert status == 200
version = product["data"]["version"]
payload = {"version": version, "title": product["data"]["title"]}
key = str(uuid.uuid4())
first_status, first = call(f"/staff/products/{product_id}", method="PATCH", payload=payload, token=b_token, key=key)
replay_status, replay = call(f"/staff/products/{product_id}", method="PATCH", payload=payload, token=b_token, key=key)
conflict_status, conflict = call(f"/staff/products/{product_id}", method="PATCH", payload={**payload, "title": "conflicting title"}, token=b_token, key=key)
stale_status, stale = call(f"/staff/products/{product_id}", method="PATCH", payload=payload, token=b_token, key=str(uuid.uuid4()))
after_stock = call(f"/inventory/skus/{sku_id}/availability")[1]["data"]
assert (first_status, replay_status, conflict_status, stale_status) == (200, 200, 409, 409)
assert first["data"]["version"] == replay["data"]["version"] == version + 1
assert conflict["code"] == "IDEMPOTENCY_CONFLICT" and stale["code"] == "VERSION_CONFLICT"
assert before_stock == after_stock, "Catalog write changed inventory facts"
assert call(f"/products/{product_id}")[0] == 200
print("PASS T047 HTTP: 401/403, same-key replay, different-payload/stale 409, inventory unchanged")
