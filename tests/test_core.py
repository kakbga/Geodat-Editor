"""Core tests: encoders, document editing, detection and exports."""
import gzip
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "src")
sys.path.insert(0, SRC)
sys.path.insert(0, os.path.join(ROOT, "vendor"))

from core import detect, doc as docmod, geodat, mrs  # noqa: E402

PASSED, FAILED = [], []


def check(name, ok, detail=""):
    (PASSED if ok else FAILED).append(name)
    print(f"{'PASS' if ok else 'FAIL'} {name}  {detail}")


def geosite_doc():
    return {
        "name": "geo.dat", "kind": "geosite", "format": "dat",
        "categories": [
            {"name": "CN", "entries": [
                {"type": "domain", "value": "baidu.com"},
                {"type": "full", "value": "www.qq.com"},
            ]},
            {"name": "ADS", "entries": [
                {"type": "keyword", "value": "doubleclick"},
                {"type": "regexp", "value": "^ad[0-9]+\\."},
                {"type": "domain", "value": "ads.example.com"},
            ]},
        ],
    }


def main() -> int:
    # ---- geosite DAT round trip
    doc = geosite_doc()
    blob = geodat.write_geosite(doc["categories"])
    back = geodat.read_geosite(blob)
    total = sum(len(c["entries"]) for c in back)
    check("geosite roundtrip", total == 5, f"{total} entries")
    check("geosite keeps categories", [c["name"] for c in back] == ["CN", "ADS"],
          [c["name"] for c in back])
    kinds = {(e["type"], e["value"]) for c in back for e in c["entries"]}
    check("geosite keeps types", ("domain", "baidu.com") in kinds and ("keyword", "doubleclick") in kinds,
          str(sorted(kinds)[:4]))

    # ---- geoip DAT round trip
    ip_doc = {"name": "ip.dat", "kind": "geoip", "format": "dat", "categories": [
        {"name": "CN", "entries": [{"type": "cidr", "value": "10.0.0.0/8"},
                                   {"type": "cidr", "value": "2001:db8::/32"}]}]}
    ip_blob = geodat.write_geoip(ip_doc["categories"])
    ip_back = geodat.read_geoip(ip_blob)
    values = [e["value"] for e in ip_back[0]["entries"]]
    check("geoip roundtrip", values == ["10.0.0.0/8", "2001:db8::/32"], values)

    # ---- gzip wrapped geosite
    gz = gzip.compress(blob)
    loaded = detect.load_any(gz, "geosite.dat")
    check("geosite gzip", loaded["kind"] == "geosite"
          and sum(len(c["entries"]) for c in loaded["categories"]) == 5, loaded["kind"])

    # ---- MRS domain
    domain_doc = {"name": "d.mrs", "kind": "domain-set", "format": "mrs", "categories": [
        {"name": "c", "entries": [{"type": "pattern", "value": "+.a.com"},
                                  {"type": "pattern", "value": "b.com"}]}]}
    mrs_blob = mrs.write_mrs("domain", domain_doc["categories"][0]["entries"])
    check("mrs magic", mrs_blob[:4] == b"\x28\xb5\x2f\xfd", mrs_blob[:4].hex())
    mrs_back = mrs.read_mrs(mrs_blob)
    values = sorted(e["value"] for e in mrs_back["entries"])
    check("mrs domain roundtrip", "+.a.com" in values and "b.com" in values, values)
    tricky_entries = [
        {"type": "pattern", "value": "+.plus.com"},
        {"type": "pattern", "value": ".subonly.com"},
        {"type": "pattern", "value": "sub.*.wild.com"},
    ]
    tricky_back = mrs.read_mrs(mrs.write_mrs("domain", tricky_entries))
    tricky_values = sorted(e["value"] for e in tricky_back["entries"])
    check("mrs domain keeps .x and mid wildcard",
          tricky_values == ["+.plus.com", ".subonly.com", "sub.*.wild.com"],
          str(tricky_values))

    # ---- MRS ipcidr
    ipset = {"name": "i.mrs", "kind": "ipcidr-set", "format": "mrs", "categories": [
        {"name": "c", "entries": [{"type": "cidr", "value": "192.168.0.0/24"},
                                  {"type": "cidr", "value": "192.168.1.0/24"}]}]}
    ip_mrs = mrs.write_mrs("ipcidr", ipset["categories"][0]["entries"])
    ip_back_mrs = mrs.read_mrs(ip_mrs)
    check("mrs ipcidr merges ranges",
          all(e["type"] == "cidr" for e in ip_back_mrs["entries"]),
          [e["value"] for e in ip_back_mrs["entries"]])

    # ---- text / yaml parsing
    text_doc = detect.load_any(b"domain:a.com\nfull:b.com\n", "x.txt")
    check("text parsing", text_doc["kind"] == "geosite"
          and len(text_doc["categories"][0]["entries"]) == 2, text_doc["kind"])
    yaml_doc = detect.load_any(b'payload:\n  - "DOMAIN-SUFFIX,a.com"\n', "x.yaml")
    check("yaml parsing", yaml_doc["kind"] == "geosite", yaml_doc["kind"])
    provider = detect.load_any(
        b'payload:\n  - "+.a.com"\n  - "b.com"\n'
        b'  - ".sub.a.com"\n  - "sub.*.a.com"\n', "provider.yaml")
    provider_got = [(e["type"], e["value"]) for e in provider["categories"][0]["entries"]]
    check("yaml domain provider parses",
          provider["kind"] == "domain-set" and provider_got == [
              ("pattern", "+.a.com"),
              ("full", "b.com"),
              ("pattern", ".sub.a.com"),
              ("pattern", "sub.*.a.com"),
          ], f'{provider["kind"]} {provider_got}')
    ip_provider = detect.load_any(
        b'payload:\n  - "10.0.0.0/8"\n  - "2001:db8::/32"\n', "ip.yaml")
    ip_provider_got = [(e["type"], e["value"]) for e in ip_provider["categories"][0]["entries"]]
    check("yaml ipcidr provider parses",
          ip_provider["kind"] == "ipcidr-set" and ip_provider_got == [
              ("cidr", "10.0.0.0/8"),
              ("cidr", "2001:db8::/32"),
          ], f'{ip_provider["kind"]} {ip_provider_got}')
    yaml_rules = detect.load_any(
        b'rules:\n  - "DOMAIN-REGEX,^a{1,2}$,PROXY"\n', "rules.yaml")
    yaml_payload = detect.load_any(
        b'payload:\n  - "DOMAIN-REGEX,^a{1,2}$,PROXY"\n', "payload.yaml")
    rules_entry = yaml_rules["categories"][0]["entries"][0]
    payload_entry = yaml_payload["categories"][0]["entries"][0]
    check("yaml rules: regex target is last",
          rules_entry.get("value") == "^a{1,2}$" and rules_entry.get("policy") == "PROXY",
          str(rules_entry))
    check("yaml payload: regex keeps commas",
          payload_entry.get("value") == "^a{1,2}$,PROXY" and "policy" not in payload_entry,
          str(payload_entry))
    conf_regex = detect.load_any(b"DOMAIN-REGEX,^a$,PROXY\n", "x.conf")
    list_regex = detect.load_any(b"DOMAIN-REGEX,^a$,PROXY\n", "x.list")
    conf_entry = conf_regex["categories"][0]["entries"][0]
    list_entry = list_regex["categories"][0]["entries"][0]
    check(".conf regex has a target", conf_entry.get("policy") == "PROXY", str(conf_entry))
    check(".list regex is payload", list_entry.get("value") == "^a$,PROXY"
          and "policy" not in list_entry, str(list_entry))

    # ---- document editing
    d = docmod.from_loaded(geosite_doc())
    check("summary", d.summary()["stats"] == {"categories": 2, "entries": 5}, d.summary()["stats"])
    page = d.entries_page(0, "", 0, 10)
    check("entries page", page["total"] == 2 and page["items"][0]["value"] == "baidu.com", page["total"])
    result = d.paste(0, "domain:new.com\ndomain:new.com\nbad value")
    check("paste duplicates", result["added"] == 1 and result["duplicates"] == 1, result)
    check("paste invalid", len(result["invalid"]) == 1, result["invalid"][:1])
    d.update_entry(0, 1, {"type": "full", "value": "QQ.com"})
    check("entry edit normalizes", d.entries_page(0)["items"][1]["value"] == "qq.com",
          d.entries_page(0)["items"][1])
    d.add_category("NEW")
    check("add category", len(d.categories) == 3)
    d.rename_category(2, "RENAMED")
    check("rename category", d.categories[2]["name"] == "RENAMED")
    d.delete_category(2)
    check("delete category", len(d.categories) == 2)

    # ---- detection / validation
    for name, payload in (("x.dat", b"garbage"), ("x.mrs", b"garbage"),
                          ("x.yaml", b"garbage"), ("x.txt", b"\x89PNG\r\n\x1a\n")):
        ok = True
        try:
            detect.load_any(payload, name)
            ok = False
        except detect.ValidationError:
            ok = True
        check(f"rejects garbage {name}", ok)

    # ---- exports
    text = d.export("txt")
    check("export txt", b"domain:" in text["bytes"], text["bytes"][:30])
    lst = d.export("list")
    check("export list", b"DOMAIN-SUFFIX" in lst["bytes"], lst["bytes"][:30])
    yml = d.export("yaml")
    check("export yaml", b"payload:" in yml["bytes"], yml["bytes"][:20])
    dat = d.export("dat")
    dat_back = geodat.read_geosite(dat["bytes"])
    expected = sum(len(c["entries"]) for c in d.categories)
    check("export dat", sum(len(c["entries"]) for c in dat_back) == expected, dat["bytes"][:4].hex())

    # ---- geosite -> mrs
    mrs_out = d.export_for_client("mihomo", "mrs-domain")
    check("geosite to mrs", mrs_out["bytes"][:4] == b"\x28\xb5\x2f\xfd", mrs_out["bytes"][:4].hex())

    # ---- dat kind detection
    check("dat kind geosite", detect.load_any(blob, "a.dat")["kind"] == "geosite")
    check("dat kind geoip", detect.load_any(ip_blob, "b.dat")["kind"] == "geoip")

    # ---- performance: build a 50k document and page/search it
    big = {"name": "big", "kind": "geosite", "format": "dat", "categories": [
        {"name": "c", "entries": [{"type": "domain", "value": f"d{i}.example.com"} for i in range(50000)]}]}
    start = time.time()
    big_doc = docmod.from_loaded(big)
    parse_time = time.time() - start
    start = time.time()
    big_doc.entries_page(0, "", 0, 100)
    page_time = (time.time() - start) * 1000
    start = time.time()
    hits = big_doc.entries_page(0, "d49999", 0, 100)
    search_time = (time.time() - start) * 1000
    check("performance", parse_time < 5 and page_time < 50 and hits["total"] == 1,
          f"parse {parse_time:.2f}s · page {page_time:.1f}ms · search {search_time:.1f}ms")

    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    raise SystemExit(main())
