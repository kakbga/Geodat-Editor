"""Batch round-trip checker for RuleForge.

For every sample file it converts through every export format the file
supports, re-opens the exported bytes, and compares the rule sets.  Lossy
formats are those whose exporter reports skipped rules; anything else that
differs is a bug.

usage:
    python tools/roundtrip.py <file-or-dir> [...] [--json report.json]
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, os.path.join(ROOT, "vendor"))
sys.path.insert(0, ROOT)

from core import clients, detect, doc as docmod, model, mrs as mrsmod  # noqa: E402

EXTENSIONS = (".dat", ".mrs", ".list", ".txt", ".yaml", ".yml", ".conf")

# formats where the policy column is part of the output
KEEPS_POLICY = {("qx", "list")}  # Surge/Mihomo providers drop the policy on purpose
# MRS IP sets merge adjacent CIDRs into ranges, so compare ranges instead of lines
RANGE_FORMATS = {("mihomo", "mrs-ipcidr"), ("v2ray", "geoip")}


def collect(paths: list[str]) -> list[str]:
    found: list[str] = []
    for path in paths:
        if os.path.isdir(path):
            for name in sorted(os.listdir(path)):
                if name.lower().endswith(EXTENSIONS):
                    found.append(os.path.join(path, name))
        elif os.path.isfile(path):
            found.append(path)
    return found


# geosite .dat has no wildcard type, so a wildcard / subdomain-only pattern is
# written as the equivalent regexp; recognise it when reading back
SUBDOMAIN_REGEX_RE = re.compile(r"^\^\(\?:\[\^\.\]\+\\\.\)\+(.+)\$$")
_LITERAL_LABEL_RE = re.compile(r"(?:[A-Za-z0-9_\-]|\\.)+")


def _literal_labels(text: str) -> list[str] | None:
    labels = []
    for piece in text.split(r"\."):
        if not _LITERAL_LABEL_RE.fullmatch(piece):
            return None
        literal = re.sub(r"\\(.)", r"\1", piece)
        if not re.fullmatch(r"[A-Za-z0-9_\-]+", literal):
            return None
        labels.append(literal)
    return labels


def _label_wildcard_from_regex(value: str) -> str | None:
    if not (value.startswith("^") and value.endswith("$")):
        return None
    pieces = value[1:-1].split(r"\.")
    labels, saw_star = [], False
    for piece in pieces:
        if piece == "[^.]+":
            labels.append("*")
            saw_star = True
            continue
        decoded = _literal_labels(piece)
        if not decoded:
            return None
        labels.extend(decoded)
    if not saw_star:
        return None
    return ".".join(labels)


def _glob_from_regex(value: str) -> str | None:
    """Decode the regexp RuleForge emits for a DOMAIN-WILDCARD glob."""
    if not (value.startswith("^") and value.endswith("$")):
        return None
    body = value[1:-1]
    out, i = [], 0
    while i < len(body):
        ch = body[i]
        if body.startswith(".*", i):
            out.append("*")
            i += 2
        elif ch == ".":
            out.append("?")
            i += 1
        elif ch == "\\":
            if i + 1 >= len(body):
                return None
            out.append(body[i + 1])
            i += 2
        elif ch in "[](){}|+^$?*":
            return None
        else:
            out.append(ch)
            i += 1
    glob = "".join(out)
    if "*" not in glob and "?" not in glob:
        return None
    return glob


def _subdomain_from_regex(value: str) -> str | None:
    match = SUBDOMAIN_REGEX_RE.match(value)
    if not match:
        return None
    labels = _literal_labels(match.group(1))
    return ".".join(labels) if labels else None


def _canonical_wildcard(value: str) -> tuple:
    """Canonical identity for a DOMAIN-WILDCARD glob."""
    as_set = model.wildcard_as_domain_set(value)
    if as_set is not None:
        if as_set.startswith("."):
            return ("subdomain", as_set[1:])
        return ("full", as_set)
    return ("glob", value)


def canonical(entry: dict) -> tuple:
    r"""Semantic identity across dialects.

    mihomo domain-set patterns: `+.x` = suffix match, `*.x` = wildcard,
    a bare value = exact match.  A wildcard stored in geosite .dat comes back
    as the regexp `^[^.]+\.x$`, which means the same thing.
    """
    etype = entry.get("type")
    value = (entry.get("value") or "").lower()
    if etype == "pattern":
        if value.startswith("+."):
            return ("domain", value[2:])
        if value.startswith("."):
            return ("subdomain", value[1:])
        if model.pattern_has_wildcard(value):
            return ("label", value)
        return ("full", value)
    if etype == "rule":
        # Surge writes MATCH as FINAL; the meaning is identical
        head, sep, rest = value.partition(",")
        if head.strip() == "match":
            value = "final" + sep + rest
        return ("rule", value)
    if etype == "domain2":
        # alias of the suffix type
        return ("domain", value)
    if etype == "dotless":
        # written as the regexp ^value$ (a hostname without dots)
        return ("regexp", "^" + value + "$")
    if etype == "wildcard":
        return _canonical_wildcard(value)
    if etype == "regexp":
        label = _label_wildcard_from_regex(value)
        if label is not None:
            return ("label", label)
        subdomain = _subdomain_from_regex(value)
        if subdomain is not None:
            return ("subdomain", subdomain)
        glob = _glob_from_regex(value)
        if glob is not None:
            return _canonical_wildcard(glob)
    return (etype, value)


def entries_of(doc: dict, keep_policy: bool) -> Counter:
    counter: Counter = Counter()
    for cat in doc["categories"]:
        for entry in cat["entries"]:
            key = canonical(entry)
            if keep_policy:
                key = key + ((entry.get("policy") or "").upper(),)
            counter[key] += 1
    return counter


def check_file(path: str) -> dict:
    name = os.path.basename(path)
    blob = open(path, "rb").read()
    loaded = detect.load_any(blob, name)
    doc = docmod.from_loaded(loaded)
    available = set(doc.summary()["export_formats"])

    results = []
    for spec in clients.CLIENTS:
        for fmt in spec["formats"]:
            key = fmt["key"]
            client = spec["key"]
            keep_policy = (client, key) in KEEPS_POLICY
            try:
                exported = doc.export_for_client(client, key)
            except Exception as exc:  # noqa: BLE001
                message = str(exc)
                status = "SKIP" if any(marker in message for marker in
                                       ("不支持", "没有可导出", "没有可写入")) else "ERROR"
                results.append({"client": client, "format": key, "status": status,
                                "detail": message[:120]})
                continue

            if not exported["bytes"]:
                # a text exporter may legitimately write nothing when every
                # rule was skipped (e.g. TXT value list for a domain pattern set)
                total_in = sum(len(cat["entries"]) for cat in doc.categories)
                if total_in == 0:
                    status = "OK"
                elif exported["warnings"]:
                    status = "LOSSY"
                else:
                    status = "BUG"
                results.append({
                    "client": client, "format": key, "status": status,
                    "in": total_in, "out": 0, "missing": total_in, "extra": 0,
                    "warnings": exported["warnings"][:3], "sample_missing": [],
                })
                continue

            if (client, key) in RANGE_FORMATS:
                try:
                    back = detect.load_any(exported["bytes"], exported["filename"])
                    wanted_ranges = mrsmod._ranges_from_cidrs(
                        [e for cat in doc.categories for e in cat["entries"]
                         if e.get("type") == "cidr"])
                    got_ranges = mrsmod._ranges_from_cidrs(
                        [e for cat in back["categories"] for e in cat["entries"]
                         if e.get("type") == "cidr"])
                    if wanted_ranges == got_ranges:
                        status = "OK"
                    elif exported["warnings"]:
                        status = "LOSSY"
                    else:
                        status = "BUG"
                    results.append({
                        "client": client, "format": key, "status": status,
                        "in": sum(1 for cat in doc.categories for e in cat["entries"]
                                  if e.get("type") == "cidr"),
                        "out": len(got_ranges),
                        "missing": 0, "extra": 0, "warnings": exported["warnings"][:3],
                        "sample_missing": [],
                    })
                    continue
                except Exception as exc:  # noqa: BLE001
                    results.append({"client": client, "format": key, "status": "ERROR",
                                    "detail": f"range compare failed: {exc}"[:120]})
                    continue

            wanted = entries_of({"categories": doc.categories}, keep_policy)
            try:
                back = detect.load_any(exported["bytes"], exported["filename"])
            except Exception as exc:  # noqa: BLE001
                results.append({"client": client, "format": key, "status": "ERROR",
                                "detail": f"re-open failed: {exc}"[:120]})
                continue
            got = entries_of(back, keep_policy)

            missing = wanted - got
            extra = got - wanted
            if not missing and not extra:
                status = "OK"
            elif exported["warnings"]:
                status = "LOSSY"
            else:
                status = "BUG"

            results.append({
                "client": client,
                "format": key,
                "status": status,
                "in": sum(wanted.values()),
                "out": sum(got.values()),
                "missing": sum(missing.values()),
                "extra": sum(extra.values()),
                "warnings": exported["warnings"][:3],
                "sample_missing": [f"{t}:{v}" for (t, v, *_) in list(missing)[:3]],
            })
    return {"file": path, "name": name, "kind": doc.kind, "entries": len(doc.entries_all_page("", 0, 1)["items"]),
            "total": doc.summary()["stats"]["entries"], "results": results}


def main() -> int:
    parser = argparse.ArgumentParser(description="RuleForge round-trip checker")
    parser.add_argument("paths", nargs="+", help="files or directories to check")
    parser.add_argument("--json", help="write the full report to this file")
    parser.add_argument("--quiet", action="store_true", help="only print problems")
    args = parser.parse_args()

    files = collect(args.paths)
    if not files:
        print("no input files matched")
        return 2

    report = []
    bugs = 0
    for path in files:
        try:
            result = check_file(path)
        except Exception as exc:  # noqa: BLE001
            print(f"[ERROR] {os.path.basename(path)}: {exc}")
            bugs += 1
            continue
        report.append(result)
        print(f"\n== {result['name']}  ({result['kind']}, {result['total']} rules)")
        for item in result["results"]:
            if item["status"] == "ERROR":
                bugs += 1
                print(f"   ERROR  {item['client']}/{item['format']}: {item.get('detail','')}")
                continue
            if item["status"] == "BUG":
                bugs += 1
            if item["status"] == "SKIP":
                if not args.quiet:
                    print(f"   skip {item['client']}/{item['format']:<16} {item.get('detail','')}")
                continue
            if args.quiet and item["status"] in ("OK", "LOSSY"):
                continue
            mark = {"OK": "ok  ", "LOSSY": "loss", "BUG": "BUG "}[item["status"]]
            detail = f"{item['in']} -> {item['out']}"
            if item["status"] != "OK":
                detail += f"  missing {item['missing']}, extra {item['extra']}"
                if item.get("sample_missing"):
                    detail += "  e.g. " + ", ".join(item["sample_missing"])
            print(f"   {mark} {item['client']}/{item['format']:<16} {detail}")
            for warning in item.get("warnings") or []:
                print(f"        note: {warning}")

    if args.json:
        with open(args.json, "w", encoding="utf-8") as fh:
            json.dump(report, fh, ensure_ascii=False, indent=2)
        print(f"\nreport written to {args.json}")

    print(f"\n{len(report)} file(s) checked, {bugs} problem(s)")
    return 1 if bugs else 0


if __name__ == "__main__":
    raise SystemExit(main())
