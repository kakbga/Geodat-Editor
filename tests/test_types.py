"""Rule type tests: 16 types, Clash/QX tokens, DAT/MRS limits."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "src")
sys.path.insert(0, SRC)
sys.path.insert(0, os.path.join(ROOT, "vendor"))

from core import doc as docmod, model  # noqa: E402

PASSED, FAILED = [], []


def check(name, ok, detail=""):
    (PASSED if ok else FAILED).append(name)
    print(f"{'PASS' if ok else 'FAIL'} {name}  {detail}")


CLASH_CASES = [
    ("DOMAIN-SUFFIX,example.com,PROXY", "domain", "example.com"),
    ("DOMAIN,x.com", "full", "x.com"),
    ("DOMAIN-KEYWORD,colab", "keyword", "colab"),
    ("DOMAIN-REGEX,^ads?\\..*$", "regexp", "^ads?\\..*$"),
    ("DOMAIN-WILDCARD,*.x.com", "wildcard", "*.x.com"),
    ("IP-CIDR,10.0.0.0/8,no-resolve", "cidr", "10.0.0.0/8"),
    ("IP-CIDR6,2001:db8::/32", "cidr", "2001:db8::/32"),
    ("SRC-IP-CIDR,192.168.0.0/16", "cidr", "192.168.0.0/16"),
    ("GEOSITE,cn,DIRECT", "geosite", "cn"),
    ("GEOIP,CN", "geoip", "CN"),
    ("RULE-SET,adblock,DIRECT", "rule-set", "adblock"),
    ("PROCESS-NAME,Telegram.exe,DIRECT", "process", "Telegram.exe"),
    ("DST-PORT,443,PROXY", "port", "443"),
    ("NETWORK,udp,DIRECT", "network", "udp"),
    ("AND,((DOMAIN,x.com),(NETWORK,UDP)),PROXY", "logic", None),
    ("MATCH,DIRECT", "rule", None),
]

QX_CASES = [
    ("host-suffix,smoot.apple.com", "domain", "smoot.apple.com"),
    ("host,apple-relay.apple.com", "full", "apple-relay.apple.com"),
    ("host-keyword,doubleclick", "keyword", "doubleclick"),
    ("ip-cidr,10.0.0.0/8", "cidr", "10.0.0.0/8"),
    ("ip6-cidr,2001:db8::/32", "cidr", "2001:db8::/32"),
    ("geoip,CN", "geoip", "CN"),
]


def main() -> int:
    meta = model.TYPE_META
    check("16 types", len(meta) == 16, sorted(meta))
    for etype, item in meta.items():
        check(f"type {etype} meta", bool(item.get("label")) and bool(item.get("group"))
              and bool(item.get("param")), item.get("label"))
    groups = {item["group"] for item in meta.values()}
    check("groups", groups == {"L1", "L2", "L3", "L4"}, sorted(groups))

    for line, expected_type, expected_value in CLASH_CASES:
        entry = model.parse_clash_rule(line)
        ok = entry["type"] == expected_type
        if expected_value is not None:
            ok = ok and entry["value"] == expected_value
        check(f"parse clash {expected_type}", ok, entry)

    for line, expected_type, expected_value in QX_CASES:
        entry = model.parse_clash_rule(line)
        check(f"parse qx {expected_type}", entry["type"] == expected_type
              and entry["value"] == expected_value, entry)

    sub_pattern = {"type": "pattern", "value": ".onlysub.com"}
    mid_pattern = {"type": "pattern", "value": "sub.*.example.com"}
    check("pattern .x excludes the apex",
          not model.domain_matches(sub_pattern, "onlysub.com")
          and model.domain_matches(sub_pattern, "a.onlysub.com"), "")
    check("pattern wildcard can sit mid-name",
          model.domain_matches(mid_pattern, "sub.a.example.com")
          and not model.domain_matches(mid_pattern, "sub.a.b.example.com")
          and not model.domain_matches(mid_pattern, "sub.example.com"), "")

    # render back
    for line, expected_type, expected_value in CLASH_CASES:
        entry = model.parse_clash_rule(line)
        rendered = model.clash_rule_for(entry)
        if expected_type in ("rule", "logic"):
            check("render raw rule", rendered == line, rendered)
        else:
            head = rendered.split(",", 1)[0].strip().upper()
            check(f"render {expected_type}", head in model.CLASH_TOKEN_TYPES and (expected_value is None or expected_value in rendered),
                  rendered)

    # mihomo-only patterns: DAT writes regexps, classical .list cannot carry `.x`
    check("geosite encodes .x as subdomain regex",
          model.geosite_encode({"type": "pattern", "value": ".onlysub.com"})[:2]
          == (1, r"^(?:[^.]+\.)+onlysub\.com$"), "")
    check("geosite encodes a mid-name wildcard",
          model.geosite_encode({"type": "pattern", "value": "sub.*.example.com"})[:2]
          == (1, r"^sub\.[^.]+\.example\.com$"), "")
    pattern_doc = docmod.from_loaded({
        "name": "patterns.yaml", "kind": "rules", "format": "yaml",
        "categories": [{"name": "c", "entries": [
            {"type": "pattern", "value": ".onlysub.com"},
            {"type": "pattern", "value": "sub.*.example.com"},
            {"type": "domain", "value": "ok.com"},
        ]}],
    })
    listed = pattern_doc.export("list")
    listed_body = listed["bytes"].decode()
    check("list skips .x but keeps mid wildcard",
          "onlysub" not in listed_body
          and "DOMAIN-WILDCARD,sub.*.example.com" in listed_body
          and "DOMAIN-SUFFIX,ok.com" in listed_body
          and any("PATTERN" in w for w in listed["warnings"]),
          listed_body.replace("\n", " | "))

    # DAT / MRS cannot carry references or raw rules
    l1 = [{"type": "domain", "value": "a.com"}, {"type": "full", "value": "b.com"},
          {"type": "keyword", "value": "kw"}, {"type": "cidr", "value": "10.0.0.0/8"}]
    d = docmod.from_loaded({"name": "t.dat", "kind": "geosite", "format": "dat",
                            "categories": [{"name": "c", "entries": l1}]})
    check("dat keeps L1", len(d.export("dat")["bytes"]) > 8, len(d.export("dat")["bytes"]))
    refs = [{"type": "geoip", "value": "CN"}, {"type": "process", "value": "x.exe"},
            {"type": "rule", "value": "MATCH,DIRECT"}]
    d2 = docmod.from_loaded({"name": "t.dat", "kind": "geosite", "format": "dat",
                             "categories": [{"name": "c", "entries": l1 + refs}]})
    dat_out = d2.export("dat")
    check("dat warns skips", bool(dat_out["warnings"]), dat_out["warnings"][:1])
    mrs_out = d2.export_for_client("mihomo", "mrs-domain")
    check("mrs warns skips", bool(mrs_out["warnings"]), mrs_out["warnings"][:1])

    # geosite text export keeps everything
    txt = d2.export("txt")["bytes"].decode()
    check("txt keeps everything", "keyword:" in txt and "10.0.0.0/8" in txt, txt[:60])

    # a pure-reference document cannot be written to DAT at all
    refs_only = docmod.from_loaded({"name": "r.dat", "kind": "rules", "format": "list",
                                    "categories": [{"name": "c", "entries": [
                                        {"type": "geosite", "value": "cn"}]}]})
    refused = False
    try:
        refs_only.export("dat")
    except Exception:  # noqa: BLE001
        refused = True
    check("refs refuse dat", refused)

    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    raise SystemExit(main())
