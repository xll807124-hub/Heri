"""Independent local HTTP probe for T027; creates disposable QA records."""
import json
import uuid
import urllib.error
import urllib.request

BASE = "http://127.0.0.1:8080/api/v1"
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def call(method, path, body=None, token=None, key=None):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if key:
        headers["Idempotency-Key"] = key
    req = urllib.request.Request(
        BASE + path, data=json.dumps(body).encode() if body is not None else None,
        headers=headers, method=method,
    )
    try:
        response = OPENER.open(req, timeout=10)
    except urllib.error.HTTPError as error:
        response = error
    payload = response.read()
    return response.status, json.loads(payload) if payload else {}


suffix = uuid.uuid4().hex[:12]
login_body = {"code": f"local:t027-{suffix}"}
status, first = call("POST", "/auth/wechat/sessions", login_body, key=f"login-{suffix}")
assert status == 201, (status, first)
status, repeated = call("POST", "/auth/wechat/sessions", login_body, key=f"login-{suffix}")
assert status == 201 and first["data"]["access_token"] == repeated["data"]["access_token"]
token = first["data"]["access_token"]
assert call("GET", "/me")[0] == 401
assert call("GET", "/me", token=token)[0] == 200

address = {"recipient": "T027", "phone": "13800138000", "region_code": "110000", "detail": "本地测试 1", "is_default": True}
status, created = call("POST", "/me/addresses", address, token, f"addr-{suffix}")
assert status == 201, (status, created)
status, again = call("POST", "/me/addresses", address, token, f"addr-{suffix}")
assert status == 201 and again["data"]["id"] == created["data"]["id"]
assert call("POST", "/me/addresses", {**address, "detail": "不同"}, token, f"addr-{suffix}")[0] == 409
address_id = created["data"]["id"]
status, listed = call("GET", "/me/addresses", token=token)
assert status == 200 and any(item["id"] == address_id for item in listed["data"]["items"])
status, updated = call("PATCH", f"/me/addresses/{address_id}", {"version": 1, "detail": "本地测试 2"}, token)
assert status == 200 and updated["data"]["detail"] == "本地测试 2", (status, updated)
assert call("PATCH", f"/me/addresses/{address_id}", {"version": 1, "detail": "旧写入"}, token)[0] == 409

status, other = call("POST", "/auth/wechat/sessions", {"code": f"local:t027-other-{suffix}"}, key=f"other-{suffix}")
assert status == 201
assert call("GET", f"/me/addresses/{address_id}", token=other["data"]["access_token"])[0] == 404
assert call("POST", "/me/addresses", {**address, "phone": "123"}, token, f"bad-{suffix}")[0] == 422
print("PASS live T027: login/replay, anonymous 401, owned address, repeat/conflict, stale version, other owner 404, bad phone 422")
