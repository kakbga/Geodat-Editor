"""V2Ray geosite.dat / geoip.dat protobuf reader and writer.

Schemas (from v2fly/v2ray-core):

  message GeoSiteList { repeated GeoSite entry = 1; }
  message GeoSite {
    string country_code = 1;
    repeated Domain domain = 2;
  }
  message Domain {
    enum Type { Plain = 0; Regex = 1; Domain = 2; Full = 3; }
    Type type = 1;
    string value = 2;
    repeated Attribute attribute = 3;
  }
  message Attribute { string key = 1; oneof typed_value { bool bool_value = 2; int64 int_value = 3; } }

  message GeoIPList { repeated GeoIP entry = 1; }
  message GeoIP {
    string country_code = 1;
    repeated CIDR cidr = 2;
    bool reverse_match = 3;
  }
  message CIDR { bytes ip = 1; uint32 prefix = 2; }

Hot loops (geoip.dat can hold a million CIDRs) use direct byte scanning instead
of the generic field iterator; the generic parser remains as a fallback.
"""
from __future__ import annotations

import gzip
import ipaddress

from . import model
from .protobuf import (ProtoError, encode_bytes_field, encode_varint_field, iter_fields,
                       read_varint, write_varint)

GZIP_MAGIC = b"\x1f\x8b"


class DatError(ValueError):
    pass


def maybe_gunzip(data: bytes) -> tuple[bytes, bool]:
    if data[:2] == GZIP_MAGIC:
        try:
            return gzip.decompress(data), True
        except OSError as exc:
            raise DatError(f"gzip 解压失败: {exc}") from exc
    return data, False


# ------------------------------------------------------------------ geosite read

def _read_attribute(buf: bytes) -> str | None:
    key = None
    truthy = False
    has_value = False
    for field, wire, value in iter_fields(buf):
        if field == 1 and wire == 2:
            key = value.decode("utf-8", "replace")
        elif field == 2 and wire == 0:
            has_value = True
            truthy = bool(value)
        elif field == 3 and wire == 0:
            has_value = True
            truthy = value != 0
    if not key:
        return None
    if has_value and not truthy:
        return None
    return key


def _read_domain(buf: bytes) -> dict:
    kind = 0
    value = ""
    attrs: list[str] = []
    for field, wire, val in iter_fields(buf):
        if field == 1 and wire == 0:
            kind = val
        elif field == 2 and wire == 2:
            value = val.decode("utf-8", "replace")
        elif field == 3 and wire == 2:
            attr = _read_attribute(val)
            if attr:
                attrs.append(attr)
    return model.geosite_decode(kind, value, attrs)


def read_geosite(data: bytes) -> list[dict]:
    """Return [{"name": "CN", "entries": [...]}]."""
    categories = []
    for field, wire, val in iter_fields(data):
        if field != 1 or wire != 2:
            continue
        code = ""
        entries: list[dict] = []
        for f2, w2, v2 in iter_fields(val):
            if f2 == 1 and w2 == 2:
                code = v2.decode("utf-8", "replace")
            elif f2 == 2 and w2 == 2:
                entries.append(_read_domain(v2))
        if code:
            categories.append({"name": code, "entries": entries})
    if not categories:
        raise DatError("不是有效的 geosite .dat（未找到任何分类）")
    return categories


# ------------------------------------------------------------------ geoip read

def _cidr_from_bytes(ip: bytes, prefix: int) -> str:
    if len(ip) == 4:
        return f"{ip[0]}.{ip[1]}.{ip[2]}.{ip[3]}/{min(prefix, 32)}"
    if len(ip) == 16:
        if ip[:12] == b"\x00" * 10 + b"\xff\xff":
            return f"{ip[12]}.{ip[13]}.{ip[14]}.{ip[15]}/{min(max(0, prefix - 96), 32)}"
        addr = ipaddress.IPv6Address(ip)
        return str(ipaddress.ip_network(f"{addr}/{min(prefix, 128)}", strict=False))
    raise DatError(f"CIDR 的 IP 长度无效: {len(ip)}")


def _varint(buf: bytes, pos: int) -> tuple[int, int]:
    result = 0
    shift = 0
    while True:
        byte = buf[pos]
        pos += 1
        result |= (byte & 0x7F) << shift
        if byte < 0x80:
            return result, pos
        shift += 7
        if shift > 63:
            raise DatError("varint 过长")


def _skip_field(buf: bytes, pos: int, tag: int) -> int:
    wire = tag & 7
    if wire == 0:
        _, pos = _varint(buf, pos)
    elif wire == 1:
        pos += 8
    elif wire == 2:
        length, pos = _varint(buf, pos)
        pos += length
    elif wire == 5:
        pos += 4
    else:
        raise DatError(f"不支持的 wire type {wire}")
    return pos


def _read_geoip_fast(data: bytes) -> list[dict]:
    categories: list[dict] = []
    pos = 0
    end_of_data = len(data)
    while pos < end_of_data:
        tag = data[pos]
        pos += 1
        if tag != 0x0A:
            pos = _skip_field(data, pos, tag)
            continue
        length, pos = _varint(data, pos)
        msg_end = pos + length
        code = ""
        entries: list[dict] = []
        reverse = False
        while pos < msg_end:
            tag = data[pos]
            pos += 1
            if tag == 0x0A:
                size, pos = _varint(data, pos)
                code = data[pos:pos + size].decode("utf-8", "replace")
                pos += size
            elif tag == 0x12:
                size, pos = _varint(data, pos)
                cidr_end = pos + size
                ip = b""
                prefix = 0
                while pos < cidr_end:
                    ctag = data[pos]
                    pos += 1
                    if ctag == 0x0A:
                        isize, pos = _varint(data, pos)
                        ip = data[pos:pos + isize]
                        pos += isize
                    elif ctag == 0x10:
                        prefix, pos = _varint(data, pos)
                    else:
                        pos = _skip_field(data, pos, ctag)
                if ip:
                    entries.append({"type": "cidr", "value": _cidr_from_bytes(ip, prefix)})
                pos = cidr_end
            elif tag == 0x18:
                reverse = True
                _, pos = _varint(data, pos)
            else:
                pos = _skip_field(data, pos, tag)
        if code:
            category = {"name": code, "entries": entries}
            if reverse:
                category["reverse"] = True
            categories.append(category)
        pos = msg_end
    if not categories:
        raise DatError("不是有效的 geoip .dat（未找到任何分类）")
    return categories


def read_geoip(data: bytes) -> list[dict]:
    try:
        return _read_geoip_fast(data)
    except (IndexError, UnicodeDecodeError):
        raise DatError("不是有效的 geoip .dat（结构无法解析）")
    except DatError:
        raise
    except Exception as exc:  # noqa: BLE001 - generic parser is the fallback
        return _read_geoip_generic(data)


def _read_geoip_generic(data: bytes) -> list[dict]:
    categories = []
    for field, wire, val in iter_fields(data):
        if field != 1 or wire != 2:
            continue
        code = ""
        entries = []
        reverse = False
        for f2, w2, v2 in iter_fields(val):
            if f2 == 1 and w2 == 2:
                code = v2.decode("utf-8", "replace")
            elif f2 == 2 and w2 == 2:
                ip = b""
                prefix = 0
                for f3, w3, v3 in iter_fields(v2):
                    if f3 == 1 and w3 == 2:
                        ip = v3
                    elif f3 == 2 and w3 == 0:
                        prefix = v3
                if ip:
                    entries.append({"type": "cidr", "value": _cidr_from_bytes(ip, prefix)})
            elif f2 == 3 and w2 == 0:
                reverse = bool(v2)
        if code:
            cat = {"name": code, "entries": entries}
            if reverse:
                cat["reverse"] = True
            categories.append(cat)
    if not categories:
        raise DatError("不是有效的 geoip .dat（未找到任何分类）")
    return categories


# ----------------------------------------------------------------- geosite write

def _write_attribute(key: str) -> bytes:
    out = encode_bytes_field(1, key)
    out += encode_varint_field(2, 1)
    return out


def write_geosite(categories: list[dict]) -> bytes:
    out = bytearray()
    for cat in categories:
        body = bytearray()
        body += encode_bytes_field(1, cat["name"])
        for entry in cat["entries"]:
            code, value, attrs = model.geosite_encode(entry)
            domain = bytearray()
            if code:
                domain += encode_varint_field(1, code)
            domain += encode_bytes_field(2, value)
            for attr in attrs:
                domain += encode_bytes_field(3, _write_attribute(attr))
            body += encode_bytes_field(2, bytes(domain))
        out += encode_bytes_field(1, bytes(body))
    return bytes(out)


# ------------------------------------------------------------------- geoip write

def _append_varint(out: bytearray, value: int) -> None:
    while value >= 0x80:
        out.append((value & 0x7F) | 0x80)
        value >>= 7
    out.append(value)


def _ip_bytes(value: str) -> tuple[bytes, int]:
    if "." in value and ":" not in value:
        addr, _, prefix = value.partition("/")
        parts = addr.split(".")
        number = 0
        for part in parts:
            number = (number << 8) | (int(part) & 0xFF)
        return number.to_bytes(4, "big"), int(prefix or 32)
    net = ipaddress.ip_network(value, strict=False)
    return net.network_address.packed, net.prefixlen


def write_geoip(categories: list[dict]) -> bytes:
    out = bytearray()
    for cat in categories:
        body = bytearray()
        name = cat["name"].encode("utf-8")
        body.append(0x0A)
        _append_varint(body, len(name))
        body += name
        for entry in cat["entries"]:
            if entry.get("type") != "cidr":
                raise DatError(f"geoip 只接受 CIDR 条目，收到 {entry.get('type')}")
            ip, prefix = _ip_bytes(entry["value"])
            cidr = bytearray()
            cidr.append(0x0A)
            _append_varint(cidr, len(ip))
            cidr += ip
            if prefix:
                cidr.append(0x10)
                _append_varint(cidr, prefix)
            body.append(0x12)
            _append_varint(body, len(cidr))
            body += cidr
        if cat.get("reverse"):
            body += b"\x18\x01"
        out.append(0x0A)
        _append_varint(out, len(body))
        out += body
    return bytes(out)
