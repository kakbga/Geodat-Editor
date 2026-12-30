"""Rule type tests: 16 types, Clash/QX tokens, DAT/MRS limits."""
import os
import re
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

    glob_entry = model.parse_clash_rule("DOMAIN-WILDCARD,*.example.com")
    partial_entry = model.parse_clash_rule("DOMAIN-WILDCARD,api-?.example.com")
    check("DOMAIN-WILDCARD is a glob",
          glob_entry["type"] == "wildcard"
          and model.domain_matches(glob_entry, "a.b.example.com")
          and not model.domain_matches(glob_entry, "example.com")
          and partial_entry["type"] == "wildcard"
          and model.domain_matches(partial_entry, "api-1.example.com")
          and not model.domain_matches(partial_entry, "api-12.example.com"),
          f"{glob_entry} / {partial_entry}")

    check("regexp keeps escapes and is case-insensitive",
          model.domain_matches({"type": "regexp", "value": r"^\S+$"}, "abc.com")
          and model.domain_matches({"type": "regexp", "value": r"^\D+$"}, "abc.com")
          and model.domain_matches({"type": "regexp", "value": r"^abc\Z"}, "abc")
          and model.domain_matches({"type": "regexp", "value": r"^ABC\.COM$"}, "abc.com"), "")

    reg_policy = model.parse_clash_rule("DOMAIN-REGEX,^a{1,2}$,PROXY")
    reg_payload = model.parse_clash_rule("DOMAIN-REGEX,^a{1,2}$,PROXY", target=False)
    proc_reg = model.parse_clash_rule("PROCESS-NAME-REGEX,^a{1,2}$,DIRECT")
    check("regex policy is the last column",
          reg_policy == {"type": "regexp", "value": "^a{1,2}$", "policy": "PROXY"}, str(reg_policy))
    check("provider regex payload keeps its comma",
          reg_payload["type"] == "regexp" and reg_payload["value"] == "^a{1,2}$,PROXY"
          and "policy" not in reg_payload, str(reg_payload))
    check("process regex policy is parsed",
          proc_reg.get("type") == "process" and proc_reg.get("token") == "PROCESS-NAME-REGEX"
          and proc_reg.get("value") == "^a{1,2}$" and proc_reg.get("policy") == "DIRECT",
          str(proc_reg))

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

    # domain-set patterns and DOMAIN-WILDCARD globs have different semantics
    check("geosite encodes .x as subdomain regex",
          model.geosite_encode({"type": "pattern", "value": ".onlysub.com"})[:2]
          == (1, r"^(?:[^.]+\.)+onlysub\.com$"), "")
    check("geosite encodes a mid-name wildcard",
          model.geosite_encode({"type": "pattern", "value": "sub.*.example.com"})[:2]
          == (1, r"^sub\.[^.]+\.example\.com$"), "")
    enc_code, enc_rx, _ = model.geosite_encode(
        {"type": "wildcard", "value": "api-?.example.com"})
    check("geosite encodes DOMAIN-WILDCARD glob",
          enc_code == 1 and re.fullmatch(enc_rx, "api-1.example.com")
          and not re.fullmatch(enc_rx, "api-12.example.com"), enc_rx)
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
    check("list converts .x but skips label wildcard",
          "DOMAIN-WILDCARD,*.onlysub.com" in listed_body
          and "sub.*.example.com" not in listed_body
          and "DOMAIN-SUFFIX,ok.com" in listed_body
          and any("PATTERN" in w for w in listed["warnings"]),
          listed_body.replace("\n", " | "))

    source_doc = docmod.from_loaded({
        "name": "src.list", "kind": "rules", "format": "list",
        "categories": [{"name": "c", "entries": [
            {"type": "cidr", "value": "10.0.0.0/8"},
            {"type": "cidr", "value": "10.1.0.0/16", "token": "SRC-IP-CIDR"},
            {"type": "cidr", "value": "10.2.0.0/16", "options": ["src"]},
        ]}],
    })
    hit1 = source_doc.lookup("10.1.2.3")
    hit2 = source_doc.lookup("10.2.3.4")
    check("lookup ignores source IP rules",
          hit1["total"] == 1 and hit2["total"] == 1
          and hit1["matches"][0]["value"] == "10.0.0.0/8", f'{hit1["total"]} / {hit2["total"]}')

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
