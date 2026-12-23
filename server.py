#!/usr/bin/env python3
"""AgentBoard - Standalone multi-project task board for human+AI collaboration.

Main entry point. Starts an HTTP server that serves the SPA frontend,
static assets, and REST API endpoints using only Python 3.13 stdlib.

Usage:
    python server.py
    python server.py --port 9000 --host 127.0.0.1
    python server.py --config /path/to/agentboard.toml
    python server.py --log            # enable request logging
"""

import json
import os
import re
import queue
import sys
import traceback
from http.server import HTTPServer, BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs
from pathlib import Path

VERSION = "0.7.0"

# Local imports
from config import get_config
from db import get_db
from auth import get_or_create_api_key, hash_key, check_auth, check_auth_multi, resolve_auth_multi, has_db_keys, _ensure_db_key
from kpi_engine import KPIEngine

BASE_DIR = Path(__file__).parent
STATIC_DIR = BASE_DIR / "static"
_MEDIA_ROUTE_RE = re.compile(r"^/api/tasks/([A-Za-z0-9_-]+)/media$")
_ATTACHMENT_ROUTE_RE = re.compile(r"^/api/attachments/([A-Za-z0-9_-]+)$")

# Lazy-loaded API router (may not exist yet during early development)
_api_router = None
_api_router_error = None


def _get_api_router():
    """Lazily import the API router, caching the result or error."""
    global _api_router, _api_router_error
    if _api_router is not None:
        return _api_router
    if _api_router_error is not None:
        raise _api_router_error
    try:
        from api import router
        _api_router = router
        return _api_router
    except ImportError as e:
        _api_router_error = e
        raise


def _mask_key(key: str) -> str:
    """Mask API key for safe display: ab_****xxxx."""
    if not key or len(key) < 8:
        return "****"
    prefix = key[:3]   # "ab_"
    suffix = key[-4:]  # last 4 chars
    masked_len = max(0, 16 - len(prefix) - len(suffix))
    return f"{prefix}{'*' * masked_len}{suffix}"


class RequestHandler(BaseHTTPRequestHandler):
    """Main request handler with URL routing, auth, CORS, and static file serving."""

    def do_GET(self):
        self._route("GET")

    def do_POST(self):
        self._route("POST")

    def do_PATCH(self):
        self._route("PATCH")

    def do_DELETE(self):
        self._route("DELETE")

    def do_OPTIONS(self):
        """Handle CORS preflight requests."""
        self.send_response(204)
        self._send_cors_headers()
        self.end_headers()

    def _route(self, method: str):
        """Parse the request URL, check auth, and dispatch to the appropriate handler."""
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/")
        query = parse_qs(parsed.query)

        # Serve static files and root without auth
        if path == "" or path == "/":
            self._serve_file(STATIC_DIR / "index.html", "text/html")
            return

        if path.startswith("/static/"):
            relative = path[len("/static/"):]
            filepath = STATIC_DIR / relative
            self._serve_file(filepath, self._guess_content_type(path))
            return

        # Health check — always accessible, no auth, no maintenance block
        if path == "/api/health":
            self._handle_health()
            return

        # SSE event stream — accessible with auth (GET), no maintenance block
        if path == "/api/events" and method == "GET":
            self._handle_sse()
            return

        # PWA manifest — no auth needed
        if path == "/manifest.json":
            self._serve_file(STATIC_DIR / "manifest.json", "application/manifest+json")
            return

        # Maintenance mode — block all write operations
        if method in ("POST", "PATCH", "DELETE"):
            cfg = get_config()
            if cfg.get("server", {}).get("maintenance", False):
                self._json_response(
                    {"error": "System is in maintenance mode. Read-only access is available.",
                     "code": "MAINTENANCE"}, 503
                )
                return

        # Auth check — public read mode allows GET without token
        # Public routes: root, /static/*, /api/setup (POST), GET /api/* (when public_read)
        # Protected routes: POST/PATCH/DELETE /api/* (always need Bearer token)
        # Always protected: /api/auth/* (key management)
        #
        # Public GET routes are configurable via config.yaml:
        #   auth.public_get_routes = ["/api/health", "/api/projects", ...]
        # Default: projects, tasks, pages, stats, search, discussions
        # To expose agents/analytics: add "/api/agents", "/api/analytics" to the list.
        needs_auth = True
        if path == "/api/setup":
            needs_auth = False
        elif method == "GET" and path.startswith("/api/"):
            cfg = get_config()
            if cfg.get("auth", {}).get("public_read", True):
                public_routes = cfg.get("auth", {}).get("public_get_routes", [])
                if any(path == p or path.startswith(p + "/") for p in public_routes):
                    needs_auth = False

        # Strip any client-spoofed internal auth headers
        for _hdr in ("x-auth-valid", "x-auth-agent"):
            if _hdr in self.headers:
                del self.headers[_hdr]

        key_agent = ""
        if needs_auth:
            # Try multi-key auth first (schema v3), fallback to legacy single-key
            if has_db_keys():
                valid, _, key_agent = resolve_auth_multi(self.headers)
                if not valid:
                    self._json_response(
                        {"error": "Unauthorized", "code": "UNAUTHORIZED"}, 401
                    )
                    return
            else:
                api_key_hash = hash_key(get_or_create_api_key())
                if not check_auth(self.headers, api_key_hash):
                    self._json_response(
                        {"error": "Unauthorized", "code": "UNAUTHORIZED"}, 401
                    )
                    return

        # Pass auth status to API handlers via internal header
        # (false = public/unauthenticated request, true = authenticated)
        if needs_auth:
            self.headers["x-auth-valid"] = "true"
        else:
            # For public routes, still validate auth if provided —
            # handlers use x-auth-valid to decide visibility (e.g. hidden discussions)
            if has_db_keys():
                valid, _, key_agent = resolve_auth_multi(self.headers)
            else:
                api_key_hash = hash_key(get_or_create_api_key())
                valid = check_auth(self.headers, api_key_hash)
            self.headers["x-auth-valid"] = "true" if valid else "false"

        self.headers["x-auth-agent"] = key_agent
        # If the API key is bound to a specific non-owner agent, lock x-actor
        # so the agent always posts/acts under its own identity (never falls back to "owner").
        if key_agent and key_agent != "owner":
            if "x-actor" in self.headers:
                del self.headers["x-actor"]
            self.headers["x-actor"] = key_agent

        # Local media referenced by a task (video/audio/image, streamed with Range)
        if method == "GET":
            m = _MEDIA_ROUTE_RE.match(path)
            if m:
                self._handle_media(m.group(1), query)
                return
            m = _ATTACHMENT_ROUTE_RE.match(path)
            if m:
                self._handle_attachment(m.group(1), query)
                return

        # API routes
        self._handle_api(method, path, query)

    def _handle_health(self):
        """Return health status — always accessible."""
        cfg = get_config()
        maintenance = cfg.get("server", {}).get("maintenance", False)
        self._json_response({
            "status": "maintenance" if maintenance else "ok",
            "version": VERSION,
            "maintenance": maintenance,
        }, 200)

    def _handle_api(self, method: str, path: str, query: dict):
        """Route API requests to the API router module."""
        body = self._read_body()

        try:
            router = _get_api_router()
        except ImportError:
            self._json_response(
                {"error": "API not implemented", "code": "NOT_IMPLEMENTED"}, 501
            )
            return

        try:
            result = router.handle(method, path, query, body, self.headers)
        except Exception as exc:
            # Log full traceback to stderr only (never expose to client)
            traceback.print_exc(file=sys.stderr)
            self._json_response(
                {"error": "Internal server error", "code": "INTERNAL_ERROR"},
                500,
            )
            return

        if result is None:
            self._json_response(
                {"error": "Not found", "code": "NOT_FOUND"}, 404
            )
        else:
            status, data = result
            self._json_response(data, status)

    def _handle_attachment(self, att_id: str, query: dict):
        """Serve an uploaded image (raw bytes, or JSON base64 with ?format=base64)."""
        from api.attachments import resolve_attachment, attachment_to_dict
        authed = self.headers.get("x-auth-valid") == "true"
        row, filepath, status, err = resolve_attachment(att_id, authed)
        if not row:
            self._json_response({"error": err, "code": "NOT_FOUND"}, status)
            return
        data = filepath.read_bytes()
        if (query.get("format") or [""])[0] == "base64":
            import base64
            info = attachment_to_dict(row, authed)
            info["data_base64"] = base64.b64encode(data).decode("ascii")
            self._json_response(info, 200)
            return
        self.send_response(200)
        self._send_cors_headers()
        self.send_header("Content-Type", row["mime"])
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'none'; img-src 'self'; style-src 'unsafe-inline'")
        disp = "attachment" if (query.get("download") or [""])[0] else "inline"
        from urllib.parse import quote as _q
        ascii_name = row["filename"].encode("ascii", "replace").decode("ascii").replace('"', "")
        self.send_header("Content-Disposition",
                         f"{disp}; filename=\"{ascii_name}\"; filename*=UTF-8''{_q(row['filename'])}")
        self.send_header("Cache-Control", "private, max-age=86400, immutable")
        self.end_headers()
        try:
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _handle_media(self, task_id: str, query: dict):
        """Serve a local audio/video/image file mentioned in a task, honouring Range requests."""
        try:
            from api.media import resolve_task_media, media_type, media_kind
        except ImportError:
            self._json_response({"error": "Not found", "code": "NOT_FOUND"}, 404)
            return
        raw = (query.get("path") or [""])[0]
        authed = self.headers.get("x-auth-valid") == "true"
        filepath, status, err = resolve_task_media(task_id, raw, authed)
        if not filepath:
            self._json_response({"error": err, "code": "NOT_FOUND" if status == 404 else "VALIDATION_ERROR"}, status)
            return

        size = filepath.stat().st_size
        start, end = 0, size - 1
        partial = False
        rng = self.headers.get("Range", "")
        m = re.match(r"bytes=(\d*)-(\d*)$", rng.strip())
        if m and (m.group(1) or m.group(2)):
            if m.group(1):
                start = int(m.group(1))
                if m.group(2):
                    end = min(int(m.group(2)), size - 1)
            else:  # suffix range: last N bytes
                start = max(0, size - int(m.group(2)))
            if start > end or start >= size:
                self.send_response(416)
                self.send_header("Content-Range", f"bytes */{size}")
                self.end_headers()
                return
            partial = True

        length = end - start + 1
        self.send_response(206 if partial else 200)
        self._send_cors_headers()
        self.send_header("Content-Type", media_type(filepath))
        self.send_header("X-Content-Type-Options", "nosniff")
        if media_kind(filepath) == "image":
            # An SVG opened in its own tab must not run script in the board's origin.
            self.send_header("Content-Security-Policy",
                             "default-src 'none'; img-src 'self' data:; style-src 'unsafe-inline'")
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(length))
        self.send_header("Cache-Control", "private, max-age=60")
        if partial:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.end_headers()
        try:
            with open(filepath, "rb") as f:
                f.seek(start)
                remaining = length
                while remaining > 0:
                    chunk = f.read(min(256 * 1024, remaining))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    remaining -= len(chunk)
        except (BrokenPipeError, ConnectionResetError):
            pass  # player seeked or closed — normal

    def _read_body(self) -> bytes:
        """Read the request body based on Content-Length header."""
        MAX_BODY_SIZE = 10 * 1024 * 1024  # 10MB
        length = int(self.headers.get("content-length", 0))
        if length > MAX_BODY_SIZE:
            self._json_response(
                {"error": "Request body too large", "code": "PAYLOAD_TOO_LARGE"}, 413
            )
            return b""
        return self.rfile.read(length) if length > 0 else b""

    def _json_response(self, data, status: int = 200):
        """Send a JSON response with CORS headers."""
        self.send_response(status)
        self._send_cors_headers()
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(json.dumps(data, ensure_ascii=False).encode("utf-8"))

    def _serve_file(self, filepath: Path, content_type: str):
        """Serve a static file with path security (must be under STATIC_DIR)."""
        try:
            filepath.resolve().relative_to(STATIC_DIR.resolve())
        except ValueError:
            self._json_response({"error": "Not found", "code": "NOT_FOUND"}, 404)
            return

        if not filepath.exists() or not filepath.is_file():
            self._json_response({"error": "Not found", "code": "NOT_FOUND"}, 404)
            return

        st = filepath.stat()
        etag = f'"{VERSION}-{st.st_mtime_ns:x}-{st.st_size:x}"'
        if self.headers.get("If-None-Match") == etag:
            self.send_response(304)
            self.send_header("ETag", etag)
            self.send_header("Cache-Control", "public, no-cache")
            self.end_headers()
            return

        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("ETag", etag)
        self.send_header("Cache-Control", "public, no-cache")
        self.end_headers()
        self.wfile.write(filepath.read_bytes())

    def _send_cors_headers(self):
        """Send CORS headers based on configuration."""
        cfg = get_config()
        origins = cfg["server"]["cors_origins"]
        if origins == ["*"]:
            self.send_header("Access-Control-Allow-Origin", "*")
        elif origins:
            origin = self.headers.get("Origin", "")
            if origin in origins:
                self.send_header("Access-Control-Allow-Origin", origin)
        self.send_header(
            "Access-Control-Allow-Methods",
            "GET, POST, PATCH, DELETE, OPTIONS",
        )
        self.send_header(
            "Access-Control-Allow-Headers",
            "Authorization, Content-Type, X-Actor",
        )

    @staticmethod
    def _guess_content_type(path: str) -> str:
        """Map file extensions to MIME types."""
        types = {
            ".html": "text/html; charset=utf-8",
            ".css": "text/css; charset=utf-8",
            ".js": "application/javascript; charset=utf-8",
            ".mjs": "application/javascript; charset=utf-8",
            ".json": "application/json; charset=utf-8",
            ".png": "image/png",
            ".jpg": "image/jpeg",
            ".jpeg": "image/jpeg",
            ".gif": "image/gif",
            ".svg": "image/svg+xml",
            ".ico": "image/x-icon",
            ".webp": "image/webp",
            ".woff": "font/woff",
            ".woff2": "font/woff2",
            ".ttf": "font/ttf",
            ".eot": "application/vnd.ms-font-object",
            ".txt": "text/plain; charset=utf-8",
            ".md": "text/markdown; charset=utf-8",
            ".xml": "application/xml",
            ".pdf": "application/pdf",
        }
        ext = Path(path).suffix.lower()
        return types.get(ext, "application/octet-stream")

    def log_message(self, format, *args):
        """Log requests based on configuration (disabled by default)."""
        cfg = get_config()
        if cfg["server"]["log_requests"]:
            sys.stderr.write(f"[AgentBoard] {self.address_string()} - {format % args}\n")

    def _handle_sse(self):
        """Handle Server-Sent Events endpoint for real-time board updates.

        Streams events to the client. Each event is formatted as:
            event: <type>
            data: <JSON payload>

        Automatically sends buffered events for catch-up, then streams new events.
        Connection is kept alive with 15-second heartbeat comments.
        """
        from event_bus import subscribe, unsubscribe, get_buffer

        self.send_response(200)
        self._send_cors_headers()
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Connection", "keep-alive")
        self.send_header("X-Accel-Buffering", "no")
        self.end_headers()

        q = subscribe()
        try:
            # Send buffered events first (catch-up)
            for msg in get_buffer():
                self.wfile.write(msg.encode("utf-8"))
            self.wfile.flush()

            # Stream new events with heartbeat
            while True:
                try:
                    msg = q.get(timeout=15)
                    self.wfile.write(msg.encode("utf-8"))
                    self.wfile.flush()
                except queue.Empty:
                    # Heartbeat — keep connection alive
                    self.wfile.write(b": heartbeat\n\n")
                    self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, OSError):
            pass
        finally:
            unsubscribe(q)


def main():
    """Start the AgentBoard HTTP server."""
    cfg = get_config()
    port = cfg["server"]["port"]
    host = cfg["server"]["host"]
    verbose = cfg["server"]["log_requests"]

    # Ensure database exists and is migrated
    get_db()

    # Ensure at least one API key exists in DB (imports legacy key on first run)
    _ensure_db_key()

    from kpi_engine import set_kpi_engine
    # Start KPI computation engine (background thread)
    kpi = KPIEngine(interval_seconds=cfg.get("analytics", {}).get("interval_seconds", 300))
    set_kpi_engine(kpi)
    kpi.start()

    # Load API key (for banner display — always masked)
    api_key = get_or_create_api_key()
    db_path = cfg["database"]["path"]
    config_file = BASE_DIR / "agentboard.toml"

    print()
    print("  AgentBoard v" + VERSION)
    print(f"  Database : {db_path}")
    print(f"  Config   : {'agentboard.toml' if config_file.exists() else 'defaults'}")
    print(f"  API Key  : {_mask_key(api_key)}")
    print(f"  URL      : http://{host}:{port}")
    if verbose:
        print(f"  Logging  : ENABLED")
        print(f"  Key file : {cfg['auth']['api_key_file']}")
    print()
    print("Server started. Press Ctrl+C to stop.")

    server = ThreadingHTTPServer((host, port), RequestHandler)

    # Auto-reload: watch .py files and restart process on change.
    # Static files (HTML/CSS/JS) are already served from disk on each request,
    # so only Python source changes need a process restart.
    import os, threading, hashlib

    def _watcher():
        """Background thread: detect .py file changes and trigger reload."""
        watched_dirs = [BASE_DIR / "api", BASE_DIR / "static"]
        watched_files = [BASE_DIR / "server.py", BASE_DIR / "db.py",
                         BASE_DIR / "kpi_engine.py", BASE_DIR / "config.py"]
        snapshots = {}  # path -> mtime

        def _snapshot():
            for d in watched_dirs:
                if d.is_dir():
                    for f in d.rglob("*.py"):
                        snapshots[str(f)] = f.stat().st_mtime
            for f in watched_files:
                if f.exists():
                    snapshots[str(f)] = f.stat().st_mtime

        _snapshot()
        print("  Reload   : ENABLED (watching *.py)")

        while True:
            try:
                threading.Event().wait(3)  # poll every 3 seconds
                changed = False
                for path, old_mtime in list(snapshots.items()):
                    try:
                        new_mtime = os.stat(path).st_mtime
                        if new_mtime != old_mtime:
                            changed = True
                            break
                    except FileNotFoundError:
                        continue
                if changed:
                    import sys
                    print(f"\n[reload] Source changed, restarting...")
                    os.execv(sys.executable, [sys.executable] + sys.argv)
            except Exception:
                pass  # ignore errors during shutdown

    watcher = threading.Thread(target=_watcher, daemon=True)
    watcher.start()

    # ── Feedback file watcher (optional, standalone feature) ──
    fb_watcher = None
    fb_cfg = cfg.get("feedback_watcher", {})
    fb_dir = fb_cfg.get("directory", "")
    if fb_cfg.get("enabled", False) and fb_dir:
        from feedback_watcher import FeedbackWatcher
        from config import _resolve_path
        resolved_dir = _resolve_path(fb_dir)
        fb_watcher = FeedbackWatcher(
            db_path=db_path,
            watch_dir=str(resolved_dir),
            poll_interval=fb_cfg.get("poll_interval", 5),
            enabled=True,
        )
        fb_watcher.start()

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down.")
        kpi.stop()
        if fb_watcher:
            fb_watcher.stop()
        server.server_close()


if __name__ == "__main__":
    main()
