"""Minimal protobuf wire-format codec.

Only what the geo data formats need: varints, length-delimited fields and
32-bit integers.  Encoder emits fields in the order given, which matches what
protoc produces for the checked-in .proto schemas.
"""
from __future__ import annotations

import struct


class ProtoError(ValueError):
    pass


def read_varint(buf: bytes, pos: int):
    result = 0
    shift = 0
    while True:
        if pos >= len(buf):
            raise ProtoError("truncated varint")
        b = buf[pos]
        pos += 1
        result |= (b & 0x7F) << shift
        if not b & 0x80:
            return result, pos
        shift += 7
        if shift > 70:
            raise ProtoError("varint too long")


def write_varint(value: int) -> bytes:
    if value < 0:
        value += 1 << 64
    out = bytearray()
    while True:
        b = value & 0x7F
        value >>= 7
        if value:
            out.append(b | 0x80)
        else:
            out.append(b)
            return bytes(out)


def iter_fields(buf: bytes):
    """Yield (field_number, wire_type, value) with value decoded by wire type."""
    pos = 0
    n = len(buf)
    while pos < n:
        key, pos = read_varint(buf, pos)
        field, wire = key >> 3, key & 7
        if field == 0:
            raise ProtoError("invalid field number 0")
        if wire == 0:
            value, pos = read_varint(buf, pos)
        elif wire == 1:
            if pos + 8 > n:
                raise ProtoError("truncated fixed64")
            value = buf[pos:pos + 8]
            pos += 8
        elif wire == 2:
            length, pos = read_varint(buf, pos)
            if pos + length > n:
                raise ProtoError("truncated length-delimited field")
            value = buf[pos:pos + length]
            pos += length
        elif wire == 5:
            if pos + 4 > n:
                raise ProtoError("truncated fixed32")
            value = buf[pos:pos + 4]
            pos += 4
        else:
            raise ProtoError(f"unsupported wire type {wire}")
        yield field, wire, value


def encode_tag(field: int, wire: int) -> bytes:
    return write_varint((field << 3) | wire)


def encode_varint_field(field: int, value: int) -> bytes:
    return encode_tag(field, 0) + write_varint(int(value))


def encode_bytes_field(field: int, value: bytes | str) -> bytes:
    if isinstance(value, str):
        value = value.encode("utf-8")
    return encode_tag(field, 2) + write_varint(len(value)) + value


def encode_fixed32(field: int, value: int) -> bytes:
    return encode_tag(field, 5) + struct.pack("<I", value)
