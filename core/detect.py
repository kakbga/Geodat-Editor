"""File-type detection and content validation.

The rules follow the brief: magic bytes decide binary formats, and text/YAML
files are accepted only when the first lines actually look like rules.
"""
from __future__ import annotations

import ipaddress
import os

from . import geodat, model, mrs, textfmt

MAX_UPLOAD = 200 * 1024 * 1024
LARGE_FILE = 30 * 1024 * 1024


class ValidationError(ValueError):
    def __init__(self, message: str, detail: str = ""):
        super().__init__(message)
        self.message = message
        self.detail = detail


def extension_of(name: str) -> str:
    return os.path.splitext(name or "")[1].lower()


def guess_format(data: bytes, name: str) -> str:
    ext = extension_of(name)
    if ext == ".mrs" or mrs.looks_like_mrs(data):
        return "mrs"
    body = data
    if data[:2] == geodat.GZIP_MAGIC:
        try:
            body, _ = geodat.maybe_gunzip(data)
        except geodat.DatError:
            body = data
    if body[:4] == mrs.MAGIC or mrs.looks_like_mrs(body):
        return "mrs"
    if ext in (".yaml", ".yml"):
        return "yaml"
    if ext == ".dat":
        return "dat"
    if ext in (".txt", ".list", ".conf"):
        return "txt"
    # no useful extension: judge by content
    if _looks_protobuf(body):
        return "dat"
    return "txt"


def _looks_protobuf(data: bytes) -> bool:
    """A protobuf top-level message starts with tag 0x0a (field 1, wire 2)."""
    if len(data) < 4 or data[0] != 0x0A:
        return False
    try:
        from .protobuf import read_varint
        length, pos = read_varint(data, 1)
        return 0 < length <= len(data) - pos
    except Exception:
        return False


def validate_text(data: bytes, name: str, as_yaml: bool = False) -> dict:
    try:
        parsed = textfmt.parse_yaml(data, name) if as_yaml else textfmt.parse_text(data, name)
    except textfmt.TextError as exc:
        raise ValidationError("文件内容校验失败", str(exc)) from exc
    sample_count = sum(len(cat["entries"]) for cat in parsed["categories"])
    warnings = list(parsed.get("warnings") or [])
    if not sample_count:
        warnings.append("文件为空")
    return {
        "format": "yaml" if as_yaml else "txt",
        "kind": parsed["kind"],
        "categories": parsed["categories"],
        "warnings": warnings,
    }


def _plausible_geosite(categories: list[dict]) -> bool:
    """geosite values are printable domain/regexp text; binary CIDR bytes are not."""
    checked = 0
    for cat in categories[:40]:
        for entry in cat["entries"][:40]:
            value = entry.get("value") or ""
            if not value or "\ufffd" in value:
                return False
            for char in value:
                if ord(char) < 32 or ord(char) == 127:
                    return False
            checked += 1
            if checked >= 200:
                return True
    return checked > 0


def _plausible_geoip(categories: list[dict]) -> bool:
    checked = 0
    for cat in categories[:40]:
        for entry in cat["entries"][:40]:
            try:
                ipaddress.ip_network(entry.get("value") or "", strict=False)
            except ValueError:
                return False
            checked += 1
            if checked >= 200:
                return True
    return checked > 0


def validate_dat(data: bytes) -> dict:
    """Pick the right reader by *validating* both results.

    A geosite reader happily "parses" a GeoIPList (both start with field 1), so a
    naive try-in-order approach turns geoip.dat into categories full of binary
    domain names.  Each candidate is therefore checked for plausible content.
    """
    body, gzipped = geodat.maybe_gunzip(data)
    errors = []
    candidates = []
    for reader, kind, plausible in (
        (geodat.read_geosite, "geosite", _plausible_geosite),
        (geodat.read_geoip, "geoip", _plausible_geoip),
    ):
        try:
            categories = reader(body)
        except Exception as exc:  # noqa: BLE001 - both readers report a reason
            errors.append(f"{kind}: {exc}")
            continue
        if not categories:
            errors.append(f"{kind}: 没有分类")
            continue
        if not plausible(categories):
            errors.append(f"{kind}: 内容不像 {kind}")
            continue
        candidates.append({
            "format": "dat",
            "kind": kind,
            "categories": categories,
            "gzipped": gzipped,
            "warnings": [],
        })

    if not candidates:
        raise ValidationError("不是有效的 .dat 文件", "；".join(errors))
    if len(candidates) == 1:
        return candidates[0]
    # both plausible (rare): prefer the one with more rules
    candidates.sort(key=lambda item: sum(len(c["entries"]) for c in item["categories"]), reverse=True)
    return candidates[0]


def validate_mrs(data: bytes) -> dict:
    try:
        parsed = mrs.read_mrs(data)
    except mrs.MrsError as exc:
        raise ValidationError("不是有效的 .mrs 文件", str(exc)) from exc
    kind = "domain-set" if parsed["behavior"] == "domain" else "ipcidr-set"
    return {
        "format": "mrs",
        "kind": kind,
        "behavior": parsed["behavior"],
        "categories": [{"name": "ruleset", "entries": parsed["entries"]}],
        "warnings": [],
    }


def load_any(data: bytes, name: str) -> dict:
    if len(data) == 0:
        raise ValidationError("文件为空")
    if len(data) > MAX_UPLOAD:
        raise ValidationError("文件过大", f"上限 {MAX_UPLOAD // (1024 * 1024)} MB")
    fmt = guess_format(data, name)
    if fmt == "dat":
        result = validate_dat(data)
    elif fmt == "mrs":
        result = validate_mrs(data)
    else:
        result = validate_text(data, name, as_yaml=(fmt == "yaml"))
    result["format"] = fmt
    result["name"] = os.path.basename(name or ("rules." + fmt))
    result["bytes"] = len(data)
    return result


def validate_entries_sample(entries: list[dict]) -> list[str]:
    """Cheap sanity check used by the UI before uploading a text paste."""
    problems = []
    for entry in entries[:50]:
        try:
            model.normalize_entry(entry)
        except ValueError as exc:
            problems.append(str(exc))
    return problems
