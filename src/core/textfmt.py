"""Plain-text rule files and Clash/Mihomo YAML rule files."""
from __future__ import annotations

import io
import re

from . import model

GEOSITE_PREFIXES = ("domain:", "full:", "regexp:", "keyword:", "dotless:", "root_domain:", "domain2:")

CLASH_TYPES = frozenset({
    "DOMAIN", "DOMAIN-SUFFIX", "DOMAIN-KEYWORD", "DOMAIN-REGEX", "DOMAIN-WILDCARD",
    "GEOSITE", "GEOIP", "IP-CIDR", "IP-CIDR6", "IP-SUFFIX", "IP-ASN", "SRC-IP-CIDR",
    "SRC-PORT", "DST-PORT", "PROCESS-NAME", "PROCESS-PATH", "RULE-SET", "MATCH",
    "FINAL", "AND", "OR", "NOT", "SUB-RULE", "NETWORK", "DSCP", "IN-NAME", "IN-TYPE",
})

# tokens that mean "this line is a rule", not a bare domain
DIALECT_TOKENS = set(CLASH_TYPES) | {token.upper() for token in model.QX_TOKEN_TYPES} | {
    "HOST", "HOST-SUFFIX", "HOST-KEYWORD", "HOST-REGEX",
    "IP-CIDR", "IP6-CIDR", "IP-CIDR6", "GEOIP", "USER-AGENT", "URL-REGEX",
    "DEST-PORT", "SRC-IP", "PROTOCOL", "FINAL", "MATCH",
}

_ATTR_RE = re.compile(r"(?:^|\s)@([A-Za-z0-9_.\-]+)")
_LIST_SEP_RE = re.compile(r"[\s,]+")


class TextError(ValueError):
    pass


def _strip_comment(line: str) -> str:
    for marker in ("#", "//"):
        idx = line.find(marker)
        if idx == 0:
            return ""
        if idx > 0 and marker == "#" and line[idx - 1] in " \t":
            return line[:idx]
    return line


_QUOTE_PAIRS = {'"': '"', "'": "'", "“": "”", "‘": "’"}
_YAML_HEADER_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_-]*\s*:$")
_SECTION_RE = re.compile(r"^\[.*\]$")


def strip_inline_comment(line: str) -> str:
    """Drop `# ...` / ` // ...` tails, but keep URLs (`https://...`) intact."""
    line = line.strip().lstrip("\ufeff").strip()
    for marker in (" #", "\t#", " //", "\t//"):
        index = line.find(marker)
        if index > 0:
            line = line[:index].rstrip()
    return line


def strip_yaml_wrappers(line: str) -> str:
    """Remove YAML list bullets and quotes: `- "DOMAIN,x"` -> `DOMAIN,x`."""
    line = line.strip()
    while line.startswith("- "):
        line = line[2:].strip()
    while len(line) >= 2 and line[-1] == _QUOTE_PAIRS.get(line[0]):
        line = line[1:-1].strip()
    return line


def split_lines(text: str) -> list[str]:
    text = text.lstrip("\ufeff")
    out = []
    for raw in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        line = strip_inline_comment(raw)
        if not line or line.startswith(("#", "//")):
            continue
        line = strip_yaml_wrappers(line)
        if not line or _YAML_HEADER_RE.match(line) or _SECTION_RE.match(line):
            continue
        out.append(line)
    return out


def _geosite_entry(line: str) -> dict:
    """Parse one line of geosite-style text (domain: / full: / regexp: / keyword: / dotless:)."""
    attrs = [match.group(1) for match in _ATTR_RE.finditer(line)]
    body = _ATTR_RE.sub(" ", line).strip()
    if not body:
        raise ValueError("空行")
    prefix, sep, rest = body.partition(":")
    etype = None
    if sep and rest:
        etype = {
            "domain": "domain",
            "domain2": "domain",
            "root_domain": "domain",
            "full": "full",
            "regexp": "regexp",
            "keyword": "keyword",
            "dotless": "dotless",
            "cidr": "cidr",
            "ip-cidr": "cidr",
            "ip6-cidr": "cidr",
        }.get(prefix.strip().lower())
    if etype:
        entry = {"type": etype, "value": rest.strip()}
    elif model.is_ipish(body.split()[0]):
        entry = {"type": "cidr", "value": body.split()[0]}
    elif body.startswith(("+.", "*.")) or (body.startswith(".") and len(body) > 1):
        entry = {"type": "pattern", "value": body}
    elif looks_like_regex(body):
        entry = {"type": "regexp", "value": body}
    else:
        entry = {"type": "domain", "value": body}
    if attrs:
        entry["attrs"] = attrs
    return entry


def _clash_entry(line: str) -> dict:
    return model.parse_clash_rule(line)


# ------------------------------------------------- mihomo rule-provider values

_DOMAIN_LABEL_RE = re.compile(r"^[a-z0-9_\-]+$")


def mihomo_domain_value(value: str) -> str | None:
    """Normalise one item of a mihomo `behavior: domain` provider.

    The syntax follows mihomo's DomainSetBuilder:

      example.com        exact match
      +.example.com      the domain itself and all subdomains
      .example.com       subdomains only (the apex is not matched)
      *.example.com      `*` matches exactly one label, at any position

    Returns None for values that are not valid domain patterns (or for
    combinations RuleForge cannot represent faithfully).
    """
    text = (value or "").strip().lower()
    if not text or text.endswith(".") or any(ch in text for ch in " \t\r\n,"):
        return None
    prefix, body = "", text
    if text.startswith("+."):
        prefix, body = "+.", text[2:]
    elif text.startswith("."):
        prefix, body = ".", text[1:]
    if not body:
        return None
    labels = body.split(".")
    has_wildcard = False
    for label in labels:
        if not label:
            return None
        if label == "*":
            has_wildcard = True
            continue
        if "*" in label or "+" in label:
            return None
        if not _DOMAIN_LABEL_RE.match(label):
            return None
    if prefix and has_wildcard:
        # `+.*.example.com` and `.*.example.com` have depth-dependent
        # semantics that our simple pattern type cannot express.
        return None
    return prefix + ".".join(labels)


def mihomo_domain_entry(entry: dict) -> str | None:
    """Render an entry as a mihomo domain-provider payload item, or None."""
    etype = entry.get("type")
    value = entry.get("value", "")
    if etype in ("domain", "domain2"):
        if "*" in value or "+" in value:
            return None
        value = "+." + value
    elif etype in ("full", "dotless"):
        if "*" in value or "+" in value:
            return None
    elif etype not in ("pattern", "wildcard"):
        return None
    return mihomo_domain_value(value)


def parse_mihomo_domain_line(line: str) -> dict:
    """Turn one mihomo `behavior: domain` payload item into an entry."""
    value = mihomo_domain_value(line)
    if value is None:
        raise ValueError(f"不是有效的 Mihomo 域名集规则: {line[:60]}")
    if value.startswith(("+.", ".")):
        return model.normalize_entry({"type": "pattern", "value": value})
    if any(label == "*" for label in value.split(".")):
        return model.normalize_entry({"type": "wildcard", "value": value})
    return model.normalize_entry({"type": "full", "value": value})


def looks_like_regex(text: str) -> bool:
    if "," in text:
        return False
    return any(ch in text for ch in "^$\\[]()|?+")


def detect_text_style(lines: list[str]) -> str:
    if not lines:
        return "empty"
    window = lines[:300]
    geosite_hits = sum(1 for line in window if line.lower().startswith(GEOSITE_PREFIXES))
    clash_hits = sum(1 for line in window
                     if "," in line and line.split(",", 1)[0].strip().upper() in DIALECT_TOKENS)
    ip_hits = 0
    for line in window:
        token = line.split()[0] if line.split() else line
        if model.is_ipish(token.split(",")[0]):
            ip_hits += 1
    if geosite_hits:
        return "geosite"
    if clash_hits >= max(1, len(window) // 50):
        return "clash"
    if ip_hits == len(window):
        return "cidr"
    return "domain"


def parse_text(data: bytes, name: str = "") -> dict:
    text = data.decode("utf-8", "replace")
    lines = split_lines(text)
    style = detect_text_style(lines)
    # a file that contains "+." / "*." entries is a mihomo-style pattern list:
    # its bare lines are exact matches, not suffixes
    pattern_style = style == "domain" and any(
        line.lower().startswith(("+.", "*.")) or (line.startswith(".") and len(line) > 1)
        or model.pattern_has_wildcard(line)
        for line in lines[:500])
    entries = []
    invalid = 0
    for line in lines:
        try:
            if style == "geosite":
                entry = model.normalize_entry(_geosite_entry(line))
            elif style == "clash":
                entry = model.parse_clash_rule(line)
                if not entry["value"]:
                    continue
            elif style == "cidr":
                entry = model.normalize_entry({"type": "cidr", "value": line.split(",")[0].split()[0]})
            else:
                first = _LIST_SEP_RE.split(line)[0]
                if not first:
                    continue
                low = first.lower()
                if model.is_ipish(first):
                    entry = model.normalize_entry({"type": "cidr", "value": first})
                    entries.append(entry)
                    continue
                if low.startswith(("+.", "*.")) or (low.startswith(".") and len(low) > 1):
                    entry = model.normalize_entry({"type": "pattern", "value": first})
                elif looks_like_regex(first):
                    entry = model.normalize_entry({"type": "regexp", "value": first})
                elif pattern_style:
                    entry = model.normalize_entry({"type": "pattern", "value": first})
                else:
                    entry = model.normalize_entry({"type": "domain", "value": first})
            entries.append(entry)
        except (ValueError, IndexError):
            invalid += 1
    if not entries:
        raise TextError("文件中没有可识别的规则")
    warnings = []
    if invalid:
        warnings.append(f"{invalid} 行无法解析，已跳过")
    kind = "geosite" if style == "geosite" else ("rules" if style == "clash"
                                                 else ("ipcidr-set" if style == "cidr" else "domain-set"))
    if style == "clash":
        # a Clash list whose lines are all DOMAIN-/IP-CIDR tokens is a geo rule set,
        # not an opaque rule list: it can be exported to DAT / MRS again
        types = {e.get("type") for e in entries}
        if "rule" not in types:
            if types and types <= {"cidr"}:
                kind = "ipcidr-set"
            else:
                kind = "geosite"
    return {
        "kind": kind,
        "categories": [{"name": _stem(name) or "rules", "entries": entries}],
        "warnings": warnings,
    }


_EXTENSIONS = (".dat", ".mrs", ".txt", ".list", ".yaml", ".yml", ".conf")


def _stem(name: str) -> str:
    base = (name or "").replace("\\", "/").split("/")[-1]
    low = base.lower()
    for ext in _EXTENSIONS:
        if low.endswith(ext):
            return base[: -len(ext)]
    return base


def _geosite_line(entry: dict) -> str:
    etype = entry.get("type")
    value = entry.get("value", "")
    attrs = " ".join("@" + attr for attr in entry.get("attrs") or [])
    if etype in ("rule", "logic"):
        line = value
    elif etype == "pattern":
        if model.pattern_has_wildcard(value):
            line = ""
        elif value.startswith("+."):
            line = "domain:" + value[2:]
        elif value.startswith("."):
            line = ""
        else:
            line = "full:" + value
    elif etype == "wildcard":
        line = ""
    elif etype == "full":
        line = "full:" + value
    elif etype == "keyword":
        line = "keyword:" + value
    elif etype == "regexp":
        line = "regexp:" + value
    elif etype == "dotless":
        line = "dotless:" + value
    elif etype == "cidr":
        line = "cidr:" + value
    else:
        line = "domain:" + value
    if line and attrs:
        line = f"{line} {attrs}"
    return line


def _pattern_line(entry: dict) -> str:
    etype = entry.get("type")
    value = entry.get("value", "")
    if etype in ("domain", "domain2"):
        return value if value.startswith("+.") else "+." + value
    if etype in ("keyword", "regexp", "dotless"):
        return f"{etype}:{value}"
    return value


def _typed_line(entry: dict) -> str:
    """Plain text that keeps the match semantics of a mihomo rule."""
    return entry.get("value", "")


# what each plain-text dialect can express without losing meaning
GEOSITE_TEXT_TYPES = {"domain", "domain2", "full", "keyword", "dotless",
                      "pattern", "cidr"}
CLASH_TEXT_TYPES = {"domain", "domain2", "full", "keyword", "dotless", "wildcard",
                    "pattern", "cidr", "geosite", "geoip", "rule-set", "process",
                    "port", "network", "logic", "rule"}


def export_text(doc: dict, style: str | None = None,
                warnings: list[str] | None = None) -> str:
    categories = doc["categories"]
    kind = doc.get("kind")
    if style is None:
        if kind in ("domain-set", "geoip"):
            style = "pattern"
        elif kind == "geosite":
            style = "geosite"
        elif kind == "rules":
            style = "clash"
        elif kind == "ipcidr-set":
            style = "cidr"
        else:
            style = "geosite"
    if style == "geosite":
        allowed, target = GEOSITE_TEXT_TYPES, "geosite 文本"
    elif style == "cidr":
        allowed, target = {"cidr"}, "TXT"
    else:
        allowed, target = CLASH_TEXT_TYPES, "TXT"

    lines, skipped = [], {}
    for cat in categories:
        for entry in cat["entries"]:
            etype = entry.get("type")
            if etype not in allowed:
                skipped[label_of(etype)] = skipped.get(label_of(etype), 0) + 1
                continue
            if style == "geosite":
                line = _geosite_line(entry)
            elif style == "cidr":
                line = entry.get("value", "") if entry.get("type") == "cidr" else ""
            elif style == "pattern":
                line = _pattern_line(entry)
            elif style == "clash":
                line = model.clash_rule_for(entry)
            else:
                line = _typed_line(entry)
            if line:
                lines.append(line)
            else:
                skipped[label_of(etype)] = skipped.get(label_of(etype), 0) + 1
    if warnings is not None and skipped:
        warnings.extend(_skip_warnings(target, skipped))
    return "\n".join(lines) + ("\n" if lines else "")


def parse_yaml(data: bytes, name: str = "") -> dict:
    try:
        import yaml
    except ImportError as exc:  # pragma: no cover
        raise TextError("缺少 PyYAML 依赖") from exc
    text = data.decode("utf-8", "replace")
    try:
        loaded = yaml.safe_load(text)
    except Exception as exc:  # noqa: BLE001
        raise TextError(f"YAML 解析失败: {exc}") from exc
    if isinstance(loaded, dict):
        rules = loaded.get("payload") or loaded.get("rules")
    elif isinstance(loaded, list):
        rules = loaded
    else:
        raise TextError("YAML 结构不受支持")
    if not isinstance(rules, list):
        raise TextError("YAML 中缺少 payload / rules 列表")

    lines: list[str] = []
    invalid = 0
    for item in rules:
        if not isinstance(item, str):
            invalid += 1
            continue
        line = item.strip()
        if line:
            lines.append(line)

    # A payload without commas is either a mihomo domain/ipcidr provider or a
    # legacy geosite-style list.  Decide once for the whole list so bare values
    # keep one meaning.
    clash_style = any("," in line for line in lines)
    geosite_style = any(line.lower().startswith(GEOSITE_PREFIXES)
                        or model.ATTR_TOKEN_RE.search(line) for line in lines)
    ip_lines = [line for line in lines if model.is_ipish(line)]
    domain_lines = [line for line in lines if mihomo_domain_value(line) is not None]
    if clash_style:
        style = "clash"
    elif geosite_style:
        style = "geosite"
    elif lines and len(ip_lines) == len(lines):
        style = "cidr"
    elif not ip_lines and domain_lines:
        style = "domain-set"
    else:
        style = "geosite"

    entries = []
    for line in lines:
        try:
            if style == "domain-set":
                entry = parse_mihomo_domain_line(line)
            elif style == "cidr":
                entry = model.normalize_entry({"type": "cidr", "value": line})
            elif style == "clash":
                if "," in line:
                    entry = model.parse_clash_rule(line)
                    if entry.get("type") == "rule" and not entry.get("value"):
                        raise ValueError("empty")
                else:
                    entry = model.normalize_entry(_geosite_entry(line))
            else:
                entry = model.normalize_entry(_geosite_entry(line))
            entries.append(entry)
        except ValueError:
            invalid += 1
    if not entries:
        raise TextError("文件中没有可识别的规则")
    warnings = []
    if invalid:
        warnings.append(f"{invalid} 行无法解析，已跳过")
    types = {e.get("type") for e in entries}
    kind = "rules"
    if "rule" not in types:
        if types <= {"cidr"}:
            kind = "ipcidr-set"
        elif style == "domain-set":
            kind = "domain-set"
        else:
            kind = "geosite"
    return {
        "kind": kind,
        "categories": [{"name": _stem(name) or "rules", "entries": entries}],
        "warnings": warnings,
    }


def export_yaml(doc: dict) -> tuple[str, list[str]]:
    kind = doc.get("kind")
    warnings: list[str] = []
    lines = []
    skipped: dict[str, int] = {}
    for cat in doc["categories"]:
        for entry in cat["entries"]:
            if entry.get("type") not in CLASH_TEXT_TYPES:
                skipped[label_of(entry.get("type"))] = skipped.get(label_of(entry.get("type")), 0) + 1
                continue
            rule = model.clash_rule_for(entry)
            if not rule:
                label = label_of(entry.get("type"))
                skipped[label] = skipped.get(label, 0) + 1
                continue
            lines.append("  - " + _yaml_scalar(rule))
    text = "payload:\n" + "\n".join(lines) + ("\n" if lines else "")
    if not lines:
        raise TextError("没有可导出的内容")
    warnings.extend(_skip_warnings("YAML", skipped))
    return text, warnings


def export_yaml_provider(doc: dict, behavior: str) -> tuple[str, list[str]]:
    """YAML rule-provider for mihomo `behavior: domain` / `ipcidr`.

    Unlike `export_yaml` (classical rules), the payload items here are plain
    values: `+.example.com`, `example.com`, `*.example.com` or a CIDR.
    """
    warnings: list[str] = []
    lines: list[str] = []
    skipped: dict[str, int] = {}
    dotless = 0
    for cat in doc["categories"]:
        for entry in cat["entries"]:
            etype = entry.get("type")
            if behavior == "domain":
                value = mihomo_domain_entry(entry)
                if value is None:
                    label = label_of(etype)
                    skipped[label] = skipped.get(label, 0) + 1
                    continue
                if etype == "dotless":
                    dotless += 1
            elif behavior == "ipcidr":
                if etype != "cidr":
                    label = label_of(etype)
                    skipped[label] = skipped.get(label, 0) + 1
                    continue
                try:
                    value = model.normalize_cidr(entry.get("value", ""))
                except ValueError:
                    label = label_of(etype)
                    skipped[label] = skipped.get(label, 0) + 1
                    continue
            else:
                raise TextError(f"不支持的 Mihomo 规则集类型: {behavior}")
            lines.append("  - " + _yaml_scalar(value))
    if not lines:
        raise TextError("没有可导出的内容")
    target = {"domain": "YAML(domain)", "ipcidr": "YAML(ipcidr)"}[behavior]
    warnings.extend(_skip_warnings(target, skipped))
    if dotless:
        warnings.append(f"DOTLESS 在 Mihomo 域名集中按精确域名写出（{dotless} 条）")
    return "payload:\n" + "\n".join(lines) + "\n", warnings


def _strip_bullet(value: str) -> str:
    value = (value or "").strip()
    if value.startswith("- "):
        value = value[2:].strip()
    elif value == "-":
        value = ""
    return value


def _yaml_scalar(value: str) -> str:
    """Always double-quote: rule values contain commas, colons and #."""
    text = value.replace("\\", "\\\\").replace('"', '\\"')
    text = text.replace("\r", "\\r").replace("\n", "\\n")
    return f'"{text}"'


def export_list(doc: dict, warnings: list[str] | None = None) -> str:
    """Clash-style rule lines (.list): DOMAIN-SUFFIX,x / DOMAIN,x / IP-CIDR,x."""
    lines, skipped = [], {}
    for cat in doc["categories"]:
        for entry in cat["entries"]:
            etype = entry.get("type")
            line = _strip_bullet(model.clash_rule_for(entry))
            if etype in CLASH_TEXT_TYPES and line:
                lines.append(line)
            else:
                skipped[label_of(etype)] = skipped.get(label_of(etype), 0) + 1
    if warnings is not None and skipped:
        warnings.extend(_skip_warnings("TXT / .list", skipped))
    return "\n".join(lines) + ("\n" if lines else "")


QX_TOKENS = {
    "domain": "host-suffix",
    "domain2": "host-suffix",
    "full": "host",
    "keyword": "host-keyword",
    "geoip": "geoip",
}

SURGE_TOKENS = {
    "domain": "DOMAIN-SUFFIX",
    "domain2": "DOMAIN-SUFFIX",
    "full": "DOMAIN",
    "keyword": "DOMAIN-KEYWORD",
    "wildcard": "DOMAIN-WILDCARD",
    "geoip": "GEOIP",
    "rule-set": "RULE-SET",
    "process": "PROCESS-NAME",
}


def _line_with_policy(token: str, value: str, entry: dict) -> str:
    line = f"{token}, {value}" if token.endswith(",") else f"{token},{value}"
    if entry.get("policy"):
        line += "," + entry["policy"]
    for option in entry.get("options") or []:
        line += "," + option
    return line


def export_qx(doc: dict) -> tuple[str, list[str]]:
    """QuantumultX filter list: lowercase tokens, no GEOSITE / RULE-SET."""
    lines, skipped = [], {}
    for cat in doc["categories"]:
        for entry in cat["entries"]:
            etype = entry.get("type")
            value = _strip_bullet(entry.get("value", ""))
            token = QX_TOKENS.get(etype)
            if etype == "cidr":
                token = "ip6-cidr" if ":" in value else "ip-cidr"
            elif etype == "pattern":
                if model.pattern_has_wildcard(value):
                    token = None
                elif value.startswith("."):
                    token = None
                elif value.startswith("+."):
                    token, value = "host-suffix", value[2:]
                else:
                    token = "host"
            if not token:
                skipped[label_of(etype)] = skipped.get(label_of(etype), 0) + 1
                continue
            lines.append(_line_with_policy(token, value, entry))
    return "\n".join(lines) + ("\n" if lines else ""), _skip_warnings("QuantumultX", skipped)


def export_surge(doc: dict) -> tuple[str, list[str]]:
    """Surge / Shadowrocket rule list: uppercase Clash-like tokens."""
    lines, skipped = [], {}
    for cat in doc["categories"]:
        for entry in cat["entries"]:
            etype = entry.get("type")
            value = _strip_bullet(entry.get("value", ""))
            token = SURGE_TOKENS.get(etype)
            if etype == "cidr":
                token = "IP-CIDR6" if ":" in value else "IP-CIDR"
            elif etype == "pattern":
                if model.pattern_has_wildcard(value) and not value.startswith("+."):
                    token = "DOMAIN-WILDCARD"
                elif value.startswith("+.") and not model.pattern_has_wildcard(value):
                    token, value = "DOMAIN-SUFFIX", value[2:]
                elif value.startswith(".") or model.pattern_has_wildcard(value):
                    token = None
                else:
                    token = "DOMAIN"
            elif etype in ("rule", "logic"):
                token = None
                line = _strip_bullet(value)
                if line.upper().startswith("MATCH"):
                    lines.append("FINAL" + line[len("MATCH"):])
                else:
                    skipped[label_of(etype)] = skipped.get(label_of(etype), 0) + 1
                continue
            if not token:
                skipped[label_of(etype)] = skipped.get(label_of(etype), 0) + 1
                continue
            lines.append(_line_with_policy(token, value, entry))
    return "\n".join(lines) + ("\n" if lines else ""), _skip_warnings("Surge", skipped)


def export_domains(doc: dict) -> tuple[str, list[str]]:
    """Plain values only (domain / cidr), for manual processing."""
    lines, skipped = [], {}
    for cat in doc["categories"]:
        for entry in cat["entries"]:
            etype = entry.get("type")
            value = _strip_bullet(entry.get("value", ""))
            # a bare value list only carries suffix domains and CIDRs; anything
            # else (exact, wildcard, keyword, regex, references) would be read
            # back as a different rule, so it is skipped instead
            expressible = etype in ("domain", "domain2", "cidr")
            if not expressible or not value:
                skipped[label_of(etype)] = skipped.get(label_of(etype), 0) + 1
                continue
            lines.append(value)
    return "\n".join(lines) + ("\n" if lines else ""), _skip_warnings("TXT", skipped)


def _skip_warnings(target: str, skipped: dict) -> list[str]:
    if not skipped:
        return []
    names = ", ".join(f"{k}×{v}" for k, v in sorted(skipped.items(), key=lambda kv: (-kv[1], kv[0])))
    total = sum(skipped.values())
    return [f"{target} 无法表示 {total} 条规则，已跳过：{names}"]


def label_of(etype: str) -> str:
    return model.TYPE_META.get(etype, {}).get("label", etype.upper())
