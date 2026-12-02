"""Download the real-world samples the tests use (geosite.dat, geoip.dat, ads.mrs)."""
import os
import urllib.request

OUT = os.environ.get(
    "RULEFORGE_SAMPLES",
    r"C:\Users\lquty\Documents\deepseek-harness\default-workspace\_samples",
)
UA = {"User-Agent": "Mozilla/5.0"}
os.makedirs(OUT, exist_ok=True)

FILES = {
    "geosite.dat": "https://raw.githubusercontent.com/Loyalsoldier/v2ray-rules-dat/release/geosite.dat",
    "geoip.dat": "https://raw.githubusercontent.com/Loyalsoldier/v2ray-rules-dat/release/geoip.dat",
    "ads.mrs": "https://raw.githubusercontent.com/TG-Twilight/AWAvenue-Ads-Rule/main/Filters/AWAvenue-Ads-Rule-Clash.mrs",
}

for name, url in FILES.items():
    path = os.path.join(OUT, name)
    if os.path.exists(path) and os.path.getsize(path) > 1000:
        print(f"skip {name} (exists, {os.path.getsize(path)} bytes)")
        continue
    try:
        request = urllib.request.Request(url, headers=UA)
        with urllib.request.urlopen(request, timeout=180) as response:
            data = response.read()
        with open(path, "wb") as fh:
            fh.write(data)
        print(f"OK {name} {len(data)} bytes -> {path}")
    except Exception as exc:
        print(f"FAIL {name}: {exc}")
