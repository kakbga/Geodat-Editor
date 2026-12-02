"""Conversion matrix tests: every format must round-trip semantically.

Run:  python tests/test_conversions.py
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "src")
sys.path.insert(0, SRC)
sys.path.insert(0, os.path.join(ROOT, "vendor"))

from core import detect, doc as docmod, model  # noqa: E402
import re  # noqa: E402

PASSED, FAILED = [], []


def check(name, ok, detail=""):
    if ok:
        PASSED.append(name)
        print(f"PASS {name}  {detail}")
    else:
        FAILED.append(name)
        print(f"FAIL {name}  {detail}")


def semantic(entries):
    """Normalise typed entries to the semantics a matcher actually applies."""
    suffix, exact, wildcard, keyword, cidr, rule = set(), set(), set(), set(), set(), set()
    for entry in entries:
        if entry.get("type") == "rule":
            parsed = model.parse_clash_rule(entry.get("value", ""))
            if parsed.get("type") == "rule":
                rule.add(entry.get("value", ""))
                continue
            entry = parsed
        etype, value = entry.get("type"), entry.get("value", "")
        if etype in ("domain", "domain2") or (etype == "pattern" and value.startswith("+.")):
            suffix.add(value[2:] if value.startswith("+.") else value.lower())
        elif etype == "full" or (etype == "pattern" and not value.startswith(("*", "+", "."))):
            exact.add(value.lower())
        elif etype == "pattern" and value.startswith("*."):
            wildcard.add(value[2:].lower())
        elif etype == "wildcard":
            wildcard.add(value[2:].lower() if value.startswith("*.") else value.lower())
        elif etype == "regexp":
            v = value
            if v.startswith("^") and v.endswith("$"):
                body = v[1:-1]
                if body.startswith("[^.]+\\."):
                    wildcard.add(body[len("[^.]+\\."):].replace("\\", "").lower())
        elif etype == "keyword":
            keyword.add(value.lower())
        elif etype == "cidr":
            cidr.add(model.normalize_cidr(value))
        elif etype == "rule":
            rule.add(value)
    return {"suffix": suffix, "exact": exact, "wildcard": wildcard,
            "keyword": keyword, "cidr": cidr, "rule": rule}


def entries_of(doc):
    return [e for cat in doc.categories for e in cat["entries"]]


def roundtrip(label, loaded, fmt, values_only=False):
    source = docmod.from_loaded(loaded)
    try:
        result = source.export(fmt)
    except Exception as exc:  # noqa: BLE001
        check(f"{label} -> {fmt}", False, f"export failed: {exc}")
        return None
    try:
        again = detect.load_any(result["bytes"], result["filename"])
    except Exception as exc:  # noqa: BLE001
        check(f"{label} -> {fmt}", False, f"re-import failed: {exc}")
        return None
    if values_only:
        left = {e.get("value") for e in entries_of(source)}
        right = {e.get("value") for e in entries_of(docmod.from_loaded(again))}
    else:
        left = semantic(entries_of(source))
        right = semantic(entries_of(docmod.from_loaded(again)))
    same = left == right
    if values_only:
        detail = "" if same else f"diff: -{sorted(left - right)} +{sorted(right - left)}"
    else:
        detail = "" if same else f"diff: " + ", ".join(
            f"{k}: -{sorted(left[k] - right[k])} +{sorted(right[k] - left[k])}"
            for k in left if left[k] != right[k])
    check(f"{label} -> {fmt}", same, detail)
    if same and not values_only and left["rule"]:
        check(f"{label} -> {fmt} (no category headers)", b"# " not in result["bytes"], "")
    return again


GEOSITE = {
    "name": "geo.dat", "kind": "geosite", "format": "dat",
    "categories": [
        {"name": "CN", "entries": [
            {"type": "domain", "value": "baidu.com"},
            {"type": "full", "value": "www.zhihu.com"},
            {"type": "keyword", "value": "doubleclick"},
        ]},
        {"name": "ADS", "entries": [
            {"type": "domain", "value": "ads.example.com"},
        ]},
    ],
}

GEOIP = {
    "name": "ip.dat", "kind": "geoip", "format": "dat",
    "categories": [{"name": "CN", "entries": [
        {"type": "cidr", "value": "1.0.1.0/24"},
        {"type": "cidr", "value": "10.0.0.0/8"},
    ]}],
}

DOMAIN_SET = {
    "name": "dom.mrs", "kind": "domain-set", "format": "mrs",
    "categories": [{"name": "dom", "entries": [
        {"type": "pattern", "value": "+.google.com"},
        {"type": "pattern", "value": "*.wild.com"},
        {"type": "pattern", "value": "exact.com"},
    ]}],
}

IP_SET = {
    "name": "ip.mrs", "kind": "ipcidr-set", "format": "mrs",
    "categories": [{"name": "ip", "entries": [
        {"type": "cidr", "value": "10.0.0.0/8"},
        {"type": "cidr", "value": "2001:db8::/32"},
    ]}],
}

RULES = {
    "name": "rules.txt", "kind": "rules", "format": "txt",
    "categories": [{"name": "r", "entries": [
        {"type": "rule", "value": "DOMAIN-SUFFIX,example.com,PROXY"},
        {"type": "rule", "value": "IP-CIDR,10.0.0.0/8,DIRECT,no-resolve"},
    ]}],
}


def main():
    # dat <-> txt keeps types (geosite)
    roundtrip("geosite dat->txt", GEOSITE, "txt")
    # dat -> mrs is lossy for keyword/attrs: check it still exports & re-imports
    source = docmod.from_loaded(GEOSITE)
    result = source.export("mrs")
    check("geosite dat->mrs warns", bool(result["warnings"]), "; ".join(result["warnings"])[:80])

    roundtrip("geosite dat->list", GEOSITE, "list")
    roundtrip("geoip dat->txt", GEOIP, "txt")
    roundtrip("geoip dat->list", GEOIP, "list")
    roundtrip("geoip dat->yaml", GEOIP, "yaml")
    roundtrip("ipset mrs->txt", IP_SET, "txt")
    roundtrip("ipset mrs->list", IP_SET, "list")
    roundtrip("ipset mrs->yaml", IP_SET, "yaml")
    roundtrip("ipset mrs->dat", IP_SET, "dat")
    roundtrip("domainset mrs->txt", DOMAIN_SET, "txt")
    roundtrip("domainset mrs->list", DOMAIN_SET, "list")
    attrs_doc = docmod.from_loaded({"name": "a.dat", "kind": "geosite", "format": "dat", "categories": [
        {"name": "c", "entries": [{"type": "domain", "value": "x.com", "attrs": ["ads"]}]}]})
    check("list warns about attrs", bool(attrs_doc.export("list")["warnings"]))
    check("list keeps clash tokens", b"DOMAIN-SUFFIX,x.com" in attrs_doc.export("list")["bytes"], "")
    roundtrip("domainset mrs->yaml", DOMAIN_SET, "yaml")
    roundtrip("domainset mrs->dat", DOMAIN_SET, "dat")
    roundtrip("rules txt->list", RULES, "list")
    roundtrip("rules txt->yaml", RULES, "yaml")

    # flat text must not contain category comments
    source = docmod.from_loaded(GEOSITE)
    for fmt in ("txt", "list", "yaml"):
        text = source.export(fmt)["bytes"].decode("utf-8")
        check(f"no category header in {fmt}", "# " not in text, text.splitlines()[0] if text else "")
    # text files that are really YAML payload blocks / conf sections
    from core import detect

    payload_text = 'payload:\n  - "DOMAIN-SUFFIX,py.com"\n  - "DOMAIN-KEYWORD,pykw"\n'
    loaded = detect.load_any(payload_text.encode(), "pasted.txt")
    got = [(e["type"], e["value"]) for c in loaded["categories"] for e in c["entries"]]
    check("text file with yaml payload", got == [("domain", "py.com"), ("keyword", "pykw")], str(got))

    section_text = "[Rule]\nDOMAIN-SUFFIX,conf.com\n# note\nDOMAIN,exact.net\n"
    loaded = detect.load_any(section_text.encode(), "ruleset.txt")
    got = [(e["type"], e["value"]) for c in loaded["categories"] for e in c["entries"]]
    check("text file with conf section", got == [("domain", "conf.com"), ("full", "exact.net")], str(got))

    bullet_text = "- a.com\n- \'b.com\'\n"
    loaded = detect.load_any(bullet_text.encode(), "bullets.txt")
    got = [(e["type"], e["value"]) for c in loaded["categories"] for e in c["entries"]]
    check("text file with yaml bullets", got == [("domain", "a.com"), ("domain", "b.com")], str(got))

    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        print("failed:", ", ".join(FAILED))
    return 1 if FAILED else 0


if __name__ == "__main__":
    raise SystemExit(main())
