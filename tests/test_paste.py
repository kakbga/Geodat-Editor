"""Paste matrix + lookup scope tests."""
import os
import sys
import time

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
    check("copy limit is 500000", copy_doc.COPY_LIMIT == 500000, str(copy_doc.COPY_LIMIT))

    # paste presets: one per exported text format
    cases = [
        ("mihomo:yaml-classical", "DOMAIN-SUFFIX, a.com, no-resolve", ("domain", "a.com")),
        ("mihomo:yaml-rules", 'DOMAIN,b.com', ("full", "b.com")),
        ("mihomo:yaml-domain", "+.p.com", ("pattern", "+.p.com")),
        ("mihomo:yaml-domain", ".onlysub.p.com", ("pattern", ".onlysub.p.com")),
        ("mihomo:yaml-domain", "*.wild.p.com", ("pattern", "*.wild.p.com")),
        ("mihomo:yaml-domain", "sub.*.mid.p.com", ("pattern", "sub.*.mid.p.com")),
        ("mihomo:yaml-domain", "exact.p.com", ("full", "exact.p.com")),
        ("mihomo:yaml-ipcidr", "10.0.0.0/8", ("cidr", "10.0.0.0/8")),
        ("mihomo:domain-text", "*.wild.t.com", ("pattern", "*.wild.t.com")),
        ("mihomo:domain-text", "exact.t.com", ("full", "exact.t.com")),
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

    provider_doc = docmod.new_document("domain-set", "yaml", "provider-preset")
    result = provider_doc.paste(
        0, 'payload:\n  - "+.p.com"\n  - "q.com"\n', preset="mihomo:yaml-domain")
    check("yaml domain preset skips header and quotes",
          result["added"] == 2 and not result["invalid"]
          and types_of(provider_doc) == [("pattern", "+.p.com"), ("full", "q.com")],
          f'{result["added"]} {types_of(provider_doc)}')

    domain_set_doc = docmod.new_document("domain-set", "yaml", "domain-set-auto")
    domain_set_doc.paste(0, "*.wild.d.com\nexact.d.com\n+.plus.d.com\n.sub.d.com\n")
    check("domain-set paste uses pattern semantics",
          types_of(domain_set_doc) == [
              ("pattern", "*.wild.d.com"),
              ("pattern", "exact.d.com"),
              ("pattern", "+.plus.d.com"),
              ("pattern", ".sub.d.com"),
          ], str(types_of(domain_set_doc)))

    # a whole mihomo rule-provider payload block (with header and quoted lines)
    yaml_block = "\n".join([
        "payload:",
        '  - "DOMAIN-SUFFIX,hongguoapp.com"',
        '  - "DOMAIN-SUFFIX,pangolin-sdk-toutiao.com"',
        '  - "DOMAIN-KEYWORD,hongguo.ad"',
        '  - \'DOMAIN-KEYWORD,single-quoted\'',
    ])
    block_doc = docmod.new_document("rules", "yaml", "block")
    result = block_doc.paste(0, yaml_block)
    got = types_of(block_doc)
    check("yaml payload header skipped", result["added"] == 4 and not result["invalid"],
          f"added={result['added']} invalid={result['invalid']}")
    check("yaml quoted lines parsed as rules",
          got == [("domain", "hongguoapp.com"), ("domain", "pangolin-sdk-toutiao.com"),
                  ("keyword", "hongguo.ad"), ("keyword", "single-quoted")], str(got))

    # every quote flavour that shows up in real pasted files
    quote_doc = docmod.new_document("rules", "list", "quotes")
    quote_doc.paste(0, "\n".join([
        '- "DOMAIN-SUFFIX,ascii-double.com"',
        "- 'DOMAIN-SUFFIX,ascii-single.com'",
        "- \u201cDOMAIN-SUFFIX,wide-double.com\u201d",
        "- \u2018DOMAIN-SUFFIX,wide-single.com\u2019",
    ]))
    check("strips ascii and full-width quotes",
          types_of(quote_doc) == [("domain", "ascii-double.com"), ("domain", "ascii-single.com"),
                                  ("domain", "wide-double.com"), ("domain", "wide-single.com")],
          str(types_of(quote_doc)))

    # a lone trailing quote is not a pair, so the line stays as raw text
    lone_doc = docmod.new_document("rules", "list", "lone-quote")
    lone_doc.paste(0, 'DOMAIN-SUFFIX,lone.com"')
    check("unpaired quote left alone", types_of(lone_doc) == [("rule", 'DOMAIN-SUFFIX,lone.com"')],
          str(types_of(lone_doc)))

    # `rules:` header and unquoted bullets behave the same
    rules_block = "\n".join(["rules:", "- DOMAIN,plain.example", "- full:exact.example"])
    rules_doc = docmod.new_document("rules", "list", "rules-block")
    result = rules_doc.paste(0, rules_block)
    check("rules header skipped", result["added"] == 2 and not result["invalid"],
          f"added={result['added']} invalid={result['invalid']}")
    check("unquoted bullets parsed", types_of(rules_doc) == [("full", "plain.example"),
                                                             ("full", "exact.example")],
          str(types_of(rules_doc)))

    # quoted ip-cidr lines still land as cidr in an IP document
    ip_block = "\n".join(["payload:", '  - "IP-CIDR,10.0.0.0/8,no-resolve"'])
    ip_doc = docmod.new_document("geoip", "dat", "ip-block")
    ip_doc.paste(0, ip_block)
    check("quoted ip-cidr parsed", types_of(ip_doc) == [("cidr", "10.0.0.0/8")], str(types_of(ip_doc)))

    bad = docmod.new_document("geoip", "dat", "bad")
    result = bad.paste(0, "example.com", preset="v2ray:geoip-text")
    check("geoip preset rejects domains", result["added"] == 0 and result["invalid"], str(result["invalid"])[:60])

    # --- line noise: comments, BOM, .conf section headers -------------------
    noisy = docmod.new_document("rules", "list", "noisy")
    noisy.paste(0, "\n".join([
        "[Rule]",
        "DOMAIN-SUFFIX,a.com # trailing note",
        "// a full-line comment",
        "\ufeffDOMAIN,b.com",
        "[Host]",
        "DOMAIN,c.com",
    ]), preset="surge:conf")
    check("comments/bom/sections stripped",
          types_of(noisy) == [("domain", "a.com"), ("full", "b.com"), ("full", "c.com")],
          str(types_of(noisy)))

    # --- bare values get the right type in a rule-set document --------------
    bare = docmod.new_document("rules", "list", "bare")
    bare.paste(0, "\n".join(["*.wild.com", "+.suffix.com", "^ads\\.", "10.0.0.0/8", "plain.com"]))
    check("bare values classified",
          types_of(bare) == [("wildcard", "*.wild.com"), ("pattern", "+.suffix.com"),
                             ("regexp", "^ads\\."), ("cidr", "10.0.0.0/8"),
                             ("domain", "plain.com")],
          str(types_of(bare)))

    # `DOMAIN,*.x` is a literal DOMAIN rule (only DOMAIN-WILDCARD is a glob)
    wild = docmod.new_document("rules", "list", "wild")
    wild.paste(0, "DOMAIN,*.cdn.com")
    check("DOMAIN with * stays literal", types_of(wild) == [("full", "*.cdn.com")],
          str(types_of(wild)))

    # --- regex that contains commas ----------------------------------------
    rx = docmod.new_document("rules", "list", "rx")
    rx.paste(0, "DOMAIN-REGEX,^a{1,2}$,\nDOMAIN-REGEX,^b{2,3}$")
    check("regex keeps inner commas, drops trailing",
          types_of(rx) == [("regexp", "^a{1,2}$"), ("regexp", "^b{2,3}$")], str(types_of(rx)))

    # --- presets keep MATCH/FINAL, reject unknown tokens --------------------
    finals = docmod.new_document("rules", "list", "finals")
    finals.paste(0, "DOMAIN-SUFFIX,a.com\nFINAL,DIRECT", preset="surge:list")
    check("preset keeps FINAL", types_of(finals) == [("domain", "a.com"), ("rule", "FINAL,DIRECT")],
          str(types_of(finals)))

    unknown = docmod.new_document("rules", "list", "unknown")
    result = unknown.paste(0, "FOO,bar", preset="txt:rules")
    check("preset rejects unknown token", result["added"] == 0 and result["invalid"],
          str(result["invalid"])[:60])

    # --- forced type (指定类型) --------------------------------------------
    forced_rx = docmod.new_document("rules", "list", "forced-rx")
    forced_rx.paste(0, "^x{2,3}$", forced_type="regexp")
    check("forced regexp keeps commas", types_of(forced_rx) == [("regexp", "^x{2,3}$")],
          str(types_of(forced_rx)))

    forced_full = docmod.new_document("rules", "list", "forced-full")
    forced_full.paste(0, "DOMAIN,example.com", forced_type="full")
    check("forced type takes value column", types_of(forced_full) == [("full", "example.com")],
          str(types_of(forced_full)))

    # geosite prefixes keep their attributes even when a type is forced
    forced_attr = docmod.new_document("rules", "list", "forced-attr")
    forced_attr.paste(0, "domain:pref.com @ads", forced_type="domain")
    item = forced_attr.entries_page(0)["items"][0]
    check("prefix attrs survive forced type",
          (item["type"], item["value"], item.get("attrs")) == ("domain", "pref.com", ["ads"]),
          str(item))

    # --- a bad block does not swallow the good lines that follow -----------
    mixed_lines = [f"bad{i}:zz" for i in range(25)] + ["DOMAIN,good.com"]
    mixed = docmod.new_document("rules", "list", "mixed")
    result = mixed.paste(0, "\n".join(mixed_lines))
    check("bad lines do not stop parsing",
          result["added"] == 1 and ("full", "good.com") in types_of(mixed)
          and 0 < len(result["invalid"]) <= 20,
          f"added={result['added']} invalid={len(result['invalid'])}")

    # --- 20k lines paste fast enough ---------------------------------------
    big = "\n".join(f"DOMAIN-SUFFIX,d{i}.example.com" for i in range(20000))
    big_doc = docmod.new_document("rules", "list", "big")
    started = time.time()
    result = big_doc.paste(0, big)
    elapsed = time.time() - started
    check("20k lines paste quickly", result["added"] == 20000 and elapsed < 3,
          f"{elapsed:.2f}s")

    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    raise SystemExit(main())
