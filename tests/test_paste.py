"""Paste matrix + lookup scope tests."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "src")
sys.path.insert(0, SRC)
sys.path.insert(0, os.path.join(ROOT, "vendor"))

from core import doc as docmod  # noqa: E402

PASSED, FAILED = [], []


def check(name, ok, detail=""):
    if ok:
        PASSED.append(name)
        print(f"PASS {name}  {detail}")
    else:
        FAILED.append(name)
        print(f"FAIL {name}  {detail}")


def types_of(doc):
    return [(e["type"], e["value"]) for e in doc.entries_page(0, "", 0, 500)["items"]]


def main():
    # everything can be pasted into a geosite document now
    doc = docmod.new_document("geosite", "dat", "g")
    result = doc.paste(0, "\n".join([
        "google.com",
        "DOMAIN-KEYWORD,doubleclick",
        "host-suffix,qx.com,proxy",
        "IP-CIDR,10.0.0.0/8,no-resolve",
        "GEOSITE,cn,DIRECT",
        "# a comment",
        "- full:www.google.com",
        "cidr:1.2.3.0/24",
    ]))
    got = types_of(doc)
    check("geosite doc accepts mixed lines", result["added"] == 7 and not result["invalid"],
          f'{result["added"]} added, invalid={result["invalid"]}')
    check("clash keyword token", ("keyword", "doubleclick") in got, str(got))
    check("qx token", ("domain", "qx.com") in got, str(got))
    check("ip token", ("cidr", "10.0.0.0/8") in got, str(got))
    check("geosite ref", ("geosite", "cn") in got, str(got))
    check("comment skipped", not any(v.startswith("#") for _, v in got), str(got))
    check("yaml bullet stripped", ("full", "www.google.com") in got, str(got))
    check("cidr prefix", ("cidr", "1.2.3.0/24") in got, str(got))

    # rules document: bare domains become domains, tokens become typed entries
    rules = docmod.new_document("rules", "list", "r")
    rules.paste(0, "plain.com\nDOMAIN-SUFFIX,x.com\nMATCH,DIRECT\n")
    got = types_of(rules)
    check("rules doc bare domain", ("domain", "plain.com") in got, str(got))
    check("rules doc token", ("domain", "x.com") in got, str(got))
    check("rules doc raw rule kept", ("rule", "MATCH,DIRECT") in got, str(got))

    # forced type
    forced = docmod.new_document("geosite", "dat", "f")
    forced.paste(0, "a.com\nb.com\nDOMAIN-SUFFIX,c.com", forced_type="full")
    got = types_of(forced)
    check("forced type", got == [("full", "a.com"), ("full", "b.com"), ("full", "c.com")], str(got))

    # ip documents reject domains with a reason
    ip_doc = docmod.new_document("geoip", "dat", "ip")
    result = ip_doc.paste(0, "example.com\n10.0.0.0/8\n")
    check("ip doc rejects domain", result["added"] == 1 and len(result["invalid"]) == 1,
          f'{result["added"]} added / {len(result["invalid"])} invalid')

    # lookup scope
    scope = docmod.new_document("geosite", "dat", "scope")
    scope.add_category("Second")
    scope.paste(0, "domain:google.com")
    scope.paste(1, "domain:google.com")
    check("lookup all categories", scope.lookup("www.google.com")["total"] == 2)
    check("lookup current category", scope.lookup("www.google.com", cat_index=1)["total"] == 1)

    # match vs contains: a parent domain must not "match" exact child rules,
    # but contains mode should list the related rules
    apple = docmod.from_loaded({"name": "g.dat", "kind": "geosite", "format": "dat", "categories": [{
        "name": "APPLE-CN", "entries": [
            {"type": "full", "value": "apps.apple.com"},
            {"type": "full", "value": "www.apple.com"},
        ]}]})
    check("match parent domain", apple.lookup("apple.com")["total"] == 0)
    check("match exact child", apple.lookup("apps.apple.com")["total"] == 1)
    contains = apple.lookup("apple.com", mode="contains")
    check("contains related rules", contains["total"] == 2 and contains["mode"] == "contains",
          str([m["value"] for m in contains["matches"]]))

    # category search: names only, exact first, empty categories visible
    cats = docmod.new_document("geosite", "dat", "cats")
    cats.add_category("category-1564")
    cats.add_category("apple")
    cats.add_category("apple-extra")
    cats.paste(1, "domain:example.org")
    check("empty category findable", [c["name"] for c in cats.category_list("category-1564")] ==
          ["category-1564"])
    check("category search case-insensitive",
          [c["name"] for c in cats.category_list("CATEGORY-1564")] == ["category-1564"])
    check("category search ignores rule text", cats.category_list("example.org") == [])
    ordered = [c["name"] for c in cats.category_list("apple")]
    check("exact match first", ordered == ["apple", "apple-extra"], str(ordered))

    # all-categories browser
    all_doc = docmod.new_document("geosite", "dat", "all")
    all_doc.add_category("B-group")
    all_doc.paste(0, "domain:a.com\ndomain:b.com")
    all_doc.paste(1, "domain:apple.com")
    page0 = all_doc.entries_all_page("", 0, 2)
    check("all page size", page0["total"] == 3 and len(page0["items"]) == 2, str(page0["total"]))
    check("all page carries category", page0["items"][0]["catName"] == "default", str(page0["items"][0]))
    page1 = all_doc.entries_all_page("", 2, 2)
    check("all page crosses categories", page1["items"][0]["catName"] == "B-group",
          str(page1["items"][0]))
    found = all_doc.entries_all_page("apple", 0, 5)
    check("all page search", found["total"] == 1 and found["items"][0]["value"] == "apple.com",
          str(found))

    # copy: plain values vs rule lines
    copy_doc = docmod.new_document("rules", "list", "copy")
    copy_doc.paste(0, "DOMAIN-SUFFIX,apple.com\nDOMAIN,www.apple.com\nIP-CIDR,10.0.0.0/8,no-resolve")
    values = copy_doc.copy_text(cat_index=0, indices=[0, 2])
    check("copy values", values["text"] == "apple.com\n10.0.0.0/8", repr(values["text"]))
    rules = copy_doc.copy_text(cat_index=0, indices=[0, 1, 2], mode="rules")
    check("copy rule lines",
          rules["text"] == "DOMAIN-SUFFIX,apple.com\nDOMAIN,www.apple.com\nIP-CIDR,10.0.0.0/8,no-resolve",
          repr(rules["text"]))
    check("copy whole category", copy_doc.copy_text(cat_index=0)["count"] == 3)
    check("copy respects query", copy_doc.copy_text(cat_index=0, query="apple")["count"] == 2)
    check("copy limit is 200000", copy_doc.COPY_LIMIT == 200000, str(copy_doc.COPY_LIMIT))

    # paste presets: one per exported text format
    cases = [
        ("mihomo:yaml-classical", "DOMAIN-SUFFIX, a.com, no-resolve", ("domain", "a.com")),
        ("mihomo:yaml-rules", 'DOMAIN,b.com', ("full", "b.com")),
        ("qx:list", "host-keyword, ads, REJECT", ("keyword", "ads")),
        ("surge:list", "DOMAIN-SUFFIX,c.com", ("domain", "c.com")),
        ("surge:conf", "DOMAIN,d.com", ("full", "d.com")),
        ("txt:rules", "DOMAIN-KEYWORD,e", ("keyword", "e")),
        ("txt:domains", "f.com", ("domain", "f.com")),
        ("v2ray:geosite-text", "full:g.com @ads", ("full", "g.com")),
        ("v2ray:geoip-text", "10.0.0.0/8", ("cidr", "10.0.0.0/8")),
    ]
    for preset, line, expected in cases:
        doc = docmod.new_document("geosite", "dat", "preset")
        doc.paste(0, line, preset=preset)
        items = doc.entries_page(0)["items"]
        got = (items[0]["type"], items[0]["value"]) if items else None
        check(f"preset {preset}", got == expected, str(got))

    yaml_doc = docmod.new_document("geosite", "dat", "yaml-preset")
    yaml_doc.paste(0, '- "DOMAIN-SUFFIX, y.com"', preset="mihomo:yaml-classical")
    items = yaml_doc.entries_page(0)["items"]
    check("preset strips yaml bullet+quotes",
          items and (items[0]["type"], items[0]["value"]) == ("domain", "y.com"),
          str(items[:1]))

    bad = docmod.new_document("geoip", "dat", "bad")
    result = bad.paste(0, "example.com", preset="v2ray:geoip-text")
    check("geoip preset rejects domains", result["added"] == 0 and result["invalid"], str(result["invalid"])[:60])

    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    raise SystemExit(main())
