"""Shared document model: entries, categories, normalisation and de-duplication.

Entry shapes (all JSON-friendly dicts):

  {"type": "domain",   "value": "google.com", "attrs": []}   suffix match
  {"type": "full",     "value": "www.google.com"}            exact match
  {"type": "regexp",   "value": "^ads?\\\\."}                 regular expression
  {"type": "keyword",  "value": "doubleclick"}               substring match
  {"type": "dotless",  "value": "google"}                    single-label match
  {"type": "wildcard", "value": "*.example.com"}             mihomo wildcard pattern
  {"type": "cidr",     "value": "10.0.0.0/8"}                network
  {"type": "rule",     "value": "DOMAIN-SUFFIX,x.com,PROXY"} classical multi-part rule

`attrs` holds geosite attribute keys (rendered as "@ads" in plain-text files).
"""
from __future__ import annotations

import ipaddress
import re
from functools import lru_cache
from typing import Iterable

# ---------------------------------------------------------------------------
# Rule types.  L1 are match atoms (dat/mrs representable), L2 reference other
# resources, L3 are environment/logic rules and L4 keeps unknown lines verbatim.
# ---------------------------------------------------------------------------

TYPE_META = {
    # ---- L1: match atoms, lossless in DAT / MRS ---------------------------
    "domain": {
        "group": "L1", "label": "DOMAIN-SUFFIX", "token": "DOMAIN-SUFFIX",
        "param": "域名后缀，匹配自身及所有子域", "dat": True, "mrs": True,
    },
    "full": {
        "group": "L1", "label": "DOMAIN", "token": "DOMAIN",
        "param": "精确域名，只匹配它本身", "dat": True, "mrs": True,
    },
    "keyword": {
        "group": "L1", "label": "DOMAIN-KEYWORD", "token": "DOMAIN-KEYWORD",
        "param": "域名包含的子串", "dat": True, "mrs": False,
    },
    "regexp": {
        "group": "L1", "label": "DOMAIN-REGEX", "token": "DOMAIN-REGEX",
        "param": "匹配域名的正则表达式", "dat": True, "mrs": False,
    },
    "dotless": {
        "group": "L1", "label": "DOTLESS", "token": "DOMAIN-REGEX",
        "param": "无点主机名，如 localhost", "dat": True, "mrs": False,
    },
    "wildcard": {
        "group": "L1", "label": "DOMAIN-WILDCARD", "token": "DOMAIN-WILDCARD",
        "param": "路由规则通配：* 任意字符（含点），? 单字符", "dat": True, "mrs": False,
    },
    "pattern": {
        "group": "L1", "label": "PATTERN", "token": None,
        "param": "mihomo 域名集写法：+.example.com（含子域）/ .example.com（仅子域）/ *.example.com（单层）/ example.com（精确）",
        "dat": True, "mrs": True,
    },
    "cidr": {
        "group": "L1", "label": "IP-CIDR", "token": "IP-CIDR",
        "param": "IP 段，如 10.0.0.0/8 或 2001:db8::/32", "dat": True, "mrs": True,
    },
    # ---- L2: references to other rule sets -------------------------------
    "geosite": {
        "group": "L2", "label": "GEOSITE", "token": "GEOSITE",
        "param": "geosite 代码，如 cn / category-ads", "dat": False, "mrs": False,
    },
    "geoip": {
        "group": "L2", "label": "GEOIP", "token": "GEOIP",
        "param": "国家/地区代码，如 CN", "dat": False, "mrs": False,
    },
    "rule-set": {
        "group": "L2", "label": "RULE-SET", "token": "RULE-SET",
        "param": "规则集名称（rule-provider 的 name）", "dat": False, "mrs": False,
    },
    # ---- L3: environment / logic ----------------------------------------
    "process": {
        "group": "L3", "label": "PROCESS", "token": "PROCESS-NAME",
        "param": "进程名或进程路径", "dat": False, "mrs": False,
    },
    "port": {
        "group": "L3", "label": "PORT", "token": "DST-PORT",
        "param": "端口或端口范围，如 443 / 8000-9000", "dat": False, "mrs": False,
    },
    "network": {
        "group": "L3", "label": "NETWORK", "token": "NETWORK",
        "param": "tcp 或 udp", "dat": False, "mrs": False,
    },
    "logic": {
        "group": "L3", "label": "LOGIC", "token": None, "readonly": True,
        "param": "AND / OR / NOT 逻辑规则（整行编辑）", "dat": False, "mrs": False,
    },
    # ---- L4: anything else, verbatim ------------------------------------
    "rule": {
        "group": "L4", "label": "RULE", "token": None, "readonly": True,
        "param": "无法识别的规则行（原样保留）", "dat": False, "mrs": False,
    },
}

TYPE_LABELS = {key: meta["label"] for key, meta in TYPE_META.items()}
TYPE_LABELS["domain2"] = "DOMAIN-SUFFIX"

L1_TYPES = tuple(k for k, m in TYPE_META.items() if m["group"] == "L1")
L2_TYPES = tuple(k for k, m in TYPE_META.items() if m["group"] == "L2")
L3_TYPES = tuple(k for k, m in TYPE_META.items() if m["group"] == "L3")
L4_TYPES = tuple(k for k, m in TYPE_META.items() if m["group"] == "L4")

DOMAIN_TYPES = ("domain", "full", "regexp", "keyword", "dotless", "wildcard", "pattern")
IP_TYPES = ("cidr",)
LINE_TYPES = ("rule",)
GOOD_TYPES = set(TYPE_META)


def group_of(etype: str) -> str:
    meta = TYPE_META.get(etype)
    return meta["group"] if meta else "L4"


def label_of(etype: str) -> str:
    return TYPE_LABELS.get(etype, etype.upper())


def is_geo_type(etype: str) -> bool:
    """Types DAT / MRS can store without losing information."""
    meta = TYPE_META.get(etype)
    return bool(meta and meta.get("dat"))


def readonly_type(etype: str) -> bool:
    meta = TYPE_META.get(etype)
    return bool(meta and meta.get("readonly"))

_DOMAIN_RE = re.compile(r"^[a-z0-9_*+.\-]+$")
_DOMAIN_LABEL_RE = re.compile(r"^[a-z0-9_\-]+$")


def domain_set_value(value: str) -> str | None:
    """Normalise one item of a mihomo `behavior: domain` rule-set.

    Domain-set syntax follows mihomo's DomainSetBuilder:

      example.com        exact match
      +.example.com      the domain itself and all subdomains
      .example.com       subdomains only (the apex is not matched)
      *.example.com      `*` matches exactly one label, at any position

    Returns None for invalid patterns (or for prefix + wildcard combinations
    that RuleForge does not model).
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
        return None
    return prefix + ".".join(labels)


def wildcard_as_domain_set(value: str) -> str | None:
    """Translate a DOMAIN-WILDCARD glob to domain-set syntax when equivalent.

    A literal glob is just an exact domain; `*.example.com` (glob) matches
    all subdomains and no apex, which is domain-set `.example.com`.  Other
    globs (including `?` or `*` inside a label) are not equivalent and return
    None.
    """
    text = (value or "").strip().lower()
    if not text:
        return None
    if "*" not in text and "?" not in text:
        return domain_set_value(text)
    if text.startswith("*.") and not any(ch in text[2:] for ch in "*?+"):
        return domain_set_value("." + text[2:])
    return None


def domain_set_entry_value(entry: dict) -> str | None:
    """Internal entry -> mihomo domain-set payload value, or None if unsupported."""
    etype = entry.get("type")
    value = entry.get("value", "")
    if etype in ("domain", "domain2"):
        if any(ch in value for ch in "*?+"):
            return None
        value = "+." + value
    elif etype in ("full", "dotless"):
        if any(ch in value for ch in "*?+"):
            return None
    elif etype == "pattern":
        return domain_set_value(value)
    elif etype == "wildcard":
        return wildcard_as_domain_set(value)
    else:
        return None
    return domain_set_value(value)


def normalize_domain(value: str) -> str:
    return value.strip().lower().rstrip(".")


def normalize_cidr(value: str) -> str:
    """Normalise an IP/CIDR; a bare IPv4 address gets /32, a bare IPv6 gets /128."""
    text = value.strip()
    if not text:
        raise ValueError("空的 IP/CIDR")
    if "." in text and ":" not in text:
        # fast path: plain IPv4 avoids building ipaddress objects for big lists
        addr, _, prefix = text.partition("/")
        parts = addr.split(".")
        if len(parts) != 4:
            raise ValueError(f"无效的 IP/CIDR: {value}")
        octets = []
        for part in parts:
            if not part.isdigit() or not part.isascii():
                raise ValueError(f"无效的 IP/CIDR: {value}")
            number = int(part)
            if number > 255:
                raise ValueError(f"无效的 IP/CIDR: {value}")
            octets.append(number)
        if prefix:
            if not prefix.isdigit() or int(prefix) > 32:
                raise ValueError(f"无效的 IP/CIDR: {value}")
            bits = int(prefix)
        else:
            bits = 32
        number = (octets[0] << 24) | (octets[1] << 16) | (octets[2] << 8) | octets[3]
        if bits:
            number &= (0xFFFFFFFF << (32 - bits)) & 0xFFFFFFFF
        else:
            number = 0
        return f"{number >> 24 & 255}.{number >> 16 & 255}.{number >> 8 & 255}.{number & 255}/{bits}"
    if "/" not in text:
        addr = ipaddress.ip_address(text)
        text = f"{text}/{addr.max_prefixlen}"
    net = ipaddress.ip_network(text, strict=False)
    return str(net)


def v4_str(number: int) -> str:
    return f"{number >> 24 & 255}.{number >> 16 & 255}.{number >> 8 & 255}.{number & 255}"


def v4_range_to_cidrs(start: int, end: int) -> list[tuple[int, int]]:
    """Split an inclusive IPv4 range into (network, prefix) blocks."""
    out: list[tuple[int, int]] = []
    while start <= end:
        if start == 0:
            size = 1 << 32
        else:
            size = start & -start
        while size > (end - start + 1):
            size >>= 1
        prefix = 32 - (size.bit_length() - 1)
        out.append((start, prefix))
        start += size
    return out


def is_ipish(value: str) -> bool:
    text = value.strip()
    if not text:
        return False
    try:
        if "/" in text:
            ipaddress.ip_network(text, strict=False)
        else:
            ipaddress.ip_address(text)
        return True
    except ValueError:
        return False


PREFIXES = ("domain:", "full:", "regexp:", "keyword:", "dotless:", "domain2:")


def _strip_rule_prefix(value: str) -> str:
    text = value.strip()
    low = text.lower()
    for prefix in PREFIXES:
        if low.startswith(prefix):
            return text[len(prefix):].strip()
    return text


def _strip_pattern_prefix(value: str) -> str:
    text = _strip_rule_prefix(value)
    while text.startswith(("+.", ".")) and not text.startswith(".."):
        text = text[1:] if text.startswith(".") else text[2:]
    return text


def normalize_entry(entry: dict) -> dict:
    """Validate and canonicalise one entry. Raises ValueError on invalid input."""
    etype = (entry.get("type") or "domain").strip().lower()
    value = entry.get("value")
    if value is None:
        raise ValueError("规则内容为空")
    value = str(value).strip()
    if not value:
        raise ValueError("规则内容为空")

    if etype == "domain2":
        etype = "domain"
    if etype not in TYPE_META:
        raise ValueError(f"未知规则类型: {etype}")

    attrs = entry.get("attrs") or []
    attrs = [str(a).lstrip("@").strip() for a in attrs if str(a).lstrip("@").strip()]
    out = {"type": etype, "value": value}
    if attrs:
        out["attrs"] = sorted(set(attrs))

    token = entry.get("token")
    if token:
        out["token"] = str(token).strip().upper()
    policy = entry.get("policy")
    if policy:
        out["policy"] = str(policy).strip()
    options = entry.get("options") or []
    options = [str(o).strip() for o in options if str(o).strip()]
    if options:
        out["options"] = options

    if etype in ("domain", "full"):
        # "+.x" / ".x" / "domain:x" are suffix syntax: a FULL/DOMAIN rule keeps only the host
        out["value"] = normalize_domain(_strip_pattern_prefix(value))
        if " " in out["value"] or "\t" in out["value"]:
            raise ValueError(f"域名包含空格: {value}")
        if not _DOMAIN_RE.match(out["value"]):
            raise ValueError(f"域名包含非法字符: {value}")
    elif etype == "dotless":
        out["value"] = normalize_domain(_strip_pattern_prefix(value))
        if "." in out["value"]:
            raise ValueError(f"dotless 规则不能包含点: {value}")
    elif etype == "keyword":
        out["value"] = _strip_rule_prefix(value).lower()
    elif etype == "wildcard":
        text = _strip_rule_prefix(value).strip().lower().rstrip(".")
        if not text or any(ch.isspace() for ch in text) or "," in text:
            raise ValueError(f"通配规则包含非法字符: {value}")
        if not re.fullmatch(r"[a-z0-9_\-.*?]+", text):
            raise ValueError(f"通配规则包含非法字符: {value}")
        out["value"] = text
    elif etype == "pattern":
        out["value"] = normalize_domain(_strip_rule_prefix(value))
        if " " in out["value"] or "," in out["value"]:
            raise ValueError(f"域名模式包含非法字符: {value}")
        if domain_set_value(out["value"]) is None:
            raise ValueError(f"域名模式无效: {value}")
    elif etype == "regexp":
        out["value"] = _strip_rule_prefix(value)
        try:
            re.compile(out["value"])
        except re.error as exc:
            raise ValueError(f"正则无效: {exc}") from exc
    elif etype == "cidr":
        out["value"] = normalize_cidr(value)
    elif etype == "geosite":
        text = _strip_rule_prefix(value).lstrip(":").strip().lower()
        if not re.fullmatch(r"[a-z0-9_\-]+", text):
            raise ValueError(f"GEOSITE 代码无效: {value}")
        out["value"] = text
    elif etype == "geoip":
        text = _strip_rule_prefix(value).strip().upper()
        if not re.fullmatch(r"[A-Z0-9\-]{2,8}", text):
            raise ValueError(f"GEOIP 代码无效: {value}")
        out["value"] = text
    elif etype in ("rule-set", "process", "port", "network"):
        if (etype == "process" and out.get("token") in
                ("PROCESS-NAME-REGEX", "PROCESS-PATH-REGEX")):
            # regex payloads may contain commas; the target is the last column
            out["value"] = value.strip()
            if not out["value"]:
                raise ValueError("规则内容为空")
        else:
            out["value"] = _param_value(value)
    elif etype in ("logic", "rule"):
        out["value"] = value
    return out


def _param_value(value: str) -> str:
    """A single Clash column value: no commas (they separate columns)."""
    text = value.strip()
    if not text:
        raise ValueError("规则内容为空")
    if "," in text:
        raise ValueError(f"该类型的参数不能包含逗号: {value}")
    return text


def entry_key(entry: dict) -> tuple:
    return (entry.get("type"), entry.get("value"), tuple(entry.get("attrs") or ()),
            entry.get("policy") or "", tuple(entry.get("options") or ()),
            entry.get("token") or "")


def dedupe_entries(entries: Iterable[dict]) -> tuple[list[dict], int]:
    seen = set()
    out = []
    skipped = 0
    for entry in entries:
        key = entry_key(entry)
        if key in seen:
            skipped += 1
            continue
        seen.add(key)
        out.append(entry)
    return out, skipped


def display_value(entry: dict) -> str:
    return entry.get("value", "")


def sort_key(entry: dict):
    return (entry.get("type", ""), entry.get("value", ""))


# ---------------------------------------------------------------- conversion map

GEOSITE_TYPE_TO_ENTRY = {
    1: "regexp",  # Regex
    2: "domain",  # Domain  (the type every real-world geosite.dat uses for domain rules)
    3: "full",    # Full
}
ENTRY_TO_GEOSITE_TYPE = {v: k for k, v in GEOSITE_TYPE_TO_ENTRY.items()}

SPECIAL_PREFIXES = ("keyword:", "dotless:")


def geosite_decode(kind_code: int, value: str, attrs: list[str]) -> dict:
    """Turn a geosite Domain message into our entry shape."""
    if kind_code == 0:
        low = value
        if low.startswith("keyword:"):
            return _with_attrs({"type": "keyword", "value": low[len("keyword:"):]}, attrs)
        if low.startswith("dotless:"):
            return _with_attrs({"type": "dotless", "value": low[len("dotless:"):]}, attrs)
        return _with_attrs({"type": "domain", "value": value}, attrs)
    etype = GEOSITE_TYPE_TO_ENTRY.get(kind_code, "domain")
    return _with_attrs({"type": etype, "value": value}, attrs)


def geosite_encode(entry: dict) -> tuple[int, str, list[str]]:
    """Return (geosite type code, value, attributes) for one entry."""
    etype = entry["type"]
    value = entry["value"]
    attrs = list(entry.get("attrs") or [])
    if etype == "keyword":
        return 0, "keyword:" + value, attrs
    if etype == "dotless":
        return 0, "dotless:" + value, attrs
    if etype == "wildcard":
        # DOMAIN-WILDCARD uses glob wildcards; geosite can carry the equivalent regexp.
        if "*" not in value and "?" not in value:
            return 3, value, attrs
        return 1, _glob_pattern_regex(value), attrs
    if etype == "pattern":
        # mihomo pattern syntax -> geosite domain/full/regexp
        if value.startswith("+."):
            return 2, value[2:], attrs
        if value.startswith("."):
            return 1, _subdomain_pattern_regex(value[1:]), attrs
        if pattern_has_wildcard(value):
            return 1, _label_wildcard_regex(value), attrs
        return 3, value, attrs
    if etype == "rule":
        raise ValueError("classical 规则无法写入 geosite .dat")
    return ENTRY_TO_GEOSITE_TYPE.get(etype, 2), value, attrs


def pattern_has_wildcard(value: str) -> bool:
    """True when any label of a mihomo pattern is the single-label wildcard `*`."""
    return any(label == "*" for label in value.split("."))


def _label_wildcard_regex(value: str) -> str:
    labels = value.split(".")
    body = r"\.".join("[^.]+" if label == "*" else re.escape(label)
                      for label in labels)
    return "^" + body + "$"


def _glob_pattern_regex(value: str) -> str:
    """DOMAIN-WILDCARD glob (* / ?, crossing dots) -> regexp."""
    out = []
    for ch in value:
        if ch == "*":
            out.append(".*")
        elif ch == "?":
            out.append(".")
        else:
            out.append(re.escape(ch))
    return "^" + "".join(out) + "$"


def _subdomain_pattern_regex(base: str) -> str:
    labels = base.split(".")
    body = r"\.".join(re.escape(label) for label in labels)
    return r"^(?:[^.]+\.)+" + body + "$"


def _with_attrs(entry: dict, attrs: list[str]) -> dict:
    if attrs:
        entry["attrs"] = sorted(set(attrs))
    return entry


ATTR_TOKEN_RE = re.compile(r"@([A-Za-z0-9_.\-]+)")
ATTR_STRIP_RE = re.compile(r"\s*@[A-Za-z0-9_.\-]+")

PREFIX_TYPES = (
    ("domain:", "domain"),
    ("full:", "full"),
    ("regexp:", "regexp"),
    ("keyword:", "keyword"),
    ("dotless:", "dotless"),
    ("cidr:", "cidr"),
    ("ip-cidr:", "cidr"),
    ("ip6-cidr:", "cidr"),
)

CLASH_TOKEN_TYPES = {
    "DOMAIN": "full",
    "DOMAIN-SUFFIX": "domain",
    "DOMAIN-KEYWORD": "keyword",
    "DOMAIN-REGEX": "regexp",
    "DOMAIN-WILDCARD": "wildcard",
    "IP-CIDR": "cidr",
    "IP-CIDR6": "cidr",
    "SRC-IP-CIDR": "cidr",
    "GEOSITE": "geosite",
    "GEOIP": "geoip",
    "SRC-GEOIP": "geoip",
    "RULE-SET": "rule-set",
    "PROCESS-NAME": "process",
    "PROCESS-PATH": "process",
    "PROCESS-NAME-REGEX": "process",
    "PROCESS-PATH-REGEX": "process",
    "DST-PORT": "port",
    "SRC-PORT": "port",
    "IN-PORT": "port",
    "NETWORK": "network",
}

# QuantumultX writes lowercase filter keywords, so accept them on import too.
QX_TOKEN_TYPES = {
    "host": "full",
    "host-suffix": "domain",
    "host-keyword": "keyword",
    "host-regex": "regexp",
    "ip-cidr": "cidr",
    "ip6-cidr": "cidr",
    "geoip": "geoip",
}

LOGIC_TOKENS = ("AND", "OR", "NOT")
REGEX_RULE_TOKENS = ("DOMAIN-REGEX", "PROCESS-NAME-REGEX", "PROCESS-PATH-REGEX")
PORT_RANGE_RE = re.compile(r"^[0-9]+(-[0-9]+)?(/[0-9]+(-[0-9]+)?)*$")


def clash_rule_for(entry: dict) -> str:
    """Render an entry as a Clash/Mihomo rule line (payload item)."""
    etype = entry["type"]
    value = entry["value"]
    if etype in ("rule", "logic"):
        return value
    meta = TYPE_META.get(etype, {})
    if etype == "pattern":
        line = _pattern_token(value)
    elif etype == "cidr":
        line = f"{entry.get('token') or ('IP-CIDR6' if ':' in value else 'IP-CIDR')},{value}"
    elif etype in ("domain", "domain2", "full", "keyword", "regexp", "dotless", "wildcard"):
        line = _atom_token("domain" if etype == "domain2" else etype, value)
    else:
        token = entry.get("token") or meta.get("token")
        line = f"{token},{value}" if token else value
    if entry.get("policy"):
        line += "," + entry["policy"]
    for option in entry.get("options") or []:
        line += "," + option
    return line


def _atom_token(etype: str, value: str) -> str:
    if etype == "domain":
        return f"DOMAIN-SUFFIX,{value}"
    if etype == "full":
        return f"DOMAIN,{value}"
    if etype == "keyword":
        return f"DOMAIN-KEYWORD,{value}"
    if etype == "regexp":
        return f"DOMAIN-REGEX,{value}"
    if etype == "dotless":
        return f"DOMAIN-REGEX,^{value}$"
    return f"DOMAIN-WILDCARD,{value}"


def _pattern_token(value: str) -> str:
    if pattern_has_wildcard(value) or "*" in value or "?" in value:
        # A domain-set `*` is one label; DOMAIN-WILDCARD `*` crosses dots.
        # They are not interchangeable, so do not rewrite wildcard patterns
        # into classical rule lines.
        return ""
    if value.startswith("+."):
        return f"DOMAIN-SUFFIX,{value[2:]}"
    if value.startswith("."):
        # a subdomain-only pattern (apex excluded) is a glob `*.example.com`
        return f"DOMAIN-WILDCARD,*.{value[1:]}"
    return f"DOMAIN,{value}"


def _looks_like_regex_target(token: str) -> bool:
    """Heuristic for pasted config lines: does the last column look like a target?"""
    if not token:
        return False
    return not any(ch in token for ch in "^$\\[](){}*+?|")


def _parse_regex_rule(head: str, text: str, etype: str,
                      target: bool | None) -> dict:
    """Parse a regex-bearing rule, where commas can be part of the payload.

    `target=True` means a full config rule (`rules:` / `.conf`), where the
    trailing column is the target/proxy. `target=False` means a rule-provider
    payload, where everything after the token belongs to the regex.
    `None` uses a conservative heuristic for pasted/unknown text.
    """
    if target is False and head in REGEX_RULE_TOKENS:
        payload = text.split(",", 1)[1].strip() if "," in text else ""
        policy = None
    else:
        work = [part.strip() for part in text.split(",")]
        if len(work) >= 3 and work[-1] == "":
            work = work[:-1]
        if len(work) < 2:
            return {"type": "rule", "value": text}
        if target is True and len(work) >= 3:
            payload = ",".join(work[1:-1])
            policy = work[-1] or None
        elif target is None and len(work) >= 3 and _looks_like_regex_target(work[-1]):
            payload = ",".join(work[1:-1])
            policy = work[-1]
        else:
            payload = ",".join(work[1:])
            policy = None
    payload = payload.strip()
    if not payload:
        return {"type": "rule", "value": text}
    entry = {"type": "regexp", "value": payload}
    if head in ("PROCESS-NAME-REGEX", "PROCESS-PATH-REGEX"):
        entry = {"type": "process", "value": payload, "token": head}
    if policy:
        entry["policy"] = policy
    try:
        return normalize_entry(entry)
    except ValueError:
        return {"type": "rule", "value": text}


def parse_clash_rule(line: str, target: bool | None = None) -> dict:
    """Classify one Clash rule line into an L1/L2/L3/L4 entry.

    Extra columns are kept: "DOMAIN-SUFFIX,x,PROXY" -> policy=PROXY, and
    "IP-CIDR,x,DIRECT,no-resolve" -> policy=DIRECT, options=[no-resolve].

    `target` controls regex-bearing rules: True = a full config rule with a
    trailing target, False = rule-provider payload, None = heuristic.
    """
    text = line.strip()
    if not text:
        return {"type": "rule", "value": text}
    parts = [part.strip() for part in text.split(",")]
    head = parts[0].upper()

    if head in LOGIC_TOKENS:
        return {"type": "logic", "value": text}
    if head in ("MATCH", "FINAL"):
        return {"type": "rule", "value": text}

    # geosite-style prefixes and bare IPs are accepted anywhere
    if "," not in text:
        low = text.lower()
        for prefix, etype in PREFIX_TYPES:
            if low.startswith(prefix):
                rest = text[len(prefix):].strip()
                attrs = ATTR_TOKEN_RE.findall(rest)
                if attrs:
                    rest = ATTR_STRIP_RE.sub("", rest).strip()
                try:
                    entry = {"type": etype, "value": rest}
                    if attrs:
                        entry["attrs"] = sorted(set(attrs))
                    return normalize_entry(entry)
                except ValueError:
                    break
        if is_ipish(text):
            try:
                return normalize_entry({"type": "cidr", "value": text})
            except ValueError:
                pass

    etype = CLASH_TOKEN_TYPES.get(head)
    if not etype:
        etype = QX_TOKEN_TYPES.get(parts[0].strip().lower())
    if not etype or len(parts) < 2 or not parts[1]:
        return {"type": "rule", "value": text}

    if etype == "regexp" or head in REGEX_RULE_TOKENS:
        return _parse_regex_rule(head, text, etype,
                                 target if head in REGEX_RULE_TOKENS else None)

    value = parts[1]
    if etype == "port":
        if not PORT_RANGE_RE.match(value):
            return {"type": "rule", "value": text}
    if etype == "network":
        value = value.lower()

    policy = None
    options = []
    for extra in parts[2:]:
        if extra.lower() in ("no-resolve", "src"):
            options.append(extra)
        elif policy is None:
            policy = extra
        else:
            options.append(extra)

    entry = {"type": etype, "value": value}
    if head in ("SRC-IP-CIDR", "SRC-GEOIP", "PROCESS-PATH", "PROCESS-NAME-REGEX",
                "PROCESS-PATH-REGEX", "SRC-PORT", "IN-PORT", "IP-CIDR6"):
        entry["token"] = head
    if policy:
        entry["policy"] = policy
    if options:
        entry["options"] = options
    try:
        return normalize_entry(entry)
    except ValueError:
        return {"type": "rule", "value": text}


def rule_kind_of(line: str) -> str:
    head = line.split(",", 1)[0].strip().upper()
    return head or "RULE"


# ------------------------------------------------------------------ reverse lookup

def _label_wildcard_match(pattern: str, host: str) -> bool:
    """Match a domain-set pattern where '*' stands for exactly one label."""
    pattern_labels = pattern.lower().split(".")
    host_labels = host.lower().split(".")
    if len(pattern_labels) != len(host_labels):
        return False
    for left, right in zip(pattern_labels, host_labels):
        if left == "*":
            continue
        if left != right:
            return False
    return True


@lru_cache(maxsize=2048)
def _glob_regex(pattern: str) -> re.Pattern:
    out = []
    for ch in pattern:
        if ch == "*":
            out.append(".*")
        elif ch == "?":
            out.append(".")
        else:
            out.append(re.escape(ch))
    return re.compile("^" + "".join(out) + "$", re.IGNORECASE)


def _wildcard_match(pattern: str, host: str) -> bool:
    """Match DOMAIN-WILDCARD globs: '*' any characters, '?' one character."""
    if not pattern:
        return not host
    return _glob_regex(pattern.lower()).match(host.lower()) is not None


def _clash_match(rule: str, host: str, ip) -> bool:
    parts = [part.strip() for part in rule.split(",")]
    if len(parts) < 2:
        return False
    kind = parts[0].upper()
    value = parts[1].lower()
    if ip is not None:
        if kind in ("IP-CIDR", "IP-CIDR6"):
            return ip_in_cidr(ip, value)
        return False
    if kind == "DOMAIN-SUFFIX":
        return host == value or host.endswith("." + value)
    if kind == "DOMAIN":
        return host == value
    if kind == "DOMAIN-KEYWORD":
        return value in host
    if kind == "DOMAIN-REGEX":
        try:
            return re.search(parts[1], host, re.IGNORECASE) is not None
        except re.error:
            return False
    if kind == "DOMAIN-WILDCARD":
        return _wildcard_match(value, host)
    return False


def ip_in_cidr(ip_text: str, cidr: str) -> bool:
    try:
        addr = ipaddress.ip_address(ip_text.strip())
        return addr in ipaddress.ip_network(cidr, strict=False)
    except ValueError:
        return False


def is_destination_cidr(entry: dict) -> bool:
    """True when a cidr entry matches the destination IP (not the source)."""
    if entry.get("type") != "cidr":
        return False
    if (entry.get("token") or "").upper() == "SRC-IP-CIDR":
        return False
    if any(str(opt).lower() == "src" for opt in entry.get("options") or []):
        return False
    return True


def domain_matches(entry: dict, host: str) -> bool:
    """Does a domain (or IP string) match this rule entry?"""
    host = host.strip().lower().rstrip(".")
    etype = entry.get("type")
    raw_value = (entry.get("value") or "").strip()
    value = raw_value.lower()
    if not host or not raw_value:
        return False
    if etype == "domain":
        return host == value or host.endswith("." + value)
    if etype == "full":
        return host == value
    if etype == "keyword":
        return value in host
    if etype == "dotless":
        return "." not in host and host == value
    if etype == "wildcard":
        return _wildcard_match(value, host)
    if etype == "pattern":
        if value.startswith("+."):
            base = value[2:]
            return host == base or host.endswith("." + base)
        if value.startswith("."):
            base = value[1:]
            return host.endswith("." + base)
        if pattern_has_wildcard(value):
            return _label_wildcard_match(value, host)
        return host == value
    if etype == "regexp":
        try:
            # mihomo compiles regexps with IgnoreCase but keeps the pattern
            # intact; lowercasing it here would turn \S into \s and break it.
            return re.search(raw_value, host, re.IGNORECASE) is not None
        except re.error:
            return False
    if etype == "rule":
        return _clash_match(entry.get("value") or "", host, None)
    return False
