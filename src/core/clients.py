"""Client presets: what file each proxy client actually consumes."""

CLIENTS = [
    {
        "key": "mihomo",
        "name": "Mihomo / Meta",
        "default": "yaml-classical",
        "formats": [
            {"key": "yaml-classical", "label": "YAML · classical（通用的）", "ext": ".yaml",
             "desc": "config 里写 behavior: classical + format: yaml", "policy": "none"},
            {"key": "yaml-domain", "label": "YAML · domain（域名集）", "ext": ".yaml",
             "desc": "behavior: domain + format: yaml，只写域名", "policy": "none"},
            {"key": "yaml-ipcidr", "label": "YAML · ipcidr（IP 集）", "ext": ".yaml",
             "desc": "behavior: ipcidr + format: yaml，只写 IP 段", "policy": "none"},
            {"key": "mrs-domain", "label": "MRS · domain（域名集）", "ext": ".mrs",
             "desc": "behavior: domain + format: mrs", "policy": "none"},
            {"key": "mrs-ipcidr", "label": "MRS · ipcidr（IP 集）", "ext": ".mrs",
             "desc": "behavior: ipcidr + format: mrs", "policy": "none"},
        ],
    },
    {
        "key": "v2ray",
        "name": "v2rayN / Xray",
        "default": "geosite",
        "formats": [
            {"key": "geosite", "label": "geosite.dat", "ext": ".dat",
             "desc": "域名分类数据，geosite.dat, geoip.dat 引用", "policy": "none"},
            {"key": "geoip", "label": "geoip.dat", "ext": ".dat",
             "desc": "IP 分类数据，GEOIP,xx 引用", "policy": "none"},
        ],
    },
    {
        "key": "qx",
        "name": "QuantumultX",
        "default": "list",
        "formats": [
            {"key": "list", "label": "规则集（.list）", "ext": ".list",
             "desc": "小写 token：host-suffix / host / ip-cidr", "policy": "optional"},
        ],
    },
    {
        "key": "surge",
        "name": "Surge / Shadowrocket",
        "default": "list",
        "formats": [
            {"key": "list", "label": "规则集（.list）", "ext": ".list",
             "desc": "大写 token：DOMAIN-SUFFIX / DOMAIN / IP-CIDR", "policy": "none"},
            {"key": "conf", "label": "配置片段（.conf）", "ext": ".conf",
             "desc": "可直接粘进 [Rule] 段", "policy": "required"},
        ],
    },
    {
        "key": "txt",
        "name": "TXT（纯文本）",
        "default": "rules",
        "formats": [
            {"key": "rules", "label": "规则行（.txt）", "ext": ".txt",
             "desc": "每行一条，保留策略列", "policy": "required"},
            {"key": "domains", "label": "纯域名 / IP 列表", "ext": ".txt",
             "desc": "只保留值，便于自己二次处理", "policy": "none"},
        ],
    },
]


def get_client(key: str):
    for client in CLIENTS:
        if client["key"] == key:
            return client
    return None


def get_format(client_key: str, fmt_key: str):
    client = get_client(client_key)
    if not client:
        return None
    for fmt in client["formats"]:
        if fmt["key"] == fmt_key:
            return fmt
    return None


def default_format(client_key: str) -> str:
    client = get_client(client_key)
    if client:
        return client["default"]
    return ""


# text formats that can be pasted; binary DAT/MRS are not pasteable
PASTE_TABLE = [
    ("mihomo", "yaml-classical", "YAML · classical（payload 行）"),
    ("mihomo", "yaml-rules", "YAML · rules（规则行）"),
    ("mihomo", "yaml-domain", "YAML · domain（域名集）"),
    ("mihomo", "yaml-ipcidr", "YAML · ipcidr（IP 集）"),
    ("mihomo", "domain-text", "Mihomo 域名集文本（每行模式，裸值=精确）"),
    ("v2ray", "geosite-text", "geosite 规则行（domain:x / full:x）"),
    ("v2ray", "geoip-text", "geoip IP 段（10.0.0.0/8）"),
    ("qx", "list", "规则集（.list，host-suffix）"),
    ("surge", "list", "规则集（.list，DOMAIN-SUFFIX）"),
    ("surge", "conf", "配置片段（.conf）"),
    ("txt", "rules", "规则行（.txt）"),
    ("txt", "domains", "纯域名 / IP 列表"),
]


def paste_choices() -> list[dict]:
    """Options for the paste dialog's format picker (mirrors the export dialog)."""
    names = {spec["key"]: spec["name"] for spec in CLIENTS}
    out = []
    for client_key, fmt_key, label in PASTE_TABLE:
        out.append({
            "value": f"{client_key}:{fmt_key}",
            "client": names.get(client_key, client_key),
            "label": label,
        })
    return out
