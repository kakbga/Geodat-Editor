"""Mihomo binary rule-set (.mrs) reader and writer.

Layout (mihomo/rules/provider/mrs_reader.go + mrs_converter.go):

    zstd frame containing
      "MRS\\x01"           magic, 4 bytes  ('M', 'R', 'S', 1)
      behavior            1 byte, 0 = domain, 1 = ipcidr
      count               int64 big-endian (number of source rules)
      extra length        int64 big-endian (reserved, normally 0)
      extra bytes
      payload             domain: succinct trie, ipcidr: 16-byte address ranges

Domain payload (component/trie/domain_set_bin.go):

    version 1 (u8)
    leaves count (int64 BE) + that many uint64 BE      one bit per trie node
    labelBitmap count (int64 BE) + that many uint64 BE 0 = child edge, 1 = end of node
    labels length (int64 BE) + labels bytes

IpCidr payload (component/cidr/ipcidr_set_bin.go):

    version 1 (u8)
    range count (int64 BE)
    for each range: from[16] BE, to[16] BE   (IPv4 mapped into ::ffff:0:0/96)
"""
from __future__ import annotations

import ipaddress
import struct

try:
    import zstandard as _zstd
except Exception:  # pragma: no cover - dependency guard
    _zstd = None

MAGIC = b"MRS\x01"
BEHAVIOR_NAMES = {0: "domain", 1: "ipcidr", 2: "classical"}
BEHAVIOR_CODES = {v: k for k, v in BEHAVIOR_NAMES.items()}
ZSTD_MAGIC = b"\x28\xb5\x2f\xfd"


class MrsError(ValueError):
    pass


def is_zstd(data: bytes) -> bool:
    return data[:4] == ZSTD_MAGIC


def looks_like_mrs(data: bytes) -> bool:
    return is_zstd(data) or data[:4] == MAGIC


# ------------------------------------------------------------------ bit helpers

class _Bits:
    """Little-endian bit packing into uint64 words (matches Go's setBit)."""

    __slots__ = ("words",)

    def __init__(self) -> None:
        self.words: list[int] = []

    def __len__(self) -> int:
        return len(self.words) * 64

    def set(self, index: int, value: int = 1) -> None:
        word = index >> 6
        while len(self.words) <= word:
            self.words.append(0)
        if value:
            self.words[word] |= 1 << (index & 63)
        else:
            self.words[word] &= ~(1 << (index & 63))

    def get(self, index: int) -> int:
        word = index >> 6
        if word >= len(self.words):
            return 0
        return (self.words[word] >> (index & 63)) & 1

    def pack(self) -> bytes:
        return b"".join(struct.pack(">Q", w & 0xFFFFFFFFFFFFFFFF) for w in self.words)

    @classmethod
    def unpack(cls, blob: bytes) -> "_Bits":
        if len(blob) % 8:
            raise MrsError("位图长度不是 8 的倍数")
        bits = cls()
        bits.words = list(struct.unpack(">" + "Q" * (len(blob) // 8), blob))
        return bits

    def ones(self) -> list[int]:
        out = []
        for wi, word in enumerate(self.words):
            base = wi << 6
            while word:
                low = word & -word
                out.append(base + low.bit_length() - 1)
                word ^= low
        return out


# --------------------------------------------------------------- domain patterns

def _pattern_parts(pattern: str) -> list[str]:
    """Split a mihomo/Clash domain pattern into labels (no wildcard prefix)."""
    text = pattern.strip().lower()
    if not text:
        raise MrsError("空域名规则")
    if text.startswith("+."):
        text = text[2:]
    elif text.startswith("."):
        text = text[1:]
    parts = text.split(".")
    if any(part == "" for part in parts):
        raise MrsError(f"域名格式无效: {pattern}")
    return parts


def _pattern_keys(pattern: str) -> list[str]:
    """Internal reversed keys for one pattern, mirroring DomainSetBuilder.Insert."""
    text = pattern.strip().lower()
    if not text:
        raise MrsError("空域名规则")
    if text.startswith("*."):
        parts = _pattern_parts(text[2:])
        keys = [".".join(["*"] + parts)]
    elif text.startswith("+."):
        base = _pattern_parts(text)
        joined = ".".join(base)
        keys = [joined, "+." + joined]
    elif text.startswith("."):
        # `.x` means subdomains only; the set stores just the wildcard key
        base = _pattern_parts(text)
        keys = ["+." + ".".join(base)]
    else:
        keys = [".".join(_pattern_parts(text))]
    return [key[::-1] for key in keys]


def _build_domain_bin(patterns: list[str]) -> bytes:
    keys: list[str] = []
    for pattern in patterns:
        keys.extend(_pattern_keys(pattern))
    if not keys:
        raise MrsError("没有可写入的域名规则")
    keys = sorted(set(keys), key=lambda s: s.encode("utf-8"))

    leaves = _Bits()
    bitmap = _Bits()
    labels = bytearray()

    queue = [(0, len(keys))]
    node_id = 0
    bit_index = 0
    col = 0
    while queue:
        next_queue = []
        for start, end in queue:
            pos = start
            if pos < end and col == len(keys[pos]):
                leaves.set(node_id)
                pos += 1
            cursor = pos
            while cursor < end:
                first = cursor
                ch = keys[cursor][col]
                while cursor < end and keys[cursor][col] == ch:
                    cursor += 1
                next_queue.append((first, cursor))
                labels.append(ord(ch))
                bitmap.set(bit_index, 0)
                bit_index += 1
            bitmap.set(bit_index, 1)
            bit_index += 1
            node_id += 1
        queue = next_queue
        col += 1

    out = bytearray()
    out += b"\x01"
    out += struct.pack(">q", len(leaves.words))
    out += leaves.pack()
    out += struct.pack(">q", len(bitmap.words))
    out += bitmap.pack()
    out += struct.pack(">q", len(labels))
    out += bytes(labels)
    return bytes(out)


def _read_domain_bin(buf: bytes, offset: int) -> list[str]:
    if offset >= len(buf) or buf[offset] != 1:
        raise MrsError("域名规则集版本不支持")
    pos = offset + 1

    def read_i64() -> int:
        nonlocal pos
        if pos + 8 > len(buf):
            raise MrsError("域名规则集被截断")
        value = struct.unpack_from(">q", buf, pos)[0]
        pos += 8
        return value

    leaves_len = read_i64()
    leaves = _Bits.unpack(buf[pos:pos + 8 * leaves_len])
    pos += 8 * leaves_len
    bitmap_len = read_i64()
    bitmap = _Bits.unpack(buf[pos:pos + 8 * bitmap_len])
    pos += 8 * bitmap_len
    labels_len = read_i64()
    labels = buf[pos:pos + labels_len]

    ones = bitmap.ones()

    def select(k: int) -> int:
        if k < 0 or k >= len(ones):
            raise MrsError("域名规则集索引越界")
        return ones[k]

    found: list[str] = []
    stack: list[tuple[int, int, int]] = [(0, 0, 0)]  # node, bit index, depth marker
    current = bytearray()

    def walk(node_id: int, bit_index: int) -> None:
        if leaves.get(node_id):
            found.append(bytes(current).decode("utf-8", "replace"))
        while True:
            if bitmap.get(bit_index):
                return
            current.append(labels[bit_index - node_id])
            next_node = bit_index - node_id + 1
            walk(next_node, select(next_node - 1) + 1)
            current.pop()
            bit_index += 1

    walk(0, 0)
    return found


def _domain_patterns_to_entries(raw_keys: list[str]) -> list[dict]:
    exact: set[str] = set()
    suffix: set[str] = set()
    wildcard: set[str] = set()
    for key in raw_keys:
        if key.endswith("+"):
            base = key[:-1][::-1].lstrip(".").lower()
            if base:
                suffix.add(base)
            continue
        value = key[::-1].lower()
        if not value:
            continue
        if any(part == "*" for part in value.split(".")):
            wildcard.add(value)
        else:
            exact.add(value)
    entries = []
    for base in sorted(suffix):
        if base in exact:
            exact.discard(base)
            entries.append({"type": "pattern", "value": f"+.{base}"})
        else:
            entries.append({"type": "pattern", "value": f".{base}"})
    entries += [{"type": "pattern", "value": item} for item in sorted(wildcard)]
    entries += [{"type": "pattern", "value": item} for item in sorted(exact)]
    return entries


# -------------------------------------------------------------------- ipcidr bin

def _addr16(value: str) -> bytes:
    addr = ipaddress.ip_address(value)
    if addr.version == 4:
        return b"\x00" * 10 + b"\xff\xff" + addr.packed
    return addr.packed


def _merge_ranges(items: list[tuple[int, int]]) -> list[tuple[int, int]]:
    items.sort()
    out: list[list[int]] = []
    for start, end in items:
        if out and start <= out[-1][1] + 1:
            out[-1][1] = max(out[-1][1], end)
        else:
            out.append([start, end])
    return [(s, e) for s, e in out]


def _ranges_from_cidrs(entries: list[dict]) -> list[tuple[bytes, bytes]]:
    v4: list[tuple[int, int]] = []
    v6: list[tuple[int, int]] = []
    for entry in entries:
        value = entry["value"]
        if "." in value and ":" not in value:
            addr, _, prefix = value.partition("/")
            octets = addr.split(".")
            number = 0
            for octet in octets:
                number = (number << 8) | (int(octet) & 0xFF)
            bits = int(prefix or 32)
            mask = (0xFFFFFFFF << (32 - bits)) & 0xFFFFFFFF if bits else 0
            start = number & mask
            v4.append((start, start | (0xFFFFFFFF ^ mask)))
            continue
        net = ipaddress.ip_network(value, strict=False)
        target = v4 if net.version == 4 else v6
        target.append((int(net.network_address), int(net.broadcast_address)))
    ranges = []
    for start, end in _merge_ranges(v4):
        ranges.append((b"\x00" * 10 + b"\xff\xff" + start.to_bytes(4, "big"),
                       b"\x00" * 10 + b"\xff\xff" + end.to_bytes(4, "big")))
    for start, end in _merge_ranges(v6):
        ranges.append((start.to_bytes(16, "big"), end.to_bytes(16, "big")))
    return ranges


def _build_ipcidr_bin(entries: list[dict]) -> bytes:
    ranges = _ranges_from_cidrs(entries)
    if not ranges:
        raise MrsError("没有可写入的 IP 段")
    out = bytearray()
    out += b"\x01"
    out += struct.pack(">q", len(ranges))
    for start, end in ranges:
        out += start + end
    return bytes(out)


def _read_ipcidr_bin(buf: bytes, offset: int) -> list[dict]:
    if offset >= len(buf) or buf[offset] != 1:
        raise MrsError("IP 规则集版本不支持")
    pos = offset + 1
    if pos + 8 > len(buf):
        raise MrsError("IP 规则集被截断")
    count = struct.unpack_from(">q", buf, pos)[0]
    pos += 8
    entries: list[dict] = []
    for _ in range(max(0, count)):
        if pos + 32 > len(buf):
            raise MrsError("IP 规则集被截断")
        first = buf[pos:pos + 16]
        last = buf[pos + 16:pos + 32]
        pos += 32
        v4_first = first[:12] == b"\x00" * 10 + b"\xff\xff"
        v4_last = last[:12] == b"\x00" * 10 + b"\xff\xff"
        if v4_first and v4_last:
            start = int.from_bytes(first[12:], "big")
            end = int.from_bytes(last[12:], "big")
            if start > end:
                continue
            for network, prefix in _v4_range_to_cidrs(start, end):
                entries.append({"type": "cidr",
                                "value": f"{(network >> 24) & 255}.{(network >> 16) & 255}.{(network >> 8) & 255}.{network & 255}/{prefix}"})
            continue
        if v4_first or v4_last:
            continue
        start_addr = ipaddress.IPv6Address(first)
        end_addr = ipaddress.IPv6Address(last)
        if int(start_addr) > int(end_addr):
            continue
        for net in ipaddress.summarize_address_range(start_addr, end_addr):
            entries.append({"type": "cidr", "value": str(net)})
    return entries


def _v4_range_to_cidrs(start: int, end: int) -> list[tuple[int, int]]:
    out: list[tuple[int, int]] = []
    while start <= end:
        size = (start & -start) if start else 1 << 32
        while size > (end - start + 1):
            size >>= 1
        out.append((start, 32 - (size.bit_length() - 1)))
        start += size
    return out


# ------------------------------------------------------------------- public api

def decompress(data: bytes) -> tuple[bytes, bool]:
    if is_zstd(data):
        if _zstd is None:
            raise MrsError("缺少 zstandard 依赖，无法读取 .mrs")
        try:
            return _zstd.ZstdDecompressor().decompress(data, max_output_size=1 << 31), True
        except Exception as exc:
            raise MrsError(f"zstd 解压失败: {exc}") from exc
    return data, False


def read_mrs(data: bytes) -> dict:
    raw, compressed = decompress(data)
    if raw[:4] != MAGIC:
        raise MrsError("不是有效的 .mrs 文件（magic 不匹配）")
    if len(raw) < 13:
        raise MrsError("不是有效的 .mrs 文件（头部被截断）")
    behavior = BEHAVIOR_NAMES.get(raw[4])
    if behavior is None:
        raise MrsError(f"未知的 mrs behavior: {raw[4]}")
    if behavior == "classical":
        raise MrsError("classical 类型的 .mrs 暂不支持")
    count = struct.unpack_from(">q", raw, 5)[0]
    extra_len = struct.unpack_from(">q", raw, 13)[0]
    pos = 21 + max(0, extra_len)
    if behavior == "domain":
        entries = _domain_patterns_to_entries(_read_domain_bin(raw, pos))
    else:
        entries = _read_ipcidr_bin(raw, pos)
    return {"behavior": behavior, "entries": entries, "count": count, "compressed": compressed}


def write_mrs(behavior: str, entries: list[dict]) -> bytes:
    if behavior not in ("domain", "ipcidr"):
        raise MrsError(f"不支持的 mrs behavior: {behavior}")
    if _zstd is None:
        raise MrsError("缺少 zstandard 依赖，无法写出 .mrs")
    if behavior == "domain":
        patterns = []
        for entry in entries:
            etype = entry.get("type")
            value = entry.get("value", "")
            if etype == "pattern":
                patterns.append(value)
            elif etype == "domain":
                patterns.append("+." + value)
            elif etype == "full":
                patterns.append(value)
            elif etype == "domain2":
                patterns.append("+." + value)
            elif etype == "wildcard":
                patterns.append(value)
        if not patterns:
            raise MrsError("没有可写入 mihomo 的域名规则（仅支持域名/后缀/通配）")
        payload = _build_domain_bin(patterns)
        count = len(patterns)
    else:
        cidrs = [e for e in entries if e.get("type") == "cidr"]
        payload = _build_ipcidr_bin(cidrs)
        count = len(cidrs)

    body = bytearray()
    body += MAGIC
    body += bytes([BEHAVIOR_CODES[behavior]])
    body += struct.pack(">q", count)
    body += struct.pack(">q", 0)
    body += payload
    return _zstd.ZstdCompressor(level=19).compress(bytes(body))


def skipped_for_mrs(entries: list[dict]) -> dict[str, int]:
    """Count entries an mrs cannot represent, keyed by type."""
    bad: dict[str, int] = {}
    for entry in entries:
        etype = entry.get("type")
        if etype not in ("pattern", "domain", "full", "domain2", "wildcard", "cidr"):
            bad[etype] = bad.get(etype, 0) + 1
    return bad
