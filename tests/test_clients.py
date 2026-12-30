"""Client-oriented export tests (mihomo / v2rayN / QuantumultX / Surge / TXT)."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "src")
sys.path.insert(0, SRC)
sys.path.insert(0, os.path.join(ROOT, "vendor"))

from core import clients, detect, doc as docmod, mrs  # noqa: E402

PASSED, FAILED = [], []


def check(name, ok, detail=""):
    if ok:
        PASSED.append(name)
        print(f"PASS {name}  {detail}")
    else:
        FAILED.append(name)
        print(f"FAIL {name}  {detail}")


MIXED = {
    "name": "mixed.yaml", "kind": "rules", "format": "yaml",
    "categories": [{"name": "c", "entries": [
        {"type": "domain", "value": "google.com", "policy": "PROXY"},
        {"type": "full", "value": "mail.google.com"},
        {"type": "keyword", "value": "doubleclick"},
        {"type": "cidr", "value": "10.0.0.0/8"},
        {"type": "geoip", "value": "CN", "policy": "DIRECT"},
        {"type": "geosite", "value": "cn"},
        {"type": "process", "value": "Telegram.exe"},
        {"type": "rule", "value": "MATCH,DIRECT"},
    ]}],
}


def main():
    keys = [c["key"] for c in clients.CLIENTS]
    check("clients", keys == ["mihomo", "v2ray", "qx", "surge", "txt"], str(keys))
    mihomo = clients.get_client("mihomo")
    check("mihomo formats", [f["key"] for f in mihomo["formats"]] ==
          ["yaml-classical", "yaml-domain", "yaml-ipcidr", "mrs-domain", "mrs-ipcidr"],
          str(mihomo["formats"]))

    doc = docmod.from_loaded(MIXED)

    # mihomo: classical keeps every rule, domain/ipcidr drop the rest
    out = doc.export_for_client("mihomo", "yaml-classical")
    text = out["bytes"].decode()
    check("mihomo classical keeps all", "GEOSITE,cn" in text and "MATCH,DIRECT" in text and
          "PROCESS-NAME,Telegram.exe" in text, text.replace("\n", " | ")[:120])
    check("mihomo yaml drops policy", ",PROXY" not in text and ",DIRECT," not in text,
          text.replace("\n", " | ")[:120])
    check("mihomo yaml warns policy",
          any("策略" in w for w in out["warnings"]), str(out["warnings"]))
    mrs_domain = doc.export_for_client("mihomo", "mrs-domain")
    patterns = [e["value"] for e in mrs.read_mrs(mrs_domain["bytes"])["entries"]]
    check("mihomo mrs-domain", "+.google.com" in patterns, str(patterns))
    check("mihomo mrs-domain warns", any("跳过" in w for w in mrs_domain["warnings"]),
          str(mrs_domain["warnings"]))
    mrs_ip = doc.export_for_client("mihomo", "mrs-ipcidr")
    cidrs = [e["value"] for e in mrs.read_mrs(mrs_ip["bytes"])["entries"]]
    check("mihomo mrs-ipcidr", cidrs == ["10.0.0.0/8"], str(cidrs))

    # mihomo YAML rule-providers: behavior domain / ipcidr with format yaml
    yaml_domain = doc.export_for_client("mihomo", "yaml-domain")
    domain_text = yaml_domain["bytes"].decode()
    check("mihomo yaml-domain values",
          domain_text.startswith("payload:") and '"+.google.com"' in domain_text
          and '"mail.google.com"' in domain_text and "doubleclick" not in domain_text
          and "10.0.0.0/8" not in domain_text and ",PROXY" not in domain_text,
          domain_text.replace("\n", " | ")[:120])
    check("mihomo yaml-domain warns",
          any("YAML(domain)" in w and "跳过" in w for w in yaml_domain["warnings"]),
          str(yaml_domain["warnings"]))
    domain_back = detect.load_any(yaml_domain["bytes"], yaml_domain["filename"])
    domain_got = [(e["type"], e["value"]) for cat in domain_back["categories"]
                  for e in cat["entries"]]
    check("mihomo yaml-domain reimports",
          domain_back["kind"] == "domain-set"
          and domain_got == [("pattern", "+.google.com"), ("full", "mail.google.com")],
          f'{domain_back["kind"]} {domain_got}')

    yaml_ip = doc.export_for_client("mihomo", "yaml-ipcidr")
    ip_text = yaml_ip["bytes"].decode()
    check("mihomo yaml-ipcidr values",
          ip_text.startswith("payload:") and '"10.0.0.0/8"' in ip_text
          and "google.com" not in ip_text,
          ip_text.replace("\n", " | ")[:120])
    check("mihomo yaml-ipcidr warns",
          any("YAML(ipcidr)" in w and "跳过" in w for w in yaml_ip["warnings"]),
          str(yaml_ip["warnings"]))
    ip_back = detect.load_any(yaml_ip["bytes"], yaml_ip["filename"])
    ip_got = [(e["type"], e["value"]) for cat in ip_back["categories"]
              for e in cat["entries"]]
    check("mihomo yaml-ipcidr reimports",
          ip_back["kind"] == "ipcidr-set" and ip_got == [("cidr", "10.0.0.0/8")],
          f'{ip_back["kind"]} {ip_got}')

    # all domain-provider forms, including the mihomo-only `.x` / `*` forms
    forms = docmod.from_loaded({
        "name": "forms.yaml", "kind": "rules", "format": "yaml",
        "categories": [{"name": "c", "entries": [
            {"type": "domain", "value": "suffix.com"},
            {"type": "full", "value": "exact.com"},
            {"type": "pattern", "value": "*.wild.com"},
            {"type": "pattern", "value": "+.plus.com"},
            {"type": "pattern", "value": ".subonly.com"},
            {"type": "pattern", "value": "sub.*.middle.com"},
            {"type": "wildcard", "value": "*.glob.com"},
            {"type": "wildcard", "value": "api-?.glob.com"},
            {"type": "dotless", "value": "localhost"},
            {"type": "keyword", "value": "kw"},
        ]}],
    })
    forms_out = forms.export_for_client("mihomo", "yaml-domain")
    got_lines = forms_out["bytes"].decode().splitlines()[1:]
    check("yaml-domain keeps every provider form", got_lines == [
        '  - "+.suffix.com"',
        '  - "exact.com"',
        '  - "*.wild.com"',
        '  - "+.plus.com"',
        '  - ".subonly.com"',
        '  - "sub.*.middle.com"',
        '  - ".glob.com"',
        '  - "localhost"',
    ], str(got_lines))
    check("yaml-domain announce DOTLESS and skips",
          any("DOTLESS" in w for w in forms_out["warnings"])
          and any("DOMAIN-KEYWORD" in w for w in forms_out["warnings"])
          and any("DOMAIN-WILDCARD" in w for w in forms_out["warnings"]),
          str(forms_out["warnings"]))
    forms_back = detect.load_any(forms_out["bytes"], forms_out["filename"])
    forms_got = [(e["type"], e["value"]) for cat in forms_back["categories"]
                 for e in cat["entries"]]
    check("yaml-domain forms reimport",
          forms_back["kind"] == "domain-set" and forms_got == [
              ("pattern", "+.suffix.com"),
              ("full", "exact.com"),
              ("pattern", "*.wild.com"),
              ("pattern", "+.plus.com"),
              ("pattern", ".subonly.com"),
              ("pattern", "sub.*.middle.com"),
              ("pattern", ".glob.com"),
              ("full", "localhost"),
          ], str(forms_got))
    forms_mrs = forms.export_for_client("mihomo", "mrs-domain")
    mrs_values = [e["value"] for e in mrs.read_mrs(forms_mrs["bytes"])["entries"]]
    check("mrs-domain converts safe glob and skips the rest",
          ".glob.com" in mrs_values and "*.wild.com" in mrs_values
          and "+.suffix.com" in mrs_values and "localhost" in mrs_values
          and any("DOMAIN-WILDCARD" in w for w in forms_mrs["warnings"]),
          str(mrs_values))

    # v2rayN: geosite / geoip round-trip through our own reader
    geo = doc.export_for_client("v2ray", "geosite")
    reloaded = detect.load_any(geo["bytes"], geo["filename"])
    check("v2ray geosite usable", reloaded["kind"] == "geosite" and
          reloaded["categories"][0]["entries"], f'{len(reloaded["categories"][0]["entries"])} entries')
    ip = doc.export_for_client("v2ray", "geoip")
    ip_reload = detect.load_any(ip["bytes"], ip["filename"])
    check("v2ray geoip usable", ip_reload["kind"] == "geoip", ip_reload["kind"])

    # QuantumultX: lowercase tokens, unsupported lines skipped
    qx = doc.export_for_client("qx", "list")["bytes"].decode()
    check("qx lowercase", "host-suffix,google.com,PROXY" in qx and "host-keyword,doubleclick" in qx,
          qx.replace("\n", " | "))
    check("qx skips geosite", "GEOSITE" not in qx, qx.replace("\n", " | "))

    # Surge / Shadowrocket: uppercase tokens, MATCH becomes FINAL
    surge = doc.export_for_client("surge", "list")["bytes"].decode()
    check("surge uppercase", "DOMAIN-SUFFIX,google.com" in surge and "GEOIP,CN" in surge,
          surge.replace("\n", " | "))
    # a rule-provider must not carry the policy column
    check("surge list drops policy", ",PROXY" not in surge and ",DIRECT," not in surge,
          surge.replace("\n", " | "))
    surge_warn = doc.export_for_client("surge", "list")["warnings"]
    check("surge list warns policy", any("策略" in w for w in surge_warn), str(surge_warn))

    # the config fragment keeps it: there the policy is required
    conf_text = doc.export_for_client("surge", "conf")["bytes"].decode()
    check("surge conf keeps policy", "DOMAIN-SUFFIX,google.com,PROXY" in conf_text,
          conf_text.replace("\n", " | "))
    check("surge FINAL", "FINAL,DIRECT" in surge, surge.replace("\n", " | "))
    conf = doc.export_for_client("surge", "conf")
    check("surge conf", conf["filename"].endswith(".conf"), conf["filename"])

    # TXT
    rules = doc.export_for_client("txt", "rules")["bytes"].decode()
    check("txt rules", rules.splitlines()[0] == "DOMAIN-SUFFIX,google.com,PROXY", rules.splitlines()[0])
    domains = doc.export_for_client("txt", "domains")["bytes"].decode()
    check("txt domains", "google.com" in domains and "GEOSITE" not in domains,
          domains.replace("\n", " | "))

    # category scope on the client path
    scoped = doc.export_for_client("mihomo", "yaml-classical", 0)
    check("client cat scope", scoped["filename"].endswith("_c.yaml"), scoped["filename"])

    # bundle several categories into one file
    bundle = docmod.new_document("geosite", "dat", "bundle")
    bundle.add_category("APPLE")
    bundle.add_category("BANK")
    bundle.paste(0, "domain:base.com")
    bundle.paste(1, "domain:apple.com\nfull:www.apple.com")
    bundle.paste(2, "domain:bank.com")

    dat = bundle.export_for_client("v2ray", "geosite", cats=[1, 2])
    check("bundle dat filename", dat["filename"] == "bundle_merged.dat", dat["filename"])
    back = detect.load_any(dat["bytes"], dat["filename"])
    names = [c["name"] for c in back["categories"]]
    check("bundle dat keeps categories", names == ["APPLE", "BANK"], str(names))
    total = sum(len(c["entries"]) for c in back["categories"])
    check("bundle dat keeps rules", total == 3, str(total))

    single = bundle.export_for_client("v2ray", "geosite", cats=[2])
    back1 = detect.load_any(single["bytes"], single["filename"])
    check("single category bundle", [c["name"] for c in back1["categories"]] == ["BANK"],
          single["filename"])

    text_bundle = bundle.export_for_client("txt", "rules", cats=[1, 2])
    lines = text_bundle["bytes"].decode("utf-8").split()
    check("text bundle merges", len(lines) == 3 and any("apple.com" in line for line in lines),
          str(lines))


    # --- every exporter either carries a rule faithfully or skips it ---------
    mixed_entries = [
        {"type": "domain", "value": "a.com"},
        {"type": "domain2", "value": "d2.com"},
        {"type": "full", "value": "b.com"},
        {"type": "keyword", "value": "kw"},
        {"type": "regexp", "value": "^r$"},
        {"type": "wildcard", "value": "*.w.com"},
        {"type": "pattern", "value": "+.p.com"},
        {"type": "cidr", "value": "10.0.0.0/8"},
        {"type": "geoip", "value": "CN"},
        {"type": "port", "value": "443"},
    ]
    mixed = docmod.from_loaded({"name": "t.txt", "kind": "geosite", "format": "txt",
                                "categories": [{"name": "c", "entries": mixed_entries}]})

    geosite_txt = mixed.export("txt")
    body = geosite_txt["bytes"].decode()
    check("geosite text keeps L1 only",
          "domain:a.com" in body and "cidr:10.0.0.0/8" in body and "GEOIP" not in body
          and "domain:CN" not in body and "regexp:" not in body
          and "*.w.com" not in body and "domain:*" not in body,
          body.replace("\n", " | ")[:80])
    check("geosite text warns about skips", any("4 条规则" in w for w in geosite_txt["warnings"]),
          str(geosite_txt["warnings"]))

    clash_list = mixed.export("list")
    body = clash_list["bytes"].decode()
    check("clash list renders domain2 as suffix",
          "DOMAIN-SUFFIX,d2.com" in body and "GEOIP,CN" in body, body.replace("\n", " | ")[:80])
    check("clash list skips regex",
          "DOMAIN-REGEX" not in body and any("DOMAIN-REGEX" in w for w in clash_list["warnings"]),
          str(clash_list["warnings"]))

    values = mixed.export_for_client("txt", "domains")
    body = values["bytes"].decode().strip()
    check("value list keeps suffix + cidr only",
          body.splitlines() == ["a.com", "d2.com", "10.0.0.0/8"], repr(body))
    check("value list warns about the rest",
          any("7 条规则" in w for w in values["warnings"]), str(values["warnings"]))

    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    raise SystemExit(main())
