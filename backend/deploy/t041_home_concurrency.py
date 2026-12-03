"""Controlled local-only HTTP probe for concurrent home version writes."""

import json
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener

root = Path(__file__).resolve().parents[1]
fixture = json.loads((root / ".local" / "b-test-account.json").read_text(encoding="utf-8"))
base = fixture["base_url"]
opener = build_opener(ProxyHandler({}))


def call(path, method="GET", payload=None, token=None, key=None):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    if key:
        headers["Idempotency-Key"] = key
    request = Request(base + path, data=json.dumps(payload).encode() if payload is not None else None,
                      headers=headers, method=method)
    try:
        with opener.open(request, timeout=10) as response:
            return response.status, json.load(response)
    except HTTPError as error:
        return error.code, json.load(error)


status, login = call("/staff/sessions", "POST", {"account": fixture["account"],
                                                  "password": fixture["password"]}, key=str(uuid.uuid4()))
assert status == 201, status
token = login["data"]["access_token"]
status, before = call("/staff/home", token=token)
assert status == 200, status
config = before["data"]
payload = {"version": config["config_version"], "banners": config["banners"],
           "featured_product_ids": config["featured_product_ids"]}


def write(_):
    return call("/staff/home", "PUT", payload, token=token, key=str(uuid.uuid4()))


with ThreadPoolExecutor(max_workers=2) as pool:
    results = list(pool.map(write, range(2)))
codes = sorted(status for status, _ in results)
assert codes == [200, 409], codes
assert next(body["code"] for status, body in results if status == 409) == "VERSION_CONFLICT"
status, after = call("/staff/home", token=token)
assert status == 200 and after["data"]["config_version"] == payload["version"] + 1
assert after["data"]["banners"] == payload["banners"]
assert after["data"]["featured_product_ids"] == payload["featured_product_ids"]
print("PASS T041 home concurrency: one 200, one VERSION_CONFLICT 409; one version increment")
