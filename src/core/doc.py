"""In-memory document model with searching, editing and export."""
from __future__ import annotations

import base64
import os
import re

from . import clients, geodat, model, mrs, textfmt


class DocError(ValueError):
    pass


FORMAT_LABELS = {
    "dat": "V2Ray .dat",
    "mrs": "Mihomo .mrs",
    "txt": "纯文本 .txt",
    "yaml": "YAML .yaml",
}

EXPORT_MATRIX = {
    "geosite": ["dat", "mrs", "txt", "list", "yaml"],
    "geoip": ["dat", "mrs", "txt", "list", "yaml"],
    "domain-set": ["mrs", "dat", "txt", "list", "yaml"],
    "ipcidr-set": ["mrs", "dat", "txt", "list", "yaml"],
    "rules": ["txt", "list", "yaml", "dat", "mrs"],
}


def paste_mode_for(kind: str, entries: list[dict], fmt: str) -> str:
    if kind == "rules":
        return "rule"
    if kind in ("ipcidr-set", "geoip"):
        return "cidr"
    if kind == "domain-set":
        return "pattern"
    if entries:
        types = {e.get("type") for e in entries}
        if types == {"pattern"}:
            return "pattern"
        if types <= {"cidr"}:
            return "cidr"
    if kind == "geosite":
        return "geosite"
    if fmt == "mrs":
        return "pattern"
    return "domain"


class Document:
    def __init__(self, name: str, kind: str, fmt: str, categories: list[dict],
                 behavior: str | None = None, path: str | None = None,
                 warnings: list[str] | None = None):
        self.name = name
        self.kind = kind
        self.format = fmt
        self.behavior = behavior
        self.path = path
        self.categories: list[dict] = categories
        self.warnings = warnings or []
        self.dirty = False
        self.paste_mode = paste_mode_for(kind, categories[0]["entries"] if categories else [], fmt)
        self._reindex()

    # ------------------------------------------------------------------ indexes

    def _reindex(self) -> None:
        self._keys = [set(model.entry_key(e) for e in cat["entries"]) for cat in self.categories]
        self._lower = [[(e.get("value") or "").lower() for e in cat["entries"]] for cat in self.categories]

    def _touch(self) -> None:
        self.dirty = True

    def _cat(self, index: int) -> dict:
        if index < 0 or index >= len(self.categories):
            raise DocError("分类不存在")
        return self.categories[index]

    # ------------------------------------------------------------------- public

    def total_entries(self) -> int:
        return sum(len(cat["entries"]) for cat in self.categories)

    def summary(self) -> dict:
        return {
            "name": self.name,
            "kind": self.kind,
            "format": self.format,
            "behavior": self.behavior,
            "path": self.path,
            "dirty": self.dirty,
            "paste_mode": self.paste_mode,
            "warnings": self.warnings,
            "stats": {"categories": len(self.categories), "entries": self.total_entries()},
            "export_formats": EXPORT_MATRIX.get(self.kind, ["txt", "yaml"]),
        }

    def category_list(self, query: str = "") -> list[dict]:
        """List categories; the query filters NAMES only (exact matches first)."""
        needle = (query or "").strip().lower()
        exact_hits: list[dict] = []
        partial_hits: list[dict] = []
        for index, cat in enumerate(self.categories):
            name = cat["name"]
            count = len(cat["entries"])
            exact = False
            if needle:
                low = name.lower()
                if needle not in low:
                    continue
                exact = low == needle
            item = {"index": index, "name": name, "count": count, "matched": count}
            if cat.get("reverse"):
                item["reverse"] = True
            if exact:
                item["exact"] = True
                exact_hits.append(item)
            else:
                partial_hits.append(item)
        return exact_hits + partial_hits

    def entries_all_page(self, query: str = "", offset: int = 0, limit: int = 50) -> dict:
        """Flat view across every category, for the "全部分类" browser."""
        needle = (query or "").strip().lower()
        limit = max(1, min(limit, 2000))

        if not needle:
            counts = [len(cat["entries"]) for cat in self.categories]
            total = sum(counts)
            offset = max(0, min(offset, total))
            items = []
            remaining_skip = offset
            for cat_index, cat in enumerate(self.categories):
                count = counts[cat_index]
                if remaining_skip >= count:
                    remaining_skip -= count
                    continue
                start = remaining_skip
                remaining_skip = 0
                for idx in range(start, min(count, start + limit - len(items))):
                    items.append(self._flat_item(cat_index, cat, idx))
                    if len(items) >= limit:
                        break
                if len(items) >= limit:
                    break
            return {"total": total, "offset": offset, "limit": limit, "items": items,
                    "scope": "all"}

        # with a search term we have to walk every category
        matches = []
        for cat_index, cat in enumerate(self.categories):
            for idx, value in enumerate(self._lower[cat_index]):
                if needle in value:
                    matches.append((cat_index, idx))
        total = len(matches)
        offset = max(0, min(offset, total))
        window = matches[offset:offset + limit]
        items = [self._flat_item(cat_index, self.categories[cat_index], idx)
                 for cat_index, idx in window]
        return {"total": total, "offset": offset, "limit": limit, "items": items,
                "scope": "all"}

    def _flat_item(self, cat_index: int, cat: dict, idx: int) -> dict:
        entry = cat["entries"][idx]
        item = {
            "index": idx,
            "cat": cat_index,
            "catName": cat["name"],
            "type": entry.get("type", ""),
            "value": entry.get("value", ""),
        }
        if entry.get("attrs"):
            item["attrs"] = entry["attrs"]
        if entry.get("policy"):
            item["policy"] = entry["policy"]
        if entry.get("options"):
            item["options"] = entry["options"]
        return item

    def entries_page(self, cat_index: int, query: str = "", offset: int = 0, limit: int = 50) -> dict:
        cat = self._cat(cat_index)
        entries = cat["entries"]
        needle = (query or "").strip().lower()
        if needle:
            indices = [i for i, value in enumerate(self._lower[cat_index]) if needle in value]
        else:
            indices = list(range(len(entries)))
        total = len(indices)
        offset = max(0, min(offset, total))
        limit = max(1, min(limit, 2000))
        window = indices[offset:offset + limit]
        items = []
        for idx in window:
            entry = entries[idx]
            item = {"index": idx, "type": entry.get("type", ""), "value": entry.get("value", "")}
            if entry.get("attrs"):
                item["attrs"] = entry["attrs"]
            if entry.get("policy"):
                item["policy"] = entry["policy"]
            if entry.get("options"):
                item["options"] = entry["options"]
            if entry.get("token"):
                item["token"] = entry["token"]
            items.append(item)
        return {"total": total, "offset": offset, "limit": limit, "items": items,
                "category": {"index": cat_index, "name": cat["name"], "count": len(entries)}}

    # --------------------------------------------------------------- categories

    def rename_category(self, cat_index: int, name: str) -> dict:
        name = (name or "").strip()
        if not name:
            raise DocError("分类名不能为空")
        cat = self._cat(cat_index)
        if any(i != cat_index and c["name"] == name for i, c in enumerate(self.categories)):
            raise DocError(f"分类 {name} 已存在")
        cat["name"] = name
        self._touch()
        return {"index": cat_index, "name": name}

    def add_category(self, name: str) -> dict:
        name = (name or "").strip()
        if not name:
            raise DocError("分类名不能为空")
        if any(c["name"] == name for c in self.categories):
            raise DocError(f"分类 {name} 已存在")
        self.categories.append({"name": name, "entries": []})
        self._reindex()
        self._touch()
        return {"index": len(self.categories) - 1, "name": name, "count": 0}

    def delete_category(self, cat_index: int) -> dict:
        self._cat(cat_index)
        removed = self.categories.pop(cat_index)
        self._reindex()
        self._touch()
        return {"removed": removed["name"], "count": len(removed["entries"])}

    # ------------------------------------------------------------------ bulk

    def delete_all(self, cat_index: int, query: str = "") -> dict:
        """Delete every rule in the category (or every rule matching the query)."""
        cat = self._cat(cat_index)
        needle = (query or "").strip().lower()
        before = len(cat["entries"])
        if not needle:
            cat["entries"] = []
        else:
            cat["entries"] = [e for e, low in zip(cat["entries"], self._lower[cat_index])
                              if needle not in low]
        self._reindex()
        self._touch()
        return {"removed": before - len(cat["entries"]), "remaining": len(cat["entries"])}

    # ------------------------------------------------------------------ entries

    def update_entry(self, cat_index: int, index: int, payload: dict) -> dict:
        cat = self._cat(cat_index)
        if index < 0 or index >= len(cat["entries"]):
            raise DocError("规则不存在")
        entry = model.normalize_entry(payload)
        key = model.entry_key(entry)
        if key in self._keys[cat_index] and model.entry_key(cat["entries"][index]) != key:
            raise DocError("该规则已存在")
        cat["entries"][index] = entry
        self._reindex()
        self._touch()
        return {"index": index, "entry": entry}

    def add_entry(self, cat_index: int, payload: dict, position: int | None = None) -> dict:
        cat = self._cat(cat_index)
        entry = model.normalize_entry(payload)
        if model.entry_key(entry) in self._keys[cat_index]:
            raise DocError("该规则已存在")
        if position is None or position < 0 or position > len(cat["entries"]):
            position = len(cat["entries"])
        cat["entries"].insert(position, entry)
        self._reindex()
        self._touch()
        return {"index": position, "entry": entry}

    def delete_entries(self, cat_index: int, indices: list[int]) -> dict:
        cat = self._cat(cat_index)
        targets = sorted({int(i) for i in indices}, reverse=True)
        removed = 0
        for idx in targets:
            if 0 <= idx < len(cat["entries"]):
                del cat["entries"][idx]
                removed += 1
        self._reindex()
        self._touch()
        return {"removed": removed, "remaining": len(cat["entries"])}

    def set_category_reverse(self, cat_index: int, reverse: bool) -> dict:
        cat = self._cat(cat_index)
        if reverse:
            cat["reverse"] = True
        else:
            cat.pop("reverse", None)
        self._touch()
        return {"index": cat_index, "reverse": bool(reverse)}

    # ------------------------------------------------------------- paste helpers

    # the line normalisation lives in textfmt so file parsing and pasting agree
    _YAML_HEADER_RE = textfmt._YAML_HEADER_RE
    _SECTION_RE = textfmt._SECTION_RE
    _strip_yaml_wrappers = staticmethod(textfmt.strip_yaml_wrappers)
    _strip_inline_comment = staticmethod(textfmt.strip_inline_comment)

    def _bare_entry(self, line: str) -> dict:
        """Classify a bare value using the document's own dialect."""
        from .textfmt import _geosite_entry, looks_like_regex

        mode = self.paste_mode
        token = line.split()[0]
        if mode == "cidr" or model.is_ipish(token):
            return model.normalize_entry({"type": "cidr", "value": token})
        if mode == "geosite":
            return model.normalize_entry(_geosite_entry(line))
        low = token.lower()
        if mode == "pattern":
            return model.normalize_entry({"type": "pattern", "value": token})
        if low.startswith("+."):
            return model.normalize_entry({"type": "pattern", "value": token})
        if low.startswith("*."):
            return model.normalize_entry({"type": "wildcard", "value": token})
        if low.startswith(".") and len(low) > 1:
            return model.normalize_entry({"type": "pattern", "value": token})
        if looks_like_regex(token):
            return model.normalize_entry({"type": "regexp", "value": token})
        return model.normalize_entry({"type": "domain", "value": token})

    def _parse_paste_line(self, line: str, forced_type: str | None = None,
                          preset: str | None = None) -> dict | None:
        """One pasted line -> entry.

        Order: explicit type (if the user picked one) -> Clash/QX token or
        geosite prefix -> bare value parsed with the document's own type.
        """
        line = self._strip_inline_comment(line)
        if not line or line.startswith("#") or line.startswith("//"):
            return None
        line = self._strip_yaml_wrappers(line)
        if not line:
            return None
        # a pasted YAML block starts with `payload:` / `rules:` - not a rule
        if self._YAML_HEADER_RE.match(line):
            return None
        # `[Rule]` / `[Host]` section headers from a .conf file
        if self._SECTION_RE.match(line):
            return None

        if preset:
            return self._parse_preset_line(line, preset)

        if forced_type:
            value, attrs = line, []
            if forced_type not in ("rule", "logic"):
                # a full rule line keeps only its value column; a bare value
                # (including a regex that contains commas) is used as-is
                parsed = model.parse_clash_rule(line)
                if parsed.get("type") != "rule":
                    value = parsed.get("value", line)
                    attrs = parsed.get("attrs") or []
            entry = {"type": forced_type, "value": value}
            if attrs:
                entry["attrs"] = attrs
            return model.normalize_entry(entry)

        entry = model.parse_clash_rule(line)
        if entry.get("type") != "rule" or "," in line:
            return entry

        # a bare token: keep the document's native interpretation
        return self._bare_entry(line)

    def _parse_preset_line(self, line: str, preset: str) -> dict | None:
        """Parse one line as a specific client dialect (the formats we export)."""
        from .textfmt import _geosite_entry

        kind = self.PASTE_PRESETS.get(preset, "clash")

        # YAML payload lines arrive as `- "DOMAIN-SUFFIX,x"`: normalise them first
        line = self._strip_yaml_wrappers(line)
        if not line:
            return None

        # ip / plain-value presets take the first column only
        if kind == "cidr":
            token = line.split(",")[0].strip()
            if not token:
                return None
            if not model.is_ipish(token):
                raise ValueError(f"不是 IP 或 CIDR: {token[:60]}")
            return model.normalize_entry({"type": "cidr", "value": token})

        if kind == "values":
            token = line.split(",")[0].strip()
            if not token:
                return None
            if model.is_ipish(token):
                return model.normalize_entry({"type": "cidr", "value": token})
            return model.normalize_entry({"type": "domain", "value": token})

        # geosite-prefixed text (domain: / full: / cidr: / ...)
        if kind == "geosite":
            return model.normalize_entry(_geosite_entry(line))

        # mihomo domain rule-provider values: +.x / .x / *.x / bare domain
        if kind == "domain-set":
            return textfmt.parse_mihomo_domain_line(line)

        # clash / qx / surge (and the YAML/text exports) share one token grammar

        entry = model.parse_clash_rule(line)
        if entry.get("type") == "rule" and "," in line:
            # MATCH / FINAL are real rules that must be kept as-is; anything else
            # with an unknown token is a paste error worth reporting
            if model.rule_kind_of(line) not in ("MATCH", "FINAL"):
                raise ValueError(f"无法识别的规则行: {line[:60]}")
        return entry

    def paste(self, cat_index: int, text: str, forced_type: str | None = None,
              preset: str | None = None) -> dict:
        cat = self._cat(cat_index)
        raw_lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
        added, duplicates, invalid = 0, 0, []
        for line in raw_lines:
            if not line.strip():
                continue
            try:
                entry = self._parse_paste_line(line, forced_type, preset)
            except (ValueError, IndexError) as exc:
                # keep parsing: a long bad block must not swallow the good lines
                if len(invalid) < 20:
                    invalid.append({"line": line.strip()[:120], "reason": str(exc)})
                continue
            if entry is None:
                continue
            key = model.entry_key(entry)
            if key in self._keys[cat_index]:
                duplicates += 1
                continue
            cat["entries"].append(entry)
            self._keys[cat_index].add(key)
            self._lower[cat_index].append(entry.get("value", "").lower())
            added += 1
        if added:
            self._touch()
        return {"added": added, "duplicates": duplicates, "invalid": invalid,
                "total": len(cat["entries"])}

    # -------------------------------------------------------------------- copy

    # client:format -> parser used by "批量粘贴" (only text formats make sense)
    PASTE_PRESETS = {
        "mihomo:yaml-classical": "clash",
        "mihomo:yaml-rules": "clash",
        "mihomo:yaml-domain": "domain-set",
        "mihomo:yaml-ipcidr": "cidr",
        "mihomo:domain-text": "domain-set",
        "mihomo:mrs-text": "clash",
        "v2ray:geosite-text": "geosite",
        "v2ray:geoip-text": "cidr",
        "qx:list": "clash",
        "surge:list": "clash",
        "surge:conf": "clash",
        "txt:rules": "clash",
        "txt:list": "clash",
        "txt:domains": "values",
        "clash": "clash",
        "qx": "clash",
        "surge": "clash",
        "yaml": "clash",
        "geosite": "geosite",
        "values": "values",
        "cidr": "cidr",
    }

    COPY_LIMIT = 500000

    def copy_text(self, cat_index=None, indices=None, query: str = "",
                  mode: str = "values", limit: int = COPY_LIMIT) -> dict:
        """Collect the selected entries as plain values or as Clash rule lines."""
        entries: list[dict] = []
        if indices is not None:
            if cat_index is None:
                raise DocError("请选择分类")
            cat = self._cat(int(cat_index))
            for index in indices:
                index = int(index)
                if 0 <= index < len(cat["entries"]):
                    entries.append(cat["entries"][index])
        else:
            cats = [self._cat(int(cat_index))] if cat_index is not None else self.categories
            needle = (query or "").strip().lower()
            for cat in cats:
                for entry in cat["entries"]:
                    if needle and needle not in entry.get("value", "").lower():
                        continue
                    entries.append(entry)

        total = len(entries)
        limit = max(1, int(limit))
        truncated = total > limit
        entries = entries[:limit]

        if mode == "rules":
            lines = [model.clash_rule_for(entry) for entry in entries]
            lines = [line for line in lines if line]
        else:
            lines = [entry.get("value", "") for entry in entries]

        return {
            "text": "\n".join(lines),
            "count": len(lines),
            "total": total,
            "truncated": truncated,
            "mode": mode,
        }

    # ------------------------------------------------------------------- export

    def export(self, fmt: str, cat_index: int | None = None,
               cats: list[int] | None = None) -> dict:
        fmt = (fmt or "").lower().lstrip(".")
        if fmt not in EXPORT_MATRIX.get(self.kind, ["txt", "list", "yaml"]):
            raise DocError(f"当前文件不支持导出为 {fmt}")

        categories = self.categories
        if cats:
            categories = [self._cat(int(index)) for index in cats]
        elif cat_index is not None:
            categories = [self._cat(cat_index)]
        doc_view = {"kind": self.kind, "categories": categories, "name": self.name}
        entries = [e for c in categories for e in c["entries"]]
        warnings: list[str] = []
        target_kind = None

        def filtered(predicate) -> list[dict]:
            out = []
            for cat in categories:
                items = [e for e in cat["entries"] if predicate(e)]
                if items:
                    out.append({"name": cat["name"], "entries": items})
            return out

        def skipped_warning(target: str) -> None:
            skipped = [e for e in entries if not model.is_geo_type(e.get("type", ""))]
            if not skipped:
                return
            counts: dict[str, int] = {}
            for entry in skipped:
                label = model.label_of(entry.get("type", ""))
                counts[label] = counts.get(label, 0) + 1
            names = ", ".join(f"{k}×{v}" for k, v in
                              sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])))
            warnings.append(f"{target} 无法表示 {len(skipped)} 条规则，已跳过：{names}")

        if fmt == "dat":
            kept = filtered(lambda e: model.is_geo_type(e.get("type", "")))
            if not kept:
                raise DocError("没有可写入 DAT 的域名/IP 规则（当前只有 GEOSITE/GEOIP/RULE-SET 等引用）")
            skipped_warning("DAT")
            only_cidr = all(e.get("type") == "cidr" for c in kept for e in c["entries"])
            if only_cidr and (self.kind in ("geoip", "ipcidr-set")
                              or not any(e.get("type") != "cidr" for e in entries)):
                target_kind = "geoip"
                payload = geodat.write_geoip(kept)
            else:
                target_kind = "geosite"
                payload = geodat.write_geosite(kept)
        elif fmt == "mrs":
            cidr_entries = [e for e in entries if e.get("type") == "cidr"]
            domain_good = []
            skipped_domain = []
            for entry in entries:
                if entry.get("type") == "cidr":
                    continue
                if model.domain_set_entry_value(entry) is None:
                    skipped_domain.append(entry)
                else:
                    domain_good.append(entry)
            if not domain_good and not cidr_entries:
                raise DocError("没有可写入 MRS 的域名/IP 规则（keyword、regexp、引用规则无法表达）")
            if skipped_domain:
                counts = {}
                for entry in skipped_domain:
                    label = model.label_of(entry.get("type", ""))
                    counts[label] = counts.get(label, 0) + 1
                names = ", ".join(f"{k}×{v}" for k, v in
                                  sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])))
                warnings.append(f"MRS 无法保存 {len(skipped_domain)} 条规则，已跳过：{names}")
            if domain_good:
                exact_hosts, suffix_hosts = set(), set()
                for entry in domain_good:
                    etype = entry.get("type")
                    value = entry.get("value", "")
                    if etype == "full":
                        exact_hosts.add(value.lower())
                    elif etype == "pattern":
                        if value.startswith(("+.", ".")):
                            suffix_hosts.add(value.lstrip("+.").lower())
                        elif not value.startswith("*."):
                            exact_hosts.add(value.lower())
                merged = sorted(exact_hosts & suffix_hosts)
                if merged:
                    sample = ", ".join(merged[:3]) + ("…" if len(merged) > 3 else "")
                    warnings.append(
                        f"MRS 后缀规则已包含同名域名：{len(merged)} 条精确匹配并入后缀（{sample}）")
                dotless = sum(1 for entry in domain_good if entry.get("type") == "dotless")
                if dotless:
                    warnings.append(f"DOTLESS 在 MRS 域名集中按精确域名写出（{dotless} 条）")
                payload = mrs.write_mrs("domain", domain_good)
            else:
                payload = mrs.write_mrs("ipcidr", cidr_entries)
        elif fmt == "list":
            if any(e.get("attrs") for e in entries):
                count = sum(1 for e in entries if e.get("attrs"))
                warnings.append(f".list 用 Clash 规则行表示，{count} 条的 @属性会丢失")
            payload = textfmt.export_list(doc_view, warnings).encode("utf-8")
        elif fmt == "txt":
            style = {"geosite": "geosite", "rules": "clash", "ipcidr-set": "cidr"}.get(self.kind)
            text = textfmt.export_text(doc_view, style=style, warnings=warnings)
            payload = text.encode("utf-8")
        else:
            text, yaml_warnings = textfmt.export_yaml(doc_view)
            warnings.extend(yaml_warnings)
            if any(e.get("attrs") for e in entries):
                warnings.append("YAML payload 不保留 @属性，导入后会丢失")
            payload = text.encode("utf-8")

        base = os.path.splitext(self.name)[0] or "ruleforge"
        if cats:
            base = f"{base}_{categories[0]['name']}" if len(categories) == 1 else f"{base}_merged"
        elif cat_index is not None:
            base = f"{base}_{categories[0]['name']}"
        suffix = ".dat" if fmt == "dat" else f".{fmt}"
        return {
            "filename": base + suffix,
            "format": fmt,
            "target_kind": target_kind,
            "bytes": payload,
            "warnings": warnings,
            "size": len(payload),
        }

    def export_for_client(self, client: str, fmt: str, cat_index: int | None = None,
                          cats: list[int] | None = None) -> dict:
        """Export a file shaped for one proxy client (mihomo / v2rayN / QX / Surge / TXT).

        `cats` bundles several categories into one file: DAT keeps them as separate
        categories, the other formats merge the rules.
        """
        spec = clients.get_format(client, fmt)
        if not spec:
            raise DocError(f"未知的导出目标: {client}/{fmt}")

        categories = self.categories
        if cats:
            picked = []
            seen = set()
            for index in cats:
                value = int(index)
                if value in seen:
                    continue
                seen.add(value)
                picked.append(self._cat(value))
            if not picked:
                raise DocError("没有选择分类")
            categories = picked
        elif cat_index is not None:
            categories = [self._cat(cat_index)]
        doc_view = {"kind": self.kind, "categories": categories, "name": self.name}
        entries = [e for c in categories for e in c["entries"]]
        warnings: list[str] = []

        # a rule-provider file must not carry a policy column: the policy comes
        # from the "RULE-SET,name,POLICY" line in the main config
        if spec.get("policy") == "none":
            stripped = 0
            cleaned = []
            for cat in categories:
                items = []
                for entry in cat["entries"]:
                    if entry.get("policy"):
                        entry = {k: v for k, v in entry.items() if k != "policy"}
                        stripped += 1
                    items.append(entry)
                cleaned.append({"name": cat["name"], "entries": items})
            categories = cleaned
            doc_view = {"kind": self.kind, "categories": categories, "name": self.name}
            entries = [e for c in categories for e in c["entries"]]
            if stripped:
                warnings.append(
                    f"已忽略 {stripped} 条策略列：规则集里不写策略，"
                    f"请在主配置用 RULE-SET,名称,策略 引用")

        def filtered(predicate) -> list[dict]:
            out = []
            for cat in categories:
                items = [e for e in cat["entries"] if predicate(e)]
                if items:
                    out.append({"name": cat["name"], "entries": items})
            return out

        def missing(target: str, allowed: tuple) -> None:
            bad = [e for e in entries if e.get("type") not in allowed]
            if bad:
                counts: dict[str, int] = {}
                for entry in bad:
                    label = model.label_of(entry.get("type", ""))
                    counts[label] = counts.get(label, 0) + 1
                names = ", ".join(f"{k}×{v}" for k, v in
                                  sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])))
                warnings.append(f"{target} 无法表示 {len(bad)} 条规则，已跳过：{names}")

        if client == "mihomo":
            if fmt == "yaml-classical":
                text, yaml_warnings = textfmt.export_yaml(doc_view)
                warnings.extend(yaml_warnings)
                if any(e.get("attrs") for e in entries):
                    warnings.append("YAML payload 不保留 @属性，导入后会丢失")
                payload = text.encode("utf-8")
            elif fmt == "yaml-domain":
                try:
                    text, yaml_warnings = textfmt.export_yaml_provider(doc_view, "domain")
                except textfmt.TextError as exc:
                    raise DocError("没有可写入 mihomo 域名集的规则") from exc
                warnings.extend(yaml_warnings)
                if any(e.get("attrs") for e in entries):
                    warnings.append("YAML payload 不保留 @属性，导入后会丢失")
                payload = text.encode("utf-8")
            elif fmt == "yaml-ipcidr":
                try:
                    text, yaml_warnings = textfmt.export_yaml_provider(doc_view, "ipcidr")
                except textfmt.TextError as exc:
                    raise DocError("没有可写入 mihomo IP 集的规则") from exc
                warnings.extend(yaml_warnings)
                if any(e.get("attrs") for e in entries):
                    warnings.append("YAML payload 不保留 @属性，导入后会丢失")
                payload = text.encode("utf-8")
            elif fmt == "mrs-domain":
                good = [e for e in entries if model.domain_set_entry_value(e) is not None]
                if not good:
                    raise DocError("没有可写入 mihomo 域名集的规则")
                bad = [e for e in entries if model.domain_set_entry_value(e) is None]
                if bad:
                    counts = {}
                    for entry in bad:
                        label = model.label_of(entry.get("type", ""))
                        counts[label] = counts.get(label, 0) + 1
                    names = ", ".join(f"{k}×{v}" for k, v in
                                      sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])))
                    warnings.append(
                        f"MRS(domain) 无法表示 {len(bad)} 条规则，已跳过：{names}")
                dotless = sum(1 for entry in good if entry.get("type") == "dotless")
                if dotless:
                    warnings.append(f"DOTLESS 在 MRS 域名集中按精确域名写出（{dotless} 条）")
                payload = mrs.write_mrs("domain", good)
            elif fmt == "mrs-ipcidr":
                kept = filtered(lambda e: e.get("type") == "cidr")
                if not kept:
                    raise DocError("没有可写入 mihomo IP 集的规则")
                missing("MRS(ipcidr)", ("cidr",))
                payload = mrs.write_mrs("ipcidr", [e for c in kept for e in c["entries"]])
            else:
                raise DocError(f"mihomo 不支持导出为 {fmt}")
        elif client == "v2ray":
            if fmt == "geosite":
                kept = filtered(lambda e: e.get("type") in
                                ("domain", "domain2", "full", "regexp", "keyword", "dotless", "pattern", "wildcard"))
                if not kept:
                    raise DocError("没有可写入 geosite.dat 的域名规则")
                missing("geosite.dat", ("domain", "domain2", "full", "regexp", "keyword",
                                        "dotless", "pattern", "wildcard"))
                payload = geodat.write_geosite(kept)
            elif fmt == "geoip":
                kept = filtered(lambda e: e.get("type") == "cidr")
                if not kept:
                    raise DocError("没有可写入 geoip.dat 的 IP 段")
                missing("geoip.dat", ("cidr",))
                payload = geodat.write_geoip(kept)
            else:
                raise DocError(f"v2ray 不支持导出为 {fmt}")
        elif client == "qx":
            text, skip_warnings = textfmt.export_qx(doc_view)
            warnings.extend(skip_warnings)
            payload = text.encode("utf-8")
        elif client == "surge":
            text, skip_warnings = textfmt.export_surge(doc_view)
            warnings.extend(skip_warnings)
            payload = text.encode("utf-8")
        elif client == "txt":
            if fmt == "domains":
                text, skip_warnings = textfmt.export_domains(doc_view)
            else:
                text, skip_warnings = None, []
                payload = textfmt.export_list(doc_view, warnings).encode("utf-8")
                text = None
            if text is not None:
                payload = text.encode("utf-8")
                warnings.extend(skip_warnings)
        else:
            raise DocError(f"未知的导出目标: {client}")

        if not payload and fmt in ("mrs-domain", "mrs-ipcidr", "geosite", "geoip"):
            raise DocError("没有可导出的内容")
        base = os.path.splitext(self.name)[0] or "ruleforge"
        if cats:
            base = f"{base}_{categories[0]['name']}" if len(categories) == 1 else f"{base}_merged"
        elif cat_index is not None:
            base = f"{base}_{categories[0]['name']}"
        return {
            "filename": base + spec["ext"],
            "client": client,
            "format": fmt,
            "bytes": payload,
            "warnings": warnings,
            "size": len(payload),
        }

    @staticmethod
    def _only_cidrs(categories: list[dict]) -> bool:
        for cat in categories:
            for entry in cat["entries"]:
                if entry.get("type") != "cidr":
                    return False
        return True

    # ------------------------------------------------------------------- lookup

    def _lookup_contains(self, text: str, limit: int, cat_index: int | None) -> dict:
        matches: list[dict] = []
        per_category: dict[str, int] = {}
        total = 0
        scope = list(enumerate(self.categories))
        if cat_index is not None:
            scope = [(cat_index, self._cat(cat_index))]
        for index_cat, category in scope:
            for index, entry in enumerate(category["entries"]):
                if text not in entry.get("value", "").lower():
                    continue
                total += 1
                per_category[category["name"]] = per_category.get(category["name"], 0) + 1
                if len(matches) < limit:
                    matches.append({
                        "cat": index_cat,
                        "catName": category["name"],
                        "index": index,
                        "type": entry.get("type"),
                        "value": entry.get("value"),
                        "attrs": entry.get("attrs") or [],
                    })
        return {
            "value": text,
            "mode": "contains",
            "isIp": model.is_ipish(text),
            "total": total,
            "truncated": total > len(matches),
            "categories": [{"name": k, "count": v} for k, v in
                           sorted(per_category.items(), key=lambda kv: -kv[1])],
            "matches": matches,
        }

    def lookup(self, value: str, limit: int = 300, cat_index: int | None = None,
               mode: str = "match") -> dict:
        """Find rules for a value.

        mode="match"    -> rules that would actually match this domain/IP
        mode="contains" -> rules whose value contains the text (related rules)
        """
        text = (value or "").strip().lower()
        if not text:
            raise DocError("请输入域名或 IP")
        is_ip = model.is_ipish(text)
        if mode == "contains":
            return self._lookup_contains(text, limit, cat_index)
        matches: list[dict] = []
        per_category: dict[str, int] = {}
        total = 0
        scope = list(enumerate(self.categories))
        if cat_index is not None:
            scope = [(cat_index, self._cat(cat_index))]
        for cat_index, category in scope:
            for index, entry in enumerate(category["entries"]):
                if is_ip:
                    matched = (model.is_destination_cidr(entry)
                               and model.ip_in_cidr(text, entry.get("value", "")))
                else:
                    matched = model.domain_matches(entry, text)
                if not matched:
                    continue
                total += 1
                per_category[category["name"]] = per_category.get(category["name"], 0) + 1
                if len(matches) < limit:
                    matches.append({
                        "cat": cat_index,
                        "catName": category["name"],
                        "index": index,
                        "type": entry.get("type"),
                        "value": entry.get("value"),
                        "attrs": entry.get("attrs") or [],
                    })
        return {
            "value": text,
            "isIp": is_ip,
            "total": total,
            "truncated": total > len(matches),
            "categories": [{"name": k, "count": v} for k, v in
                           sorted(per_category.items(), key=lambda kv: -kv[1])],
            "matches": matches,
        }

    # --------------------------------------------------------------------- misc

    def search_counts(self, query: str) -> dict:
        lists = self.category_list(query)
        return {"categories": len(lists), "entries": sum(item["matched"] for item in lists)}


def new_document(kind: str, fmt: str, name: str) -> Document:
    if kind not in ("geosite", "geoip", "domain-set", "ipcidr-set", "rules"):
        raise DocError("未知的文件类型")
    if fmt not in ("dat", "mrs", "txt", "list", "yaml"):
        raise DocError("未知的文件格式")
    if fmt == "list" and kind != "rules":
        raise DocError(".list 只用于规则集（rules）")
    base = (name or "").strip() or "untitled"
    base = os.path.splitext(base)[0]
    filename = base + "." + fmt
    behavior = None
    if fmt == "mrs":
        behavior = "ipcidr" if kind in ("geoip", "ipcidr-set") else "domain"
    entries: list[dict] = []
    doc = Document(filename, kind, fmt, [{"name": "default", "entries": entries}], behavior=behavior)
    doc.dirty = True
    return doc


def from_loaded(loaded: dict, path: str | None = None) -> Document:
    kind = loaded["kind"]
    fmt = loaded["format"]
    categories = []
    for cat in loaded["categories"]:
        item = {"name": cat["name"], "entries": cat["entries"]}
        if cat.get("reverse"):
            item["reverse"] = True
        categories.append(item)
    # single-set formats carry a generic category name; use the file stem instead
    if len(categories) == 1 and categories[0]["name"] in ("ruleset", "rules", "default", "upload"):
        stem = os.path.splitext(os.path.basename(loaded["name"]))[0] or categories[0]["name"]
        categories[0]["name"] = stem
    doc = Document(loaded["name"], kind, fmt, categories,
                   behavior=loaded.get("behavior"), path=path,
                   warnings=list(loaded.get("warnings") or []))
    return doc


DEMO_CATEGORIES = [
    {
        "name": "google",
        "entries": [
            {"type": "domain", "value": "google.com"},
            {"type": "domain", "value": "googleapis.com"},
            {"type": "full", "value": "mail.google.com"},
            {"type": "regexp", "value": "^www\\.google\\.[a-z.]+$"},
            {"type": "keyword", "value": "gstatic"},
        ],
    },
    {
        "name": "ads",
        "entries": [
            {"type": "domain", "value": "doubleclick.net"},
            {"type": "domain", "value": "adservice.google.com"},
            {"type": "full", "value": "pagead2.googlesyndication.com"},
            {"type": "domain", "value": "ads.example.com", "attrs": ["ads"]},
        ],
    },
    {
        "name": "cn",
        "entries": [
            {"type": "domain", "value": "baidu.com"},
            {"type": "domain", "value": "qq.com"},
            {"type": "domain", "value": "bilibili.com"},
            {"type": "full", "value": "www.zhihu.com"},
        ],
    },
]


def demo_document() -> "Document":
    """Small in-memory geosite document so a first-time user can try the editor."""
    categories = []
    for item in DEMO_CATEGORIES:
        categories.append({"name": item["name"],
                           "entries": [model.normalize_entry(e) for e in item["entries"]]})
    doc = Document("示例-geosite.dat", "geosite", "dat", categories)
    doc.dirty = False
    return doc
