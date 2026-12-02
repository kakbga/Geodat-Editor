"""UI text tests: keys defined in strings.js are all used, and vice versa."""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "src")
sys.path.insert(0, SRC)
sys.path.insert(0, os.path.join(ROOT, "vendor"))

from core import model  # noqa: E402

PASSED, FAILED = [], []


def check(name, ok, detail=""):
    (PASSED if ok else FAILED).append(name)
    print(f"{'PASS' if ok else 'FAIL'} {name}  {detail}")


def main() -> int:
    web = os.path.join(SRC, "web")
    strings = open(os.path.join(web, "strings.js"), encoding="utf-8").read()
    index = open(os.path.join(web, "index.html"), encoding="utf-8").read()
    app = open(os.path.join(web, "app.js"), encoding="utf-8").read()

    rf_text = strings[strings.index("RF_TEXT"):]
    rf_type = strings[strings.index("RF_TYPE"):strings.index("RF_TEXT")]
    defined = dict(re.findall(r"^\s*([A-Z]\d+):\s*'([^']*)'", rf_text, re.M))
    check("strings defined", len(defined) > 100, f"{len(defined)} keys")

    used = set(re.findall(r'data-t="([A-Z]\d+)"', index))
    used |= set(re.findall(r'data-t-title="([A-Z]\d+)"', index))
    used |= set(re.findall(r'data-t-ph="([A-Z]\d+)"', index))
    used |= set(re.findall(r"t\('([A-Z]\d+)'", app))
    check("used keys found", len(used) > 50, f"{len(used)} used")

    missing = sorted(used - set(defined))
    unused = sorted(set(defined) - used)
    check("no missing keys", not missing, missing)
    check("no unused keys", not unused, unused)
    check("values not empty", all(v.strip() for v in defined.values()),
          [k for k, v in defined.items() if not v.strip()])

    # keys that interpolate values must keep their placeholders
    holders = {
        "D13": "{n}", "D14": "{n}", "D15": "{n}", "G5": "{n}", "H9": "{name}",
        "E8": "{name}", "G12": "{status}", "J4": "{value}", "J5": "{n}", "J6": "{cats}",
        "C6": "{n}", "G13": "{n}", "G10": "",
    }
    for key, token in holders.items():
        if key in defined:
            check(f"{key} keeps {token}", token in defined[key], defined.get(key))

    # RF_TYPE must cover the 16 model types
    missing_types = [t for t in model.TYPE_META
                     if f"{t}:" not in rf_type and f"'{t}':" not in rf_type]
    check("RF_TYPE covers all types", not missing_types, missing_types)
    missing_hints = [t for t in model.TYPE_META
                     if f"{t}: '" not in rf_type and f"'{t}': '" not in rf_type]
    check("RF_TYPE hints for all types", not missing_hints, missing_hints)

    # load order and asset references
    check("strings.js before app.js",
          index.index("strings.js") < index.index("/app.js") if "/app.js" in index else True)
    for asset in ("/app.js", "/style.css", "/strings.js", "/icon.png"):
        check(f"index references {asset}", asset in index)

    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    raise SystemExit(main())
