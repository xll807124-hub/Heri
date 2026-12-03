"""Independent local C point visibility check; reads controlled credentials only."""

import json
import uuid
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener

root = Path(__file__).resolve().parents[1]
account = json.loads((root / ".local" / "b-test-account.json").read_text(encoding="utf-8"))
fixture = json.loads((root / ".local" / "c-test-fixture.json").read_text(encoding="utf-8"))
base = account["base_url"]
opener = build_opener(ProxyHandler({}))


def call(path, method="GET", data=None, token=None, key=None):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    if key:
        headers["Idempotency-Key"] = key
    req = Request(base + path, data=json.dumps(data).encode() if data is not None else None,
                  headers=headers, method=method)
    try:
        with opener.open(req, timeout=10) as response:
            return response.status, json.load(response)
    except HTTPError as error:
        return error.code, json.load(error)


status, login = call("/staff/sessions", "POST", {"account": account["account"],
                                                  "password": account["password"]}, key=str(uuid.uuid4()))
assert status == 201, status
token = login["data"]["access_token"]
status, managed = call("/staff/pickup-points", token=token)
assert status == 200, status
ids = {str(item["id"]): item for item in managed["data"]["items"]}
assert str(fixture["active_point_id"]) in ids
assert str(fixture["inactive_point_id"]) in ids
assert ids[str(fixture["inactive_point_id"])]["active"] is False
status, public = call(f"/pickup-points?sku_ids={fixture['sku_id']}&at=2026-11-30T10:00:00%2B08:00")
assert status == 200, status
public_ids = {str(item["id"]) for item in public["data"]["items"]}
assert str(fixture["active_point_id"]) in public_ids
assert str(fixture["inactive_point_id"]) not in public_ids
print("PASS T053 points: managed inactive visible, public inactive excluded")
