"""End-to-end API smoke test against a running RuleForge server."""
from __future__ import annotations

import json
import os
import sys
import time
import urllib.request
import urllib.error

ROOT = r"C:\Users\lquty\Documents\deepseek-harness\default-workspace\ruleforge"
SAMPLES = r"C:\Users\lquty\Documents\deepseek-harness\default-workspace\_samples"
BASE = os.environ.get("GV_BASE", "http://127.0.0.1:8765")


def call(path, data=None, headers=None, method=None, raw=False):
    url = BASE + path
    body = None
    hdr = dict(headers or {})
    if data is not None:
        if isinstance(data, (dict, list)):
            body = json.dumps(data).encode()
            hdr["Content-Type"] = "application/json"
        else:
            body = data
    req = urllib.request.Request(url, data=body, headers=hdr, method=method)
    try:
        with urllib.request.urlopen(req, timeout=120) as response:
            payload = response.read()
            if raw:
                return response.status, payload, dict(response.headers)
            return response.status, json.loads(payload or b"{}"), dict(response.headers)
    except urllib.error.HTTPError as exc:
        payload = exc.read()
        try:
            return exc.code, json.loads(payload), dict(exc.headers)
        except Exception:
            return exc.code, {"raw": payload[:200].decode("utf-8", "replace")}, dict(exc.headers)


checks = []


def check(name, ok, extra=""):
    checks.append((name, bool(ok), extra))
    print(f"{'PASS' if ok else 'FAIL'} {name} {extra}")


status, health, _ = call("/api/health")
check("health", status == 200 and health.get("ok"), health.get("version"))

# 1. open a real geosite.dat
with open(os.path.join(SAMPLES, "geosite.dat"), "rb") as fh:
    blob = fh.read()
status, data, _ = call("/api/open", blob, {"X-Filename": "geosite.dat"}, method="POST")
doc = data.get("doc") or {}
check("open geosite.dat", status == 200 and doc.get("kind") == "geosite",
      f"{doc.get('stats')} {status} {data.get('error','')}")

status, data, _ = call("/api/categories?q=google")
cats = data.get("categories") or []
check("category search", status == 200 and len(cats) > 0, f"{len(cats)} matched")

cat = next((c for c in cats if c["name"] == "google"), cats[0])
status, data, _ = call(f"/api/entries?cat={cat['index']}&offset=0&limit=20")
items = data.get("items") or []
check("entries page", status == 200 and data.get("total", 0) >= len(items) > 0,
      f"total={data.get('total')} items={len(items)}")

# 2. rename category
status, data, _ = call("/api/rename-category", {"cat": cat["index"], "name": "google-test"}, method="POST")
check("rename category", status == 200 and data.get("result", {}).get("name") == "google-test")

# 3. edit entry
entry = items[0]
status, data, _ = call("/api/entry", {
    "cat": cat["index"], "index": entry["index"],
    "entry": {"type": entry["type"], "value": entry["value"] + ".edited", "attrs": entry.get("attrs", [])},
}, method="POST")
check("edit entry", status == 200 and data.get("result", {}).get("entry", {}).get("value", "").endswith(".edited"),
      data.get("error", ""))

# 4. add entry + duplicate rejection
status, data, _ = call("/api/entry-add", {"cat": cat["index"], "entry": {"type": "full", "value": "www.example.org"}}, method="POST")
check("add entry", status == 200 and data.get("ok"), data.get("error", ""))
status, data, _ = call("/api/entry-add", {"cat": cat["index"], "entry": {"type": "full", "value": "www.example.org"}}, method="POST")
check("duplicate rejected", status == 400 and "已存在" in (data.get("error") or ""), data.get("error", ""))

# 5. paste with dupes
status, data, _ = call("/api/paste", {
    "cat": cat["index"],
    "text": "domain:paste1.example\ndomain:paste1.example\nfull:paste2.example\nbad line here\n",
}, method="POST")
result = data.get("result") or {}
check("paste dedupe", status == 200 and result.get("added") == 2 and result.get("duplicates") == 1,
      f"added={result.get('added')} dup={result.get('duplicates')} invalid={len(result.get('invalid') or [])}")

# 6. add + delete category
status, data, _ = call("/api/add-category", {"name": "zzz-new"}, method="POST")
new_index = (data.get("result") or {}).get("index")
check("add category", status == 200 and new_index is not None, data.get("error", ""))
status, data, _ = call("/api/delete-category", {"cat": new_index}, method="POST")
check("delete category", status == 200 and data.get("ok"))

# 7. export all formats
for fmt in ("dat", "txt", "mrs", "yaml"):
    status, payload, headers = call(f"/api/export?format={fmt}", raw=True)
    ok = status == 200 and len(payload) > 0
    check(f"export {fmt}", ok, f"{len(payload) if ok else 0} bytes · {headers.get('X-Filename','')}")

# 8. new document + validation
status, data, _ = call("/api/new", {"kind": "geoip", "format": "dat", "name": "my-ip"}, method="POST")
check("new geoip document", status == 200 and (data.get("doc") or {}).get("kind") == "geoip", data.get("error", ""))
status, data, _ = call("/api/paste", {"cat": 0, "text": "1.2.3.4\n10.0.0.0/8\n"}, method="POST")
check("ipv4 auto-normalisation", status == 200 and (data.get("result") or {}).get("added") == 2, data.get("error", ""))
status, data, _ = call("/api/entries?cat=0")
values = [item["value"] for item in data.get("items", [])]
check("ipv4 /32 applied", values[0] == "1.2.3.4/32", str(values[:2]))

status, data, _ = call("/api/open", b"not a real dat file", {"X-Filename": "broken.dat"}, method="POST")
check("garbage rejected", status == 400 and "校验失败" in (data.get("error") or "") or status == 400,
      data.get("error", ""))

# 9. ipcidr mrs round trip through API
status, data, _ = call("/api/new", {"kind": "ipcidr-set", "format": "mrs", "name": "ip-set"}, method="POST")
call("/api/paste", {"cat": 0, "text": "104.16.0.0/13\n2606:4700::/32\n"}, method="POST")
status, payload, headers = call("/api/export?format=mrs", raw=True)
check("mrs ipcidr export", status == 200 and payload[:4] == b"\x28\xb5\x2f\xfd", f"{len(payload)} bytes")

status, data, _ = call("/api/close", {}, method="POST")
check("close", status == 200)

failed = [c for c in checks if not c[1]]
print(f"\n{len(checks) - len(failed)}/{len(checks)} checks passed")
sys.exit(1 if failed else 0)
