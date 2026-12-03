"""Run local C HTTP idempotency, access, quote and fact checks."""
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
    request = Request(base + path, data=json.dumps(payload).encode() if payload is not None else None,
                      headers=headers, method=method)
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
assert call("/staff/shipping/templates")[0] == 401
assert call("/staff/shipping/templates", token=a_token)[0] == 403
sku = str(fixture["sku_id"])
stock_path = f"/inventory/skus/{sku}/availability"
before = call(stock_path)[1]["data"]
key = str(uuid.uuid4())
payload = {"sku_id": sku, "quantity": 1, "source_ref": f"t059-probe:{key}", "version": before["version"]}
first_status, first = call("/staff/inventory/receipts", method="POST", payload=payload, token=b_token, key=key)
replay_status, replay = call("/staff/inventory/receipts", method="POST", payload=payload, token=b_token, key=key)
conflict_status, conflict = call("/staff/inventory/receipts", method="POST", payload={**payload, "quantity": 2}, token=b_token, key=key)
assert (first_status, replay_status, conflict_status) == (201, 201, 409)
assert first["data"]["ledger_id"] == replay["data"]["ledger_id"]
assert conflict["code"] == "IDEMPOTENCY_CONFLICT"
after_receipt = call(stock_path)[1]["data"]
assert after_receipt["available"] == before["available"] + 1
adjust_status, _ = call("/staff/inventory/adjustments", method="POST", token=b_token, key=str(uuid.uuid4()),
                        payload={"sku_id": sku, "delta": -1, "reason": "T059 probe offset",
                                 "approved_ref": f"t059-probe-adjust:{key}", "version": after_receipt["version"]})
assert adjust_status == 201
after = call(stock_path)[1]["data"]
assert (after["available"], after["reserved"]) == (before["available"], before["reserved"])
template_status, template = call(f"/staff/shipping/templates/{fixture['template_id']}", token=b_token)
assert template_status == 200
stale_status, stale = call(f"/staff/shipping/templates/{fixture['template_id']}", method="PUT", token=b_token,
                           key=str(uuid.uuid4()), payload={"version": template["data"]["version"] - 1,
                             "regions": template["data"]["regions"], "base_fen": template["data"]["base_fen"],
                             "free_threshold_fen": template["data"]["free_threshold_fen"],
                             "eligible_sku_ids": template["data"]["eligible_sku_ids"]})
assert stale_status == 409 and stale["code"] == "VERSION_OR_REGION_CONFLICT"
quote_status, quote = call("/shipping/quotes", method="POST", payload={"region_code": fixture["region_code"],
                            "sku_items": [{"sku_id": sku, "quantity": 5}]})
assert quote_status == 200 and quote["data"]["shipping_fen"] == 0
unavailable_status, _ = call("/shipping/quotes", method="POST", payload={"region_code": "999999",
                              "sku_items": [{"sku_id": sku, "quantity": 1}]})
assert unavailable_status == 422
print("PASS T059 HTTP: 401/403, receipt replay/conflict, stock conserved, stale config 409, quote/region")
