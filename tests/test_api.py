"""End-to-end API smoke test: starts its own server, uses generated fixtures."""
from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "src")
sys.path.insert(0, SRC)

from core import geodat  # noqa: E402

CHECKS = []
BASE = ""


def check(name, ok, extra=""):
    CHECKS.append((name, bool(ok), extra))
    print(f"{'PASS' if ok else 'FAIL'} {name} {extra}")


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def call(path, data=None, headers=None, method=None, raw=False):
    body = None
    hdr = dict(headers or {})
    if data is not None:
        if isinstance(data, (dict, list)):
            body = json.dumps(data).encode()
            hdr["Content-Type"] = "application/json"
        else:
            body = data
    req = urllib.request.Request(BASE + path, data=body, headers=hdr, method=method)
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


def make_geosite() -> bytes:
    categories = [{
        "name": "google",
        "entries": [
            {"type": "domain", "value": "google.com"},
            {"type": "domain", "value": "googleapis.com"},
            {"type": "full", "value": "www.google.com"},
            {"type": "keyword", "value": "gstatic"},
        ],
    }, {
        "name": "ads",
        "entries": [{"type": "domain", "value": "doubleclick.net"}],
    }]
    return geodat.write_geosite(categories)


def wait_health(deadline=120):
    end = time.time() + deadline
    while time.time() < end:
        try:
            status, data, _ = call("/api/health")
            if status == 200:
                return data
        except Exception:  # noqa: BLE001
            pass
        time.sleep(0.4)
    return None


def run_checks():
    status, health, _ = call("/api/health")
    check("health", status == 200 and health.get("ok"), health.get("version"))

    # 1. open a generated geosite.dat
    status, data, _ = call("/api/open", make_geosite(),
                           {"X-Filename": "geosite.dat"}, method="POST")
    doc = data.get("doc") or {}
    check("open geosite.dat", status == 200 and doc.get("kind") == "geosite",
          f"{doc.get('stats')} {status} {data.get('error', '')}")

    status, data, _ = call("/api/categories?q=google")
    cats = data.get("categories") or []
    check("category search", status == 200 and len(cats) == 1, f"{len(cats)} matched")

    cat = cats[0]
    status, data, _ = call(f"/api/entries?cat={cat['index']}&offset=0&limit=20")
    items = data.get("items") or []
    check("entries page", status == 200 and data.get("total", 0) >= len(items) > 0,
          f"total={data.get('total')} items={len(items)}")

    # 2. rename category
    status, data, _ = call("/api/rename-category",
                           {"cat": cat["index"], "name": "google-test"}, method="POST")
    check("rename category",
          status == 200 and data.get("result", {}).get("name") == "google-test",
          data.get("error", ""))

    # 3. edit entry
    entry = items[0]
    status, data, _ = call("/api/entry", {
        "cat": cat["index"], "index": entry["index"],
        "entry": {"type": entry["type"], "value": entry["value"] + ".edited",
                  "attrs": entry.get("attrs", [])},
    }, method="POST")
    edited = (data.get("result") or {}).get("entry", {}).get("value", "")
    check("edit entry", status == 200 and edited.endswith(".edited"), f"{edited} {data.get('error', '')}")

    # 4. add entry + duplicate rejection
    status, data, _ = call("/api/entry-add",
                           {"cat": cat["index"], "entry": {"type": "full", "value": "www.example.org"}},
                           method="POST")
    check("add entry", status == 200 and data.get("ok"), data.get("error", ""))
    status, data, _ = call("/api/entry-add",
                           {"cat": cat["index"], "entry": {"type": "full", "value": "www.example.org"}},
                           method="POST")
    check("duplicate rejected", status == 400 and "已存在" in (data.get("error") or ""),
          data.get("error", ""))

    # 5. paste with duplicates
    status, data, _ = call("/api/paste", {
        "cat": cat["index"],
        "text": "domain:paste1.example\ndomain:paste1.example\nfull:paste2.example\n",
    }, method="POST")
    result = data.get("result") or {}
    check("paste dedupe", status == 200 and result.get("added") == 2
          and result.get("duplicates") == 1,
          f"added={result.get('added')} dup={result.get('duplicates')}")

    # 6. add + delete category
    status, data, _ = call("/api/add-category", {"name": "zzz-new"}, method="POST")
    new_index = (data.get("result") or {}).get("index")
    check("add category", status == 200 and new_index is not None, data.get("error", ""))
    status, data, _ = call("/api/delete-category", {"cat": new_index}, method="POST")
    check("delete category", status == 200 and data.get("ok"), data.get("error", ""))

    # 7. export the text formats and one binary format
    for fmt in ("dat", "txt", "yaml"):
        status, payload, headers = call(f"/api/export?format={fmt}", raw=True)
        check(f"export {fmt}", status == 200 and len(payload) > 0,
              f"{len(payload) if status == 200 else 0} bytes · {headers.get('X-Filename', '')}")

    status, payload, _ = call("/api/export?client=mihomo&format=mrs-domain", raw=True)
    check("export mrs", status == 200 and payload[:4] == b"\x28\xb5\x2f\xfd",
          f"{len(payload) if status == 200 else 0} bytes")
    status, payload, _ = call("/api/export?client=mihomo&format=yaml-domain", raw=True)
    check("export yaml domain",
          status == 200 and b'"+.googleapis.com"' in payload
          and b'"www.google.com"' in payload and b"gstatic" not in payload,
          f"{len(payload) if status == 200 else 0} bytes")

    # 8. new document + IPv4 normalisation
    status, data, _ = call("/api/new", {"kind": "geoip", "format": "dat", "name": "my-ip"},
                           method="POST")
    check("new geoip document", status == 200 and (data.get("doc") or {}).get("kind") == "geoip",
          data.get("error", ""))
    status, data, _ = call("/api/paste", {"cat": 0, "text": "1.2.3.4\n10.0.0.0/8\n"},
                           method="POST")
    check("ipv4 auto-normalisation",
          status == 200 and (data.get("result") or {}).get("added") == 2, data.get("error", ""))
    status, data, _ = call("/api/entries?cat=0")
    values = [item["value"] for item in data.get("items", [])]
    check("ipv4 /32 applied", values[:1] == ["1.2.3.4/32"], str(values[:2]))

    status, data, _ = call("/api/open", b"not a real dat file", {"X-Filename": "broken.dat"},
                           method="POST")
    check("garbage rejected", status == 400, data.get("error", ""))

    # 9. ipcidr MRS round trip
    status, data, _ = call("/api/new", {"kind": "ipcidr-set", "format": "mrs", "name": "ip-set"},
                           method="POST")
    call("/api/paste", {"cat": 0, "text": "104.16.0.0/13\n2606:4700::/32\n"}, method="POST")
    status, payload, _ = call("/api/export?client=mihomo&format=mrs-ipcidr", raw=True)
    check("mrs ipcidr export", status == 200 and payload[:4] == b"\x28\xb5\x2f\xfd",
          f"{len(payload) if status == 200 else 0} bytes")
    status, payload, _ = call("/api/export?client=mihomo&format=yaml-ipcidr", raw=True)
    check("yaml ipcidr export",
          status == 200 and b'"104.16.0.0/13"' in payload
          and b'"2606:4700::/32"' in payload,
          f"{len(payload) if status == 200 else 0} bytes")

    status, data, _ = call("/api/close", {}, method="POST")
    check("close", status == 200, data.get("error", ""))


def main() -> int:
    global BASE
    port = free_port()
    BASE = f"http://127.0.0.1:{port}"
    env = dict(os.environ)
    env["PYTHONPATH"] = ROOT + os.pathsep + env.get("PYTHONPATH", "")
    env["RULEFORGE_HOME"] = tempfile.mkdtemp(prefix="rf-api-home-")
    proc = subprocess.Popen([sys.executable, os.path.join(SRC, "app.py"), "--serve",
                             "--port", str(port)],
                            cwd=ROOT, env=env,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        if not wait_health():
            print("FAIL server did not start")
            return 1
        run_checks()
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()

    failed = [name for name, ok, _ in CHECKS if not ok]
    print(f"\n{len(CHECKS) - len(failed)}/{len(CHECKS)} checks passed")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
