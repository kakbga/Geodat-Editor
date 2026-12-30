"""End-to-end verification of the packaged app and the portable installer."""
import glob
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "src")
SAMPLES = os.environ.get("RULEFORGE_SAMPLES",
                         os.path.join(os.path.dirname(ROOT), "_samples"))
EXE = os.path.join(ROOT, "dist", "RuleForge", "app", "rfserver.exe")
SETUPS = sorted(glob.glob(os.path.join(ROOT, "dist", "RuleForge_*_x64-setup.exe")))
EXPECT_PORTABLE = os.environ.get("RULEFORGE_EXPECT_PORTABLE", "1").lower() not in ("0", "false", "no")
SETUP = SETUPS[-1] if SETUPS else ""
PKGDIR = os.path.join(os.environ.get("TEMP", ROOT), "rf-verify-pkg")
TESTDIR = os.path.join(os.environ.get("TEMP", ROOT), "rf-verify-install")
OK = []


def check(name, ok, detail=""):
    OK.append((name, bool(ok)))
    print(f"{'PASS' if ok else 'FAIL'} {name}  {detail}")


def wait_health(port, timeout=60):
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/health", timeout=3) as r:
                return json.loads(r.read())
        except Exception:  # noqa: BLE001
            time.sleep(0.4)
    return None


def api(port, path, data=None, headers=None, method=None):
    body = None
    hdr = dict(headers or {})
    if data is not None:
        if isinstance(data, (dict, list)):
            body = json.dumps(data).encode()
            hdr["Content-Type"] = "application/json"
        else:
            body = data
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", data=body, headers=hdr, method=method)
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.loads(r.read() or b"{}")


def stop(proc):
    proc.terminate()
    try:
        proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        proc.kill()


def main() -> int:
    print("== 1. packaged app")
    env = dict(os.environ)
    env["RULEFORGE_HOME"] = os.path.join(os.environ.get("TEMP", ROOT), "rf-verify-home")
    proc = subprocess.Popen([EXE, "--serve", "--port", "51239"], env=env,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        health = wait_health(51239)
        check("frozen exe starts and serves", health and health.get("ok"), str(health))

        if os.path.isdir(SAMPLES):
            mrs_path = os.path.join(SAMPLES, "ads.mrs")
            if os.path.isfile(mrs_path):
                doc = api(51239, "/api/open", open(mrs_path, "rb").read(),
                          {"X-Filename": "ads.mrs"}, method="POST")["doc"]
                check("frozen app parses .mrs", doc["stats"]["entries"] > 0, str(doc["stats"]))

            geo_path = os.path.join(SAMPLES, "geosite.dat")
            if os.path.isfile(geo_path):
                doc = api(51239, "/api/open", open(geo_path, "rb").read(),
                          {"X-Filename": "geosite.dat"}, method="POST")["doc"]
                check("frozen app parses geosite.dat", doc["stats"]["entries"] > 0, str(doc["stats"]))

        api(51239, "/api/open", b"domain:a.com\nfull:b.com\ncidr:10.0.0.0/8\n",
            {"X-Filename": "smoke.txt"}, method="POST")
        with urllib.request.urlopen("http://127.0.0.1:51239/api/export?client=mihomo&format=yaml-classical",
                                    timeout=60) as response:
            yaml_payload = response.read()
        check("frozen app exports yaml", b"payload" in yaml_payload, f"{len(yaml_payload)} bytes")
        with urllib.request.urlopen("http://127.0.0.1:51239/api/export?client=mihomo&format=yaml-domain",
                                    timeout=60) as response:
            domain_payload = response.read()
        check("frozen app exports yaml domain",
              b'"+.a.com"' in domain_payload and b"10.0.0.0" not in domain_payload,
              f"{len(domain_payload)} bytes")
        with urllib.request.urlopen("http://127.0.0.1:51239/api/export?client=mihomo&format=yaml-ipcidr",
                                    timeout=60) as response:
            ip_payload = response.read()
        check("frozen app exports yaml ipcidr",
              b'"10.0.0.0/8"' in ip_payload and b"a.com" not in ip_payload,
              f"{len(ip_payload)} bytes")

        req = urllib.request.Request("http://127.0.0.1:51239/api/export?client=mihomo&format=mrs-domain")
        with urllib.request.urlopen(req, timeout=180) as response:
            payload = response.read()
        check("frozen app exports .mrs", payload[:4] == b"\x28\xb5\x2f\xfd", f"{len(payload)} bytes")
    finally:
        stop(proc)

    print("== 2. portable package")
    for path in (PKGDIR, TESTDIR):
        if os.path.isdir(path):
            shutil.rmtree(path, ignore_errors=True)
    zips = sorted(glob.glob(os.path.join(ROOT, "dist", "RuleForge_*_x64-portable.zip")))
    if not EXPECT_PORTABLE:
        print("SKIP portable package (portable ZIP disabled for this run)")
        zips = []
    else:
        check("portable zip exists", bool(zips), os.path.basename(zips[-1]) if zips else "")
    if zips:
        import zipfile
        with zipfile.ZipFile(zips[-1]) as archive:
            archive.extractall(PKGDIR)
        layout = ("RuleForge.exe", "app", "uninstall.exe", "WebView2Loader.dll")
        check("package layout", all(os.path.exists(os.path.join(PKGDIR, n)) for n in layout),
              ", ".join(sorted(os.listdir(PKGDIR))[:6]))

        result = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
                                 "-File", os.path.join(PKGDIR, "install.ps1"),
                                 "-Silent", "-Target", TESTDIR], capture_output=True, timeout=300)
        check("install.ps1 installs", result.returncode == 0
              and os.path.isfile(os.path.join(TESTDIR, "RuleForge.exe")), f"rc={result.returncode}")

        server = os.path.join(TESTDIR, "app", "rfserver.exe")
        proc = subprocess.Popen([server, "--serve", "--port", "51241"],
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            health = wait_health(51241)
            check("installed app runs", health and health.get("ok"), str(health))
        finally:
            stop(proc)

        uninstaller = os.path.join(TESTDIR, "uninstall.exe")
        result = subprocess.run([uninstaller, "/S", "/purge"], capture_output=True, timeout=300)
        time.sleep(5)
        check("uninstaller removes its folder",
              not os.path.isdir(TESTDIR) or not os.listdir(TESTDIR), f"rc={result.returncode}")

    print("== 3. NSIS setup.exe")
    check("setup.exe exists", bool(SETUP) and os.path.isfile(SETUP), os.path.basename(SETUP))

    failed = [name for name, ok in OK if not ok]
    print(f"\n{len(OK) - len(failed)}/{len(OK)} checks passed")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
