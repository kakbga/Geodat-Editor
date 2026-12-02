"""Local HTTP API + static file host for the RuleForge UI."""
from __future__ import annotations

import json
import os
import posixpath
import socket
import sys
import threading
import traceback
import urllib.parse
import urllib.request
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from core import clients, detect, doc as docmod, model

from core.doc import DocError

from version import APP_VERSION

APP_NAME = "RuleForge"


def _base_dir() -> str:
    if getattr(sys, "frozen", False):
        return getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


WEB_DIR = os.path.join(_base_dir(), "web")

MIME = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".ico": "image/x-icon",
    ".woff2": "font/woff2",
}

LOCK = threading.RLock()
STATE: dict = {"docs": {}, "order": [], "active": None, "id": 0}


class ApiError(Exception):
    def __init__(self, message: str, detail: str = "", status: int = 400):
        super().__init__(message)
        self.message = message
        self.detail = detail
        self.status = status


def _current() -> docmod.Document:
    active = STATE.get("active")
    doc = STATE["docs"].get(active) if active else None
    if doc is None:
        raise ApiError("没有已打开的文件", "请先打开或新建规则文件")
    return doc


def _tabs() -> list[dict]:
    tabs = []
    for doc_id in STATE["order"]:
        doc = STATE["docs"].get(doc_id)
        if doc is None:
            continue
        summary = doc.summary()
        tabs.append({
            "id": doc_id,
            "name": summary["name"],
            "kind": summary["kind"],
            "format": summary["format"],
            "dirty": summary["dirty"],
            "entries": summary["stats"]["entries"],
            "active": doc_id == STATE["active"],
        })
    return tabs


def _register(doc) -> str:
    with LOCK:
        STATE["id"] += 1
        doc_id = "d" + str(STATE["id"])
        STATE["docs"][doc_id] = doc
        STATE["order"].append(doc_id)
        STATE["active"] = doc_id
    return doc_id


def _drop(doc_id: str) -> None:
    with LOCK:
        STATE["docs"].pop(doc_id, None)
        if doc_id in STATE["order"]:
            STATE["order"].remove(doc_id)
        if STATE["active"] == doc_id:
            STATE["active"] = STATE["order"][-1] if STATE["order"] else None


def _load_bytes(data: bytes, name: str):
    loaded = detect.load_any(data, name)
    doc = docmod.from_loaded(loaded, path=name)
    _register(doc)
    return doc


def _fetch_url(url: str) -> tuple[bytes, str]:
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in ("http", "https"):
        raise ApiError("只支持 http/https 链接", url)
    name = os.path.basename(parsed.path) or "download"
    request = urllib.request.Request(url, headers={"User-Agent": "RuleForge/0.2"})
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            length = int(response.headers.get("Content-Length") or 0)
            if length > detect.MAX_UPLOAD:
                raise ApiError("文件过大", "上限 200 MB")
            data = response.read()
    except ApiError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise ApiError("下载失败", str(exc)) from exc
    return data, name


class Handler(BaseHTTPRequestHandler):
    server_version = APP_NAME + "/" + APP_VERSION

    def log_message(self, fmt: str, *args) -> None:
        if os.environ.get("RULEFORGE_DEBUG"):
            super().log_message(fmt, *args)

    def _send_json(self, payload, status: int = 200) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _error(self, message: str, detail: str = "", status: int = 400) -> None:
        self._send_json({"error": message, "detail": detail}, status)

    def _read_json(self) -> dict:
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0:
            return {}
        raw = self.rfile.read(length)
        try:
            payload = json.loads(raw.decode("utf-8"))
        except Exception as exc:  # noqa: BLE001
            raise ApiError("请求格式错误", str(exc)) from exc
        return payload if isinstance(payload, dict) else {}

    def _read_body(self) -> bytes:
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0:
            raise ApiError("请求为空")
        if length > detect.MAX_UPLOAD:
            raise ApiError("文件过大", "上限 200 MB")
        return self.rfile.read(length)

    def _query(self) -> dict:
        parsed = urllib.parse.urlparse(self.path)
        pairs = urllib.parse.parse_qs(parsed.query, keep_blank_values=True)
        return {key: values[0] for key, values in pairs.items()}

    def _send_file_bytes(self, data: bytes, filename: str, warnings: list[str]) -> None:
        quoted = urllib.parse.quote(filename)
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Content-Disposition", f"attachment; filename*=UTF-8''{quoted}")
        self.send_header("X-Filename", quoted)
        self.send_header("X-Warnings", urllib.parse.quote(
            json.dumps(warnings or [], ensure_ascii=False)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    # ------------------------------------------------------------------ verbs

    def do_GET(self) -> None:  # noqa: N802
        try:
            path = urllib.parse.urlparse(self.path).path
            if path.startswith("/api/"):
                self._handle_api_get(path)
            else:
                self._serve_static(path)
        except ApiError as exc:
            self._error(exc.message, exc.detail, exc.status)
        except (DocError, ValueError) as exc:
            self._error(str(exc))
        except Exception:  # noqa: BLE001
            traceback.print_exc()
            self._error("服务器内部错误", traceback.format_exc(limit=3), 500)

    def do_POST(self) -> None:  # noqa: N802
        try:
            path = urllib.parse.urlparse(self.path).path
            self._handle_api_post(path)
        except ApiError as exc:
            self._error(exc.message, exc.detail, exc.status)
        except (DocError, ValueError) as exc:
            self._error(str(exc))
        except Exception:  # noqa: BLE001
            traceback.print_exc()
            self._error("服务器内部错误", traceback.format_exc(limit=3), 500)

    # ------------------------------------------------------------------ static

    def _serve_static(self, path: str) -> None:
        if path in ("/", ""):
            path = "/index.html"
        clean = posixpath.normpath(urllib.parse.unquote(path)).lstrip("/")
        target = os.path.join(WEB_DIR, *clean.split("/"))
        if not os.path.abspath(target).startswith(os.path.abspath(WEB_DIR)):
            self._error("禁止访问", path, 403)
            return
        if not os.path.isfile(target):
            self._error("文件不存在", path, 404)
            return
        with open(target, "rb") as fh:
            data = fh.read()
        ext = os.path.splitext(target)[1].lower()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", MIME.get(ext, "application/octet-stream"))
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    # ------------------------------------------------------------------ api get

    def _handle_api_get(self, path: str) -> None:
        if path == "/api/types":
            types = []
            for key, meta in model.TYPE_META.items():
                item = {"key": key}
                item.update(meta)
                types.append(item)
            self._send_json({"types": types})
            return

        if path == "/api/clients":
            self._send_json({"clients": clients.CLIENTS,
                             "paste_formats": clients.paste_choices()})
            return

        if path == "/api/health":
            self._send_json({"app": APP_NAME, "version": APP_VERSION, "ok": True})
        elif path == "/api/doc":
            with LOCK:
                active = STATE.get("active")
                doc = STATE["docs"].get(active) if active else None
                self._send_json({"doc": doc.summary() if doc else None,
                                 "id": active, "tabs": _tabs()})
        elif path == "/api/docs":
            with LOCK:
                self._send_json({"tabs": _tabs(), "active": STATE.get("active")})
        elif path == "/api/categories":
            query = self._query()
            with LOCK:
                doc = _current()
                self._send_json({"categories": doc.category_list(query.get("q", "")),
                                 "doc": doc.summary()})
        elif path == "/api/entries-all":
            query = self._query()
            with LOCK:
                doc = _current()
                self._send_json(doc.entries_all_page(
                    query.get("q", ""),
                    int(query.get("offset") or 0),
                    int(query.get("limit") or 50),
                ))
        elif path == "/api/entries":
            query = self._query()
            with LOCK:
                doc = _current()
                page = doc.entries_page(
                    int(query.get("cat", "0")),
                    query.get("q", ""),
                    int(query.get("offset", "0")),
                    int(query.get("limit", "50")),
                )
                self._send_json(page)
        elif path == "/api/lookup":
            query = self._query()
            with LOCK:
                doc = _current()
                cat = query.get("cat")
                self._send_json(doc.lookup(query.get("value", ""),
                                           cat_index=int(cat) if cat not in (None, "") else None,
                                           mode=query.get("mode") or "match"))
        elif path == "/api/export":
            query = self._query()
            with LOCK:
                doc = _current()
                cat = query.get("cat")
                cat_index = int(cat) if cat not in (None, "") else None
                raw_cats = query.get("cats") or ""
                cats = [int(part) for part in raw_cats.split(",") if part.strip().isdigit()] or None
                client = query.get("client")
                if client:
                    result = doc.export_for_client(client, query.get("format") or "", cat_index, cats)
                else:
                    result = doc.export(query.get("format", "txt"), cat_index, cats)
                self._send_file_bytes(result["bytes"], result["filename"], result["warnings"])
        elif path == "/api/stats":
            with LOCK:
                doc = _current()
                self._send_json({"stats": doc.summary()["stats"], "kind": doc.kind})
        else:
            self._error("未知接口", path, 404)

    # ------------------------------------------------------------------ api post

    def _handle_api_post(self, path: str) -> None:
        if path == "/api/open":
            name = urllib.parse.unquote(self.headers.get("X-Filename", "")) or "upload.bin"
            data = self._read_body()
            try:
                doc = _load_bytes(data, name)
            except detect.ValidationError as exc:
                raise ApiError(exc.message, exc.detail) from exc
            with LOCK:
                self._send_json({"doc": doc.summary(), "id": STATE.get("active"),
                                 "tabs": _tabs()})
            return

        payload = self._read_json()

        if path == "/api/doc/activate":
            doc_id = str(payload.get("id") or "")
            with LOCK:
                doc = STATE["docs"].get(doc_id)
                if doc is None:
                    raise ApiError("文件不存在", doc_id, 404)
                STATE["active"] = doc_id
                self._send_json({"doc": doc.summary(), "id": doc_id, "tabs": _tabs()})
            return

        if path == "/api/close-doc":
            doc_id = str(payload.get("id") or "")
            with LOCK:
                if doc_id not in STATE["docs"]:
                    raise ApiError("文件不存在", doc_id, 404)
                _drop(doc_id)
                active = STATE.get("active")
                doc = STATE["docs"].get(active) if active else None
                self._send_json({"doc": doc.summary() if doc else None,
                                 "id": active, "tabs": _tabs()})
            return

        if path == "/api/close":
            with LOCK:
                if STATE.get("active"):
                    _drop(STATE["active"])
                active = STATE.get("active")
                doc = STATE["docs"].get(active) if active else None
                self._send_json({"doc": doc.summary() if doc else None,
                                 "id": active, "tabs": _tabs()})
            return

        if path == "/api/open-url":
            url = (payload.get("url") or "").strip()
            if not url:
                raise ApiError("请输入链接")
            data, name = _fetch_url(url)
            try:
                doc = _load_bytes(data, name)
            except detect.ValidationError as exc:
                raise ApiError(exc.message, exc.detail) from exc
            with LOCK:
                self._send_json({"doc": doc.summary(), "id": STATE.get("active"),
                                 "tabs": _tabs()})
            return

        if path == "/api/demo":
            doc = docmod.demo_document()
            doc_id = _register(doc)
            with LOCK:
                self._send_json({"doc": doc.summary(), "id": doc_id, "tabs": _tabs()})
            return

        if path == "/api/new":
            try:
                doc = docmod.new_document(payload.get("kind", "geosite"),
                                          payload.get("format", "dat"),
                                          payload.get("name", "untitled"))
            except DocError as exc:
                raise ApiError(str(exc)) from exc
            doc_id = _register(doc)
            with LOCK:
                self._send_json({"doc": doc.summary(), "id": doc_id, "tabs": _tabs()})
            return

        with LOCK:
            doc = _current()

            if path == "/api/rename-category":
                result = doc.rename_category(int(payload.get("cat", 0)), payload.get("name", ""))
                self._send_json({"ok": True, "result": result, "doc": doc.summary()})
            elif path == "/api/add-category":
                result = doc.add_category(payload.get("name", ""))
                self._send_json({"ok": True, "result": result, "doc": doc.summary()})
            elif path == "/api/delete-category":
                result = doc.delete_category(int(payload.get("cat", 0)))
                self._send_json({"ok": True, "result": result, "doc": doc.summary()})
            elif path == "/api/category-reverse":
                result = doc.set_category_reverse(int(payload.get("cat", 0)),
                                                 bool(payload.get("reverse")))
                self._send_json({"ok": True, "result": result, "doc": doc.summary()})
            elif path == "/api/entry":
                result = doc.update_entry(int(payload.get("cat", 0)),
                                          int(payload.get("index", 0)),
                                          payload.get("entry") or {})
                self._send_json({"ok": True, "result": result, "doc": doc.summary()})
            elif path == "/api/entry-add":
                result = doc.add_entry(int(payload.get("cat", 0)),
                                       payload.get("entry") or {},
                                       payload.get("position"))
                self._send_json({"ok": True, "result": result, "doc": doc.summary()})
            elif path == "/api/entry-delete":
                if payload.get("all"):
                    result = doc.delete_all(int(payload.get("cat", 0)), payload.get("q", ""))
                else:
                    result = doc.delete_entries(int(payload.get("cat", 0)),
                                                payload.get("indices") or [])
                self._send_json({"ok": True, "result": result, "doc": doc.summary()})
            elif path == "/api/copy":
                result = doc.copy_text(
                    cat_index=payload.get("cat"),
                    indices=payload.get("indices"),
                    query=payload.get("q", ""),
                    mode=payload.get("mode", "values"),
                )
                self._send_json({"ok": True, "result": result})
            elif path == "/api/paste":
                forced = payload.get("type") or None
                preset = payload.get("preset") or None
                result = doc.paste(int(payload.get("cat", 0)), payload.get("text", ""),
                                   forced, preset)
                self._send_json({"ok": True, "result": result, "doc": doc.summary()})
            elif path == "/api/export":
                cat = payload.get("cat") if payload.get("cat") is not None else None
                cats = payload.get("cats") or None
                if cats:
                    cats = [int(item) for item in cats]
                if payload.get("client"):
                    result = doc.export_for_client(str(payload["client"]),
                                                   str(payload.get("format") or ""), cat, cats)
                else:
                    result = doc.export(payload.get("format", "txt"), cat, cats)
                self._send_file_bytes(result["bytes"], result["filename"], result["warnings"])
            else:
                self._error("未知接口", path, 404)


def find_free_port(preferred: int = 0) -> int:
    candidates = [preferred] if preferred else []
    candidates.append(0)
    for port in candidates:
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            try:
                sock.bind(("127.0.0.1", port))
                return sock.getsockname()[1]
            finally:
                sock.close()
        except OSError:
            continue
    return 0


def make_server(port: int) -> ThreadingHTTPServer:
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.daemon_threads = True
    return server
