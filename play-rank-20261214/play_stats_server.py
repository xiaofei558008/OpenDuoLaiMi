#!/usr/bin/env python3
"""Site-wide play counter for OpenDuoLaiMi / OpenDoremi.

POST /play  {"id":"<song-id>"}  -> increments count, rewrites stats.json
GET  /healthz
GET  /stats  -> current counts (same as stats.json)

No auth; bind 127.0.0.1 only. Nginx proxies /api/play.
Counts are real client reports after listen-threshold; server also
de-dupes identical id from same IP within a short window.
"""
from __future__ import annotations

import json
import os
import re
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

STATS_PATH = Path(os.environ.get("PLAY_STATS_PATH", "/var/www/music-data/songs/stats.json"))
HOST = os.environ.get("PLAY_STATS_HOST", "127.0.0.1")
PORT = int(os.environ.get("PLAY_STATS_PORT", "18091"))
DEDUP_SEC = float(os.environ.get("PLAY_STATS_DEDUP_SEC", "20"))
ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{3,79}$")

_lock = threading.Lock()
_counts: dict[str, int] = {}
_recent: dict[tuple[str, str], float] = {}  # (ip, id) -> last ts

CATALOG_PATH = Path(os.environ.get("PLAY_CATALOG_PATH", str(STATS_PATH.parent / "catalog.json")))
_catalog_ids: set[str] = set()
_catalog_mtime: float = -1.0


def catalog_ids() -> set[str]:
    """Ids of the current library, reloaded when catalog.json changes (new publishes)."""
    global _catalog_ids, _catalog_mtime
    try:
        m = CATALOG_PATH.stat().st_mtime
    except OSError:
        return _catalog_ids
    if m != _catalog_mtime:
        try:
            data = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
            ids = {str(x.get("id")) for x in data if isinstance(x, dict) and x.get("id")} if isinstance(data, list) else set()
            if ids:
                _catalog_ids = ids
                _catalog_mtime = m
        except Exception:
            pass
    return _catalog_ids


def load_counts() -> None:
    global _counts
    if STATS_PATH.is_file():
        try:
            data = json.loads(STATS_PATH.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                _counts = {str(k): int(v) for k, v in data.items() if isinstance(v, (int, float)) and int(v) >= 0}
                return
        except Exception:
            pass
    _counts = {}


def write_counts() -> None:
    STATS_PATH.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(_counts, ensure_ascii=False, separators=(",", ":"))
    fd, tmp = tempfile.mkstemp(prefix="stats.", suffix=".json", dir=str(STATS_PATH.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(payload)
        os.chmod(tmp, 0o644)
        os.replace(tmp, STATS_PATH)
    finally:
        if os.path.exists(tmp):
            try:
                os.unlink(tmp)
            except OSError:
                pass


def client_ip(handler: BaseHTTPRequestHandler) -> str:
    xff = handler.headers.get("X-Real-IP") or handler.headers.get("X-Forwarded-For", "")
    if xff:
        return xff.split(",")[0].strip()[:80] or handler.client_address[0]
    return handler.client_address[0]


class Handler(BaseHTTPRequestHandler):
    server_version = "play-stats/1.0"

    def log_message(self, fmt: str, *args) -> None:
        # keep journald light
        if args and str(args[0]).startswith('"POST /play'):
            return
        super().log_message(fmt, *args)

    def _cors(self) -> None:
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Cache-Control", "no-store")

    def _json(self, code: int, obj: dict) -> None:
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self._cors()
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self) -> None:
        self.send_response(204)
        self._cors()
        self.end_headers()

    def do_GET(self) -> None:
        path = urlparse(self.path).path
        if path in ("/healthz", "/api/play/healthz"):
            self._json(200, {"status": "ok", "songs": len(_counts), "path": str(STATS_PATH)})
            return
        if path in ("/stats", "/api/play/stats"):
            with _lock:
                self._json(200, dict(_counts))
            return
        self._json(404, {"error": "not_found"})

    def do_POST(self) -> None:
        path = urlparse(self.path).path
        if path not in ("/play", "/api/play", "/api/play/"):
            self._json(404, {"error": "not_found"})
            return
        try:
            n = int(self.headers.get("Content-Length") or "0")
        except ValueError:
            n = 0
        if n < 0 or n > 4096:
            self._json(413, {"error": "too_large"})
            return
        raw = self.rfile.read(n) if n else b"{}"
        try:
            data = json.loads(raw.decode("utf-8") or "{}")
        except Exception:
            self._json(400, {"error": "bad_json"})
            return
        sid = str((data or {}).get("id") or "").strip()
        if not ID_RE.match(sid):
            self._json(400, {"error": "bad_id"})
            return
        known = catalog_ids()
        if not known:
            self._json(503, {"error": "catalog_unavailable"})
            return
        if sid not in known:
            self._json(404, {"error": "unknown_id"})
            return
        ip = client_ip(self)
        now = time.time()
        with _lock:
            # prune old dedup entries occasionally
            if len(_recent) > 5000:
                cutoff = now - DEDUP_SEC
                for k, t in list(_recent.items()):
                    if t < cutoff:
                        _recent.pop(k, None)
            key = (ip, sid)
            last = _recent.get(key, 0.0)
            if now - last < DEDUP_SEC:
                count = int(_counts.get(sid, 0))
                self._json(200, {"ok": True, "id": sid, "count": count, "dedup": True})
                return
            _recent[key] = now
            count = int(_counts.get(sid, 0)) + 1
            _counts[sid] = count
            try:
                write_counts()
            except Exception as e:
                # roll back memory if disk failed
                _counts[sid] = count - 1
                if _counts[sid] <= 0:
                    _counts.pop(sid, None)
                self._json(500, {"error": "write_failed", "detail": type(e).__name__})
                return
        self._json(200, {"ok": True, "id": sid, "count": count, "dedup": False})


def main() -> None:
    load_counts()
    if not STATS_PATH.exists():
        with _lock:
            write_counts()
    httpd = ThreadingHTTPServer((HOST, PORT), Handler)
    print(f"play-stats listening on {HOST}:{PORT} -> {STATS_PATH} ({len(_counts)} songs)", flush=True)
    httpd.serve_forever()


if __name__ == "__main__":
    main()
