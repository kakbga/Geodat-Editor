"""Multi-document (tab) API tests: open several files, switch, close."""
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
PY = sys.executable
PASSED, FAILED = [], []


def check(name, ok, detail=""):
    (PASSED if ok else FAILED).append(name)
    print(f"{'PASS' if ok else 'FAIL'} {name}  {detail}")


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def main() -> int:
    port = free_port()
    base = f"http://127.0.0.1:{port}"
    env = dict(os.environ)
    env["PYTHONPATH"] = ROOT + os.pathsep + os.path.join(ROOT, "vendor")
    env["RULEFORGE_HOME"] = tempfile.mkdtemp(prefix="rf-tabs-home-")
    proc = subprocess.Popen([PY, os.path.join(SRC, "app.py"), "--serve", "--port", str(port)],
                            cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(60):
            try:
                urllib.request.urlopen(base + "/api/health", timeout=2)
                break
            except Exception:  # noqa: BLE001
                time.sleep(0.3)
        else:
            print("server did not start")
            return 1

        def post(path, payload):
            req = urllib.request.Request(base + path, data=json.dumps(payload).encode(),
                                         headers={"Content-Type": "application/json"},
                                         method="POST")
            return json.loads(urllib.request.urlopen(req, timeout=30).read())

        def open_file(text, name):
            req = urllib.request.Request(base + "/api/open", data=text.encode(),
                                         headers={"X-Filename": name}, method="POST")
            return json.loads(urllib.request.urlopen(req, timeout=30).read())

        a = open_file("domain:a.com\n", "a.txt")
        b = open_file("domain:b.com\n", "b.txt")
        c = post("/api/new", {"kind": "geosite", "format": "dat", "name": "c"})
        check("three tabs open", [t["name"] for t in c["tabs"]] == ["a.txt", "b.txt", "c.dat"],
              str([t["name"] for t in c["tabs"]]))
        check("newest tab is active", c["tabs"][-1]["active"] is True)
        check("tab ids differ", len({a["id"], b["id"], c["id"]}) == 3, f"{a['id']},{b['id']},{c['id']}")

        post("/api/paste", {"cat": 0, "text": "domain:only-c.com"})
        act = post("/api/doc/activate", {"id": a["id"]})
        check("activate a", act["doc"]["name"] == "a.txt", act["doc"]["name"])
        page = json.loads(urllib.request.urlopen(base + "/api/entries?cat=0&offset=0&limit=5",
                                                 timeout=20).read())
        check("a keeps its own rules", [i["value"] for i in page["items"]] == ["a.com"],
              str([i["value"] for i in page["items"]]))

        act = post("/api/doc/activate", {"id": c["id"]})
        page = json.loads(urllib.request.urlopen(base + "/api/entries?cat=0&offset=0&limit=5",
                                                 timeout=20).read())
        check("c keeps its own rules", [i["value"] for i in page["items"]] == ["only-c.com"],
              str([i["value"] for i in page["items"]]))

        closed = post("/api/close-doc", {"id": c["id"]})
        check("close removes the tab", [t["name"] for t in closed["tabs"]] == ["a.txt", "b.txt"],
              str([t["name"] for t in closed["tabs"]]))

        closed = post("/api/close-doc", {"id": b["id"]})
        closed = post("/api/close-doc", {"id": a["id"]})
        check("closing everything leaves no tabs", closed["tabs"] == [] and closed["doc"] is None,
              str(closed))

        bad = post("/api/doc/activate", {"id": "nope"}) if False else None
        try:
            post("/api/doc/activate", {"id": "nope"})
            check("unknown tab rejected", False)
        except urllib.error.HTTPError as exc:
            check("unknown tab rejected", exc.code == 404, str(exc.code))
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()

    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    raise SystemExit(main())
