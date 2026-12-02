"""QuantumultX / Surge .list files: open, show, re-export."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "src")
sys.path.insert(0, SRC)
sys.path.insert(0, os.path.join(ROOT, "vendor"))

from core import detect, doc as docmod  # noqa: E402

SAMPLE = b"""# QuantumultX \xe5\xb9\xbf\xe5\x91\x8a\xe6\x8b\xa6\xe6\x88\xaa
# desc = test
# \xe8\xa7\x84\xe5\x88\x99\xe6\x9d\xa1\xe6\x95\xb0: 5
# system = iOS,iPadOS

HOST-SUFFIX, hongguoapp.com, REJECT
HOST-SUFFIX, hongguosdk.com, REJECT
HOST-KEYWORD, hongguo.ad, REJECT
HOST-SUFFIX, ad.pangle.cn, REJECT
IP-CIDR, 10.0.0.0/8, no-resolve
"""

PASSED, FAILED = [], []


def check(name, ok, detail=""):
    (PASSED if ok else FAILED).append(name)
    print(f"{'PASS' if ok else 'FAIL'} {name}  {detail}")


def main():
    loaded = detect.load_any(SAMPLE, "hongguo.list")
    entries = loaded["categories"][0]["entries"]
    check("qx list opens", len(entries) == 5, f"{len(entries)} entries")
    check("comments skipped", all("#" not in e["value"] for e in entries), str(entries[0]))
    check("host-suffix -> domain",
          (entries[0]["type"], entries[0]["value"]) == ("domain", "hongguoapp.com"), str(entries[0]))
    check("policy column kept", entries[0].get("policy") == "REJECT", str(entries[0].get("policy")))
    check("host-keyword -> keyword", entries[2]["type"] == "keyword", str(entries[2]))
    check("ip-cidr + option",
          entries[4]["type"] == "cidr" and entries[4].get("options") == ["no-resolve"], str(entries[4]))

    doc = docmod.from_loaded(loaded)
    qx = doc.export_for_client("qx", "list")["bytes"].decode("utf-8")
    lines = [line for line in qx.splitlines() if line.strip()]
    check("qx export lowercases", lines[0].startswith("host-suffix,"), lines[0])
    check("qx export keeps REJECT", lines[0].endswith(",REJECT"), lines[0])
    check("qx export keeps options", lines[-1].endswith(",no-resolve"), lines[-1])

    klass = doc.export_for_client("mihomo", "yaml-classical")
    payload = klass["bytes"].decode("utf-8")
    check("clash export uses clash tokens", "DOMAIN-SUFFIX,hongguoapp.com" in payload, payload.splitlines()[1])
    check("clash export drops policy with warning", bool(klass["warnings"]), str(klass["warnings"])[:60])

    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    raise SystemExit(main())
