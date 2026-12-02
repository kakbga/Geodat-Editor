"""Extract the icon resources from a PE executable and write a multi-size .ico.

Usage: python tools/extract_icon.py <source.exe> <out.ico>
"""
from __future__ import annotations

import struct
import sys

RT_ICON = 3
RT_GROUP_ICON = 14


def read_pe(path: str) -> bytes:
    with open(path, "rb") as fh:
        return fh.read()


def sections(data: bytes):
    e_lfanew = struct.unpack_from("<I", data, 0x3C)[0]
    assert data[e_lfanew:e_lfanew + 4] == b"PE\x00\x00"
    coff = e_lfanew + 4
    num_sections = struct.unpack_from("<H", data, coff + 2)[0]
    opt_size = struct.unpack_from("<H", data, coff + 16)[0]
    opt = coff + 20
    magic = struct.unpack_from("<H", data, opt)[0]
    dd = opt + (96 if magic == 0x10B else 112)
    res_rva, res_size = struct.unpack_from("<II", data, dd + 16)
    table = opt + opt_size
    out = []
    for index in range(num_sections):
        base = table + index * 40
        name = data[base:base + 8].rstrip(b"\x00").decode("ascii", "replace")
        vsize, vaddr, rawsize, rawptr = struct.unpack_from("<IIII", data, base + 8)
        out.append((name, vaddr, vsize, rawptr, rawsize))
    return out, res_rva, res_size


def rva_to_off(sects, rva: int) -> int:
    for _name, vaddr, vsize, rawptr, rawsize in sects:
        if vaddr <= rva < vaddr + max(vsize, rawsize):
            return rawptr + (rva - vaddr)
    return rva


def parse_resources(data: bytes):
    sects, res_rva, res_size = sections(data)
    if not res_rva:
        return {}
    base = rva_to_off(sects, res_rva)

    def walk(offset: int, path: list[int]):
        result = {}
        rel = base + offset
        chars, ts, major, minor, named, ids = struct.unpack_from("<IIHHHH", data, rel)
        for i in range(named + ids):
            entry = rel + 16 + i * 8
            name_id, data_off = struct.unpack_from("<II", data, entry)
            key = name_id & 0x7FFFFFFF
            if data_off & 0x80000000:
                sub = data_off & 0x7FFFFFFF
                result.update(walk(sub, path + [key]))
            else:
                data_entry = base + data_off
                rva, size, _cp, _res = struct.unpack_from("<IIII", data, data_entry)
                result[tuple(path + [key])] = (rva, size)
        return result

    return walk(0, [])


def build_ico(data: bytes, resources: dict) -> bytes:
    groups = {key: val for key, val in resources.items()
              if len(key) == 3 and key[0] == RT_GROUP_ICON}
    icons = {key[1]: val for key, val in resources.items()
             if len(key) == 3 and key[0] == RT_ICON}
    if not groups:
        raise SystemExit("no RT_GROUP_ICON resource found")
    _key, (grp_rva, grp_size) = max(groups.items(), key=lambda item: len(icons))
    sects, _res_rva, _res_size = sections(data)
    grp_off = rva_to_off(sects, grp_rva)
    grp = data[grp_off:grp_off + grp_size]
    _reserved, itype, count = struct.unpack_from("<HHH", grp, 0)
    assert itype == 1, "unknown icon type"

    entries = []
    images = []
    for i in range(count):
        off = 6 + i * 14
        width, height, colors, reserved, planes, bitcount, size, icon_id = struct.unpack_from(
            "<BBBBHHIH", grp, off)
        icon_rva, icon_size = icons[icon_id]
        icon_off = rva_to_off(sects, icon_rva)
        image = data[icon_off:icon_off + icon_size]
        entries.append((width, height, colors, reserved, planes, bitcount))
        images.append(image)

    header = struct.pack("<HHH", 0, 1, len(entries))
    offset = 6 + 16 * len(entries)
    directory = bytearray()
    payload = bytearray()
    for (width, height, colors, reserved, planes, bitcount), image in zip(entries, images):
        directory += struct.pack("<BBBBHHII", width, height, colors, reserved, planes,
                                 bitcount, len(image), offset + len(payload))
        payload += image
    return header + bytes(directory) + bytes(payload)


if __name__ == "__main__":
    source = sys.argv[1]
    target = sys.argv[2]
    raw = read_pe(source)
    res = parse_resources(raw)
    ico = build_ico(raw, res)
    with open(target, "wb") as fh:
        fh.write(ico)
    print(f"wrote {target} ({len(ico)} bytes)")
